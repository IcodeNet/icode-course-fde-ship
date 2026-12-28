// The course's Python environment: a virtual environment in course/.venv, made by `npm run setup` and checked by
// `npm run doctor`. The workshop's Python adapter runs `python3 -m pytest`, so the environment's `bin` folder (`Scripts` on
// Windows) goes first on PATH for every course command (run.mjs, acceptance.mjs).
//
//   node icode/python-env.mjs setup       create .venv and install the pinned packages (the track's `setup` script)
//   node icode/python-env.mjs doctor      check Python, the packages, the uv, ruff and mypy commands, and Ollama, which is
//                                         optional (the track's `doctor` script)
//   node icode/python-env.mjs typecheck   mypy in strict mode on every step's solution code, then ruff's lint and format checks
//   node icode/python-env.mjs repo-tests  the repository's own tests (tests/ at the repository root)
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const MIN_PYTHON = [3, 12];
// The command-line tools that the course uses, as in courses 1 and 2. requirements.lock pins them, and setup installs them
// into course/.venv, so the learner installs nothing else by hand.
export const TOOLS = ["uv", "ruff", "mypy"];
// The libraries that the lessons import, by package name and by the name Python imports them as: Pydantic (the shape
// of settings and records), packaging (version numbers compared as numbers), pydantic-settings (settings read
// from the environment), FastAPI and httpx (the service and its tests in memory), PyYAML (Compose files and workflows),
// PyJWT with cryptography (tokens signed and checked in the tests, from Module 2), and boto3 with moto (AWS Secrets
// Manager played in memory, from Module 3). Each module adds the libraries it uses when it is written, and the doctor
// imports each.
export const LIBRARIES = {
  pydantic: "pydantic",
  packaging: "packaging",
  "pydantic-settings": "pydantic_settings",
  fastapi: "fastapi",
  httpx: "httpx",
  pyyaml: "yaml",
  pyjwt: "jwt",
  cryptography: "cryptography",
  boto3: "boto3",
  moto: "moto",
};
// Ollama is optional: no test needs it. It runs a free model on this computer for a learner who wants to try a real
// one in the capstone's intake extraction, and `npm run local-model` prepares it. 11434 is Ollama's own default port.
export const OLLAMA_URL = "http://127.0.0.1:11434";
export const DEFAULT_MODEL = "llama3.2";
const PYTHON_DOWNLOAD = "https://www.python.org/downloads/";

const here = dirname(fileURLToPath(import.meta.url));
export const courseRoot = resolve(here, "..");
export const repoRoot = resolve(courseRoot, "..");

/** The virtual environment's folder of executables. */
export const venvBin = (root = courseRoot) => join(root, ".venv", process.platform === "win32" ? "Scripts" : "bin");
export const venvPython = (root = courseRoot) => join(venvBin(root), process.platform === "win32" ? "python.exe" : "python");

/** Put the virtual environment first on `env.PATH` (when it exists), so `python3` and `pytest` are the course's own. */
export function useCourseVenv(root = courseRoot, env = process.env) {
  if (existsSync(venvPython(root))) {
    // Windows names it Path; a second PATH key would hide the inherited folders, so the existing key is updated.
    const key = Object.keys(env).find((name) => name.toUpperCase() === "PATH") ?? "PATH";
    env[key] = venvBin(root) + delimiter + (env[key] ?? "");
    env.VIRTUAL_ENV = join(root, ".venv");
  }
  return env;
}

/** `[3, 12]` from "Python 3.12.4", or null. */
export function parseVersion(text) {
  const match = /(\d+)\.(\d+)(?:\.(\d+))?/.exec(text);
  return match ? [Number(match[1]), Number(match[2]), Number(match[3] ?? 0)] : null;
}
/** True when `version` is `minimum` or later, compared as numbers (3.9 is older than 3.11). */
export function atLeast(version, minimum = MIN_PYTHON) {
  for (let i = 0; i < minimum.length; i++) {
    if ((version[i] ?? 0) !== minimum[i]) return (version[i] ?? 0) > minimum[i];
  }
  return true;
}

function run(command, args, options = {}) {
  return spawnSync(command, args, { encoding: "utf8", ...options });
}

/** A Python 3.12 or later on PATH: PYTHON, python3, python. Returns {command, version} or null. */
export function findPython(candidates = [process.env.PYTHON, "python3", "python"].filter(Boolean)) {
  for (const command of candidates) {
    const result = run(command, ["--version"]);
    const version = result.status === 0 ? parseVersion(result.stdout + result.stderr) : null;
    if (version && atLeast(version)) return { command, version };
  }
  return null;
}

