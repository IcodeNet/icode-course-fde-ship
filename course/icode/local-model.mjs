#!/usr/bin/env node
// `npm run local-model`: gets the course's free local model ready through Ollama.
//
// It checks that Ollama's server answers, starts it when it is installed and not running, and downloads the course's
// model when it is missing. When Ollama is not installed it prints the download link and the install command, and
// stops: running an installer is the learner's decision. The lessons' tests never need any of this.
//
// It passes Ollama only the variables it needs (ollamaEnv), so no provider key or other token reaches it.
//
// Exit codes: 0 ready, 1 failed, 2 Ollama is not installed.
import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, openSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { DEFAULT_MODEL, OLLAMA_URL } from "./python-env.mjs";

export const DOWNLOAD = "https://ollama.com/download";
export const EXIT = Object.freeze({ ready: 0, failed: 1, notInstalled: 2 });

/** The model to prepare: COURSE_CHAT_MODEL, as in the lessons, or the course's default. Null when it is not a model name. */
export function chosenModel(env = process.env) {
  const model = env.COURSE_CHAT_MODEL?.trim() || DEFAULT_MODEL;
  return /^[A-Za-z0-9][A-Za-z0-9._\-/]*(:[A-Za-z0-9._\-]+)?$/.test(model) ? model : null;
}

/** What to do when Ollama is missing. Printed only: nothing is installed without the learner. */
export function installHelp(platform = process.platform) {
  const how = {
    darwin: [`Download it from ${DOWNLOAD} and open it once, or install it with Homebrew:`, "", "  brew install ollama"],
    linux: [
      `Install it with Ollama's own installer, a script that may ask for your password. You can read it at that address first (${DOWNLOAD} explains it):`,
      "",
      "  curl -fsSL https://ollama.com/install.sh | sh",
    ],
  }[platform] ?? [`Download it from ${DOWNLOAD} and open it once.`];
  return [
    "Ollama is not installed, or this terminal cannot find it. It is a free program that runs models on your own computer.",
    ...how,
    "",
    "Then open a new terminal, go to the course folder and run `npm run local-model` again.",
  ].join("\n");
}

/**
 * The variables Ollama is given. An allow-list: only what Ollama needs to find its programs, its home folder and its
 * models, a temporary folder, Windows' own folder, Ollama's settings (OLLAMA_*), the proxy settings, the certificates
 * a proxy may need (SSL_CERT_FILE, SSL_CERT_DIR: the server does the downloads), where its graphics-card libraries
 * are (LD_LIBRARY_PATH on Linux, which Ollama's install uses for CUDA and ROCm, and DYLD_LIBRARY_PATH on macOS), and
 * which graphics cards it may use (CUDA_VISIBLE_DEVICES and the like). Everything else stays out, so no key or token reaches it, whatever its name
 * (ANTHROPIC_API_KEY, GITHUB_TOKEN). The server keeps running in the background with what it was given.
 */
const OLLAMA_NEEDS =
  /^(PATH|HOME|USERPROFILE|TMP|TEMP|TMPDIR|OLLAMA_[A-Z0-9_]+|(HTTP|HTTPS|ALL|NO)_PROXY|(http|https|all|no)_proxy|SSL_CERT_FILE|SSL_CERT_DIR|LD_LIBRARY_PATH|DYLD_LIBRARY_PATH|CUDA_VISIBLE_DEVICES|ROCR_VISIBLE_DEVICES|HIP_VISIBLE_DEVICES|GPU_DEVICE_ORDINAL|GGML_VK_VISIBLE_DEVICES|HSA_OVERRIDE_GFX_VERSION)$/;
// A credential is never passed, even under an OLLAMA_ name: OLLAMA_API_KEY signs a client in to ollama.com, and a
// server started here would keep it until it stops.
const CREDENTIAL = /KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH/i;
// Windows reads environment names in any case (Path, PATH and path are one variable), so there the names are matched
// in any case too, and Windows' own folder (SystemRoot), which its programs need to start, is passed as well.
const OLLAMA_NEEDS_ON_WINDOWS = new RegExp(OLLAMA_NEEDS.source.replace("^(", "^(SYSTEMROOT|"), "i");

/** A copy of `env` with only the variables in OLLAMA_NEEDS (OLLAMA_NEEDS_ON_WINDOWS on Windows). */
export function ollamaEnv(env = process.env, platform = process.platform) {
  const needed = platform === "win32" ? OLLAMA_NEEDS_ON_WINDOWS : OLLAMA_NEEDS;
  return Object.fromEntries(Object.entries(env).filter(([name]) => needed.test(name) && !CREDENTIAL.test(name)));
}

/** The names of the downloaded models, or null when the server does not answer. */
export async function listModels(fetchImpl = fetch, timeoutMs = 3000) {
  try {
    const response = await fetchImpl(`${OLLAMA_URL}/api/tags`, { signal: AbortSignal.timeout(timeoutMs) });
    if (!response.ok) return null;
    return ((await response.json()).models ?? []).map((model) => String(model.name));
  } catch {
    return null;
  }
}