/**
 * Runs icode/lock_check.py with the environment's Python: are the packages requirements.lock pins installed, at those
 * versions, and does \`pip check\` pass? pip checks the hashes of what it downloads, but trusts a package that is
 * already installed at the pinned version; this check covers versions, not the files already installed (see
 * lock_check.py). Returns { ok, failures, notes }: the lines that fail the check, and the "note" lines that do not.
 */
export function lockCheck(python = venvPython(), lock = join(repoRoot, "requirements.lock")) {
  const result = run(python, [join(here, "lock_check.py"), lock]);
  const lines = (result.stdout ?? "").split("\n").map((line) => line.trim()).filter(Boolean);
  const failures = lines.filter((line) => line !== "ok" && !line.startsWith("note  "));
  if (result.status !== 0 && !failures.length) failures.push((result.stderr || `lock_check.py stopped with exit status ${result.status}`).trim());
  return { ok: result.status === 0, failures, notes: lines.filter((line) => line.startsWith("note  ")).map((line) => line.slice(6)) };
}

function setup() {
  const found = findPython();
  if (!found) {
    console.error(`Python ${MIN_PYTHON.join(".")} or later is not on your PATH. Install it from ${PYTHON_DOWNLOAD}, then run \`npm run setup\` again.`);
    return 1;
  }
  console.log(`Using Python ${found.version.join(".")} (${found.command}).`);
  if (!existsSync(venvPython())) {
    console.log("Creating the virtual environment in course/.venv ...");
    if (run(found.command, ["-m", "venv", join(courseRoot, ".venv")], { stdio: "inherit" }).status !== 0) {
      console.error("Could not create the virtual environment. On Debian and Ubuntu, install the python3-venv package first.");
      return 1;
    }
  }
  const python = venvPython();
  // An environment that exists but has no working pip (an interrupted set-up, or a Python upgraded underneath it) is
  // repaired with ensurepip; if that fails too, the learner is told how to make it again. Nothing is deleted here.
  if (run(python, ["-m", "pip", "--version"]).status !== 0) {
    console.log("The virtual environment in course/.venv has no working pip. Repairing it with ensurepip ...");
    const repaired = run(python, ["-m", "ensurepip", "--upgrade"], { stdio: "inherit" }).status === 0 && run(python, ["-m", "pip", "--version"]).status === 0;
    if (!repaired) {
      console.error("The virtual environment in course/.venv cannot be repaired. Delete the course/.venv folder, then run `npm run setup` again.");
      return 1;
    }
  }
  console.log("Installing the pinned packages from requirements.lock ...");
  const args = ["-m", "pip", "install", "--disable-pip-version-check", "-r", join(repoRoot, "requirements.lock")];
  if (run(python, args, { stdio: "inherit" }).status !== 0) {
    console.error("Installing the Python packages failed. Check your network connection and run `npm run setup` again.");
    return 1;
  }
  // pip leaves a package that is already installed at the pinned version as it is, so the result is checked as well.
  const lock = lockCheck(python);
  if (!lock.ok) {
    console.error("The packages in course/.venv do not match requirements.lock:");
    for (const line of lock.failures) console.error("  " + line);
    console.error("Delete the course/.venv folder, then run `npm run setup` again to install them all from requirements.lock.");
    return 1;
  }
  console.log(`Python environment ready, with ${TOOLS.join(", ")} in course/.venv. The tests need no network and no API key.`);
  console.log("To try a real model for free on this computer later, run `npm run local-model`: it checks Ollama and downloads " + DEFAULT_MODEL + ".");
  return 0;
}

const IMPORT_CHECK = [
  `import importlib.metadata as m, pytest, mypy, ${Object.values(LIBRARIES).join(", ")}`,
  `print(' '.join(f'{n}={m.version(n)}' for n in ${JSON.stringify(["pytest", ...TOOLS, ...Object.keys(LIBRARIES)]).replaceAll('"', "'")}))`,
].join("; ");

async function doctor() {
  let failed = false;
  const python = existsSync(venvPython()) ? venvPython() : null;
  if (!python) {
    console.error("FAIL  There is no virtual environment in course/.venv. Run `npm run setup`.");
    return 1;
  }
  const version = parseVersion(run(python, ["--version"]).stdout);
  if (version && atLeast(version)) console.log(`ok    Python ${version.join(".")} in course/.venv`);
  else {
    console.error(`FAIL  The virtual environment's Python is older than ${MIN_PYTHON.join(".")}. Delete course/.venv and run \`npm run setup\`.`);
    failed = true;
  }
  const imports = run(python, ["-c", IMPORT_CHECK]);
  if (imports.status === 0) console.log(`ok    Packages: ${imports.stdout.trim()}`);
  else {
    console.error("FAIL  The course packages are not installed. Run `npm run setup`.");
    failed = true;
  }
  // The versions are checked against requirements.lock. The files of packages already installed are not checked
  // again (pip keeps no copy to compare with), and the doctor says so.
  const lock = lockCheck(python);
  if (lock.ok) {
    console.log("ok    The installed packages are the versions requirements.lock pins, and `pip check` passes");
    console.log("note  pip checks a package's fingerprint (its hash in requirements.lock) only when it downloads it, so packages already installed are not checked that way again. To reinstall them all from requirements.lock, delete course/.venv and run `npm run setup`.");
  } else {
    console.error("FAIL  The packages in course/.venv do not match requirements.lock. Delete course/.venv and run `npm run setup`:");
    for (const line of lock.failures) console.error("      " + line);
    failed = true;
  }
  for (const line of lock.notes) console.log("note  " + line);
  for (const tool of TOOLS) {
    const result = run(join(venvBin(), process.platform === "win32" ? `${tool}.exe` : tool), ["--version"]);
    if (result.status === 0) console.log(`ok    ${result.stdout.trim()} (course/.venv)`);
    else {
      console.error(`FAIL  ${tool} does not run from course/.venv. Run \`npm run setup\`.`);
      failed = true;
    }
  }
  // Ollama is optional for the tests and needed only to try a real model for free, so its absence is a warning.
  try {
    const response = await fetch(`${OLLAMA_URL}/api/tags`, { signal: AbortSignal.timeout(2000) });
    const models = ((await response.json()).models ?? []).map((model) => model.name);
    if (models.some((name) => name === DEFAULT_MODEL || name === DEFAULT_MODEL + ":latest"))
      console.log(`ok    Ollama is running and has ${DEFAULT_MODEL}`);
    else console.log(`warn  Ollama is running but ${DEFAULT_MODEL} is not downloaded. Run \`npm run local-model\`.`);
  } catch {
    console.log("warn  Ollama does not answer on 127.0.0.1:11434. The tests do not need it. To try a real model for free, run `npm run local-model`: it starts Ollama, or shows how to install it.");
  }
  return failed ? 1 : 0;
}

/** Each step folder's `solution/`, in step order. */
export function solutionFolders(root = courseRoot) {
  const exercises = join(root, "exercises");
  return readdirSync(exercises, { withFileTypes: true })
    .filter((entry) => entry.isDirectory() && existsSync(join(exercises, entry.name, "solution", "main.py")))
    .map((entry) => join(exercises, entry.name, "solution"))
    .sort();
}

/** mypy in strict mode on each solution, one folder at a time (every step has its own main.py), then ruff. */
function typecheck() {
  const python = existsSync(venvPython()) ? venvPython() : null;
  if (!python) {
    console.error("There is no virtual environment in course/.venv. Run `npm run setup`.");
    return 1;
  }
  let failed = false;
  for (const folder of solutionFolders()) {
    // The step's own code, not its tests: the tests are the specification, written for pytest to read.
    const files = readdirSync(folder).filter((name) => name.endsWith(".py") && !name.startsWith("test_"));
    const result = run(python, ["-m", "mypy", "--strict", "--cache-dir", join(tmpdir(), "icode-course-mypy-cache"), ...files], { cwd: folder, stdio: "inherit" });
    if (result.status !== 0) failed = true;
  }
  for (const args of [["check", "."], ["format", "--check", "."]]) {
    if (run(python, ["-m", "ruff", ...args], { cwd: repoRoot, stdio: "inherit" }).status !== 0) failed = true;
  }
  return failed ? 1 : 0;
}

function repoTests() {
  const python = existsSync(venvPython()) ? venvPython() : null;
  if (!python) {
    console.error("There is no virtual environment in course/.venv. Run `npm run setup`.");
    return 1;
  }
  return run(python, ["-m", "pytest"], { cwd: repoRoot, stdio: "inherit" }).status ?? 1;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const command = process.argv[2];
  if (command === "setup") process.exitCode = setup();
  else if (command === "doctor") process.exitCode = await doctor();
  else if (command === "typecheck") process.exitCode = typecheck();
  else if (command === "repo-tests") process.exitCode = repoTests();
  else {
    console.error("Usage: node icode/python-env.mjs setup|doctor|typecheck|repo-tests");
    process.exitCode = 2;
  }
}