/**
 * The one name Ollama gives a model. A name without a tag means ":latest", and Ollama's own registry
 * (registry.ollama.ai) and its "library" folder are left out, so "library/llama3.2" and "llama3.2:latest" are the same
 * model. The tag is kept as it is: it names the size or variant, so "llama3.2:1b" stays a different model.
 */
export function canonicalModel(name) {
  const text = String(name).trim();
  // The tag follows the last ":" after the last "/" (a ":" before it would be a registry's port).
  const colon = text.lastIndexOf(":");
  const [path, tag] = colon > text.lastIndexOf("/") ? [text.slice(0, colon), text.slice(colon + 1)] : [text, "latest"];
  const parts = path.split("/");
  if (parts.length === 3 && parts[0] === "registry.ollama.ai") parts.shift();
  if (parts.length === 2 && parts[0] === "library") parts.shift();
  return `${parts.join("/")}:${tag}`;
}

/** Is `model` among `names`, once both are written the one way canonicalModel writes them? */
export function hasModel(names, model) {
  const wanted = canonicalModel(model);
  return names.some((name) => canonicalModel(name) === wanted);
}

function startServer(launch, env, platform) {
  // The log goes into a new folder of this process's own, so an existing file or folder of that name cannot stop it.
  let log, out;
  try {
    log = join(mkdtempSync(join(tmpdir(), "icode-ollama-")), "ollama-serve.log");
    out = openSync(log, "a");
  } catch (problem) {
    return { problem };
  }
  // This computer only, whatever OLLAMA_HOST says.
  const child = launch("ollama", ["serve"], { detached: true, windowsHide: true, stdio: ["ignore", out, out], env: { ...ollamaEnv(env, platform), OLLAMA_HOST: new URL(OLLAMA_URL).host } });
  child.on?.("error", () => {});
  child.unref?.();
  return { log, child };
}

function pull(model, launch, env, platform) {
  return new Promise((done) => {
    const child = launch("ollama", ["pull", model], { stdio: "inherit", env: { ...ollamaEnv(env, platform), OLLAMA_HOST: new URL(OLLAMA_URL).host } });
    child.on("error", () => done(1));
    child.on("close", (code) => done(code ?? 1));
  });
}

/** The whole check. Every side effect is a parameter, so the tests run it offline. Returns one of EXIT. */
export async function main({
  env = process.env,
  platform = process.platform,
  log = console.log,
  error = console.error,
  run = spawnSync,
  launch = spawn,
  fetchImpl = fetch,
  wait = (ms) => new Promise((done) => setTimeout(done, ms)),
  attempts = 40,
} = {}) {
  const model = chosenModel(env);
  if (!model) {
    error(`COURSE_CHAT_MODEL is not a model name: ${env.COURSE_CHAT_MODEL}`);
    return EXIT.failed;
  }
  let started = false;
  let models = await listModels(fetchImpl);
  if (models === null) {
    const version = run("ollama", ["--version"], { encoding: "utf8", windowsHide: true, env: ollamaEnv(env, platform) });
    if (version.error?.code === "ENOENT") {
      error(installHelp(platform));
      return EXIT.notInstalled;
    }
    if (version.error || version.status !== 0) {
      error(`Ollama is installed and \`ollama --version\` failed: ${version.error?.message ?? (version.stderr || `exit status ${version.status}`).trim()}. Reinstall it from ${DOWNLOAD}, or open the Ollama app once, then run this again.`);
      return EXIT.failed;
    }
    log("Ollama is installed and not running. Starting it in the background ...");
    const server = startServer(launch, env, platform);
    if (server.problem) {
      error(`Could not make a log file for Ollama in ${tmpdir()}: ${server.problem.message}. Run \`ollama serve\` in another terminal, then run this again.`);
      return EXIT.failed;
    }
    for (let i = 0; i < attempts && models === null; i++) {
      await wait(500);
      models = await listModels(fetchImpl);
    }
    if (models === null) {
      server.child.kill?.();
      error(`Ollama did not start. Open the Ollama app, or run \`ollama serve\` in another terminal, then run this again. Its messages are in ${server.log}.`);
      return EXIT.failed;
    }
    started = true;
  }
  log(`ok    Ollama is running${started ? ". It keeps running in the background until you restart the computer" : ""}`);
  if (!hasModel(models, model)) {
    log(`Downloading ${model}${model === DEFAULT_MODEL ? " (about 2 GB, once)" : ""} ...`);
    if ((await pull(model, launch, env, platform)) !== 0) {
      error(`The download of ${model} failed. Check your network connection, your free disk space and the name at https://ollama.com/library, then run this again.`);
      return EXIT.failed;
    }
  }
  log(`ok    ${model} is ready.${model === DEFAULT_MODEL ? " It is free and runs on this computer." : ""}`);
  return EXIT.ready;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) process.exitCode = await main();
