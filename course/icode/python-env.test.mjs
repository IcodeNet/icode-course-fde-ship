import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join } from "node:path";
import { describe, expect, it } from "vitest";
import { atLeast, LIBRARIES, lockCheck, parseVersion, TOOLS, useCourseVenv, venvBin, venvPython } from "./python-env.mjs";

describe("python-env", () => {
  it("reads a version from Python's output", () => {
    expect(parseVersion("Python 3.12.4")).toEqual([3, 12, 4]);
    expect(parseVersion("Python 3.11")).toEqual([3, 11, 0]);
    expect(parseVersion("no version here")).toBeNull();
  });

  it("compares versions as numbers, not as text", () => {
    expect(atLeast([3, 12, 0])).toBe(true);
    expect(atLeast([3, 11, 9])).toBe(false);
    expect(atLeast([3, 13, 1])).toBe(true);
    expect(atLeast([3, 9, 18])).toBe(false);
    expect(atLeast([2, 7, 18])).toBe(false);
    expect(atLeast([4, 0, 0])).toBe(true);
  });

  it("leaves PATH alone when there is no virtual environment", () => {
    const env = { PATH: "/usr/bin" };
    expect(useCourseVenv("/nonexistent-course-root", env).PATH).toBe("/usr/bin");
  });

  it("puts the environment first on a Path key, as Windows names it, without adding a second PATH key", () => {
    const root = mkdtempSync(join(tmpdir(), "icode-venv-"));
    mkdirSync(venvBin(root), { recursive: true });
    writeFileSync(venvPython(root), "");
    const env = useCourseVenv(root, { Path: "C:\\Windows" });
    expect(Object.keys(env).filter((name) => name.toUpperCase() === "PATH")).toEqual(["Path"]);
    expect(env.Path).toBe(venvBin(root) + delimiter + "C:\\Windows");
    rmSync(root, { recursive: true, force: true });
  });

  it("names the environment's executables folder", () => {
    expect(venvBin("/course")).toMatch(/\.venv[\\/](bin|Scripts)$/);
  });

  it("installs only tools that requirements.lock pins", () => {
    const lock = readFileSync(new URL("../../requirements.lock", import.meta.url), "utf8");
    for (const tool of TOOLS) expect(lock).toMatch(new RegExp(`^${tool}==\\d`, "m"));
  });

  it("checks only libraries that requirements.lock pins", () => {
    const lock = readFileSync(new URL("../../requirements.lock", import.meta.url), "utf8");
    for (const name of Object.keys(LIBRARIES)) expect(lock).toMatch(new RegExp(`^${name}==\\d`, "m"));
  });

  // These run the course's own Python, so they need `npm run setup` first, as CI does before `npm run test:tools`.
  describe.skipIf(!existsSync(venvPython()))("the check of the installed packages against requirements.lock", () => {
    it("passes for the environment that setup creates", () => {
      const result = lockCheck();
      expect(result.failures).toEqual([]);
      expect(result.ok).toBe(true);
    });

    it("fails when `pip check` fails without a word on stdout, as it does when pip is missing", () => {
      // A stand-in pip, found first through PYTHONPATH, that only writes to stderr and exits with status 1.
      const folder = mkdtempSync(join(tmpdir(), "icode-nopip-"));
      mkdirSync(join(folder, "pip"));
      writeFileSync(join(folder, "pip", "__init__.py"), "");
      writeFileSync(join(folder, "pip", "__main__.py"), "import sys\nsys.stderr.write('No module named pip\\n')\nsys.exit(1)\n");
      const lock = join(import.meta.dirname, "..", "..", "requirements.lock");
      const result = spawnSync(venvPython(), [join(import.meta.dirname, "lock_check.py"), lock], { encoding: "utf8", env: { ...process.env, PYTHONPATH: folder } });
      rmSync(folder, { recursive: true, force: true });
      expect(result.status).toBe(1);
      expect(result.stdout).toContain("pip check: No module named pip");
      expect(result.stdout).not.toMatch(/^ok$/m);
    });

    it("fails for a package at another version or missing, and skips a package for another system", () => {
      const folder = mkdtempSync(join(tmpdir(), "icode-lock-"));
      const lock = join(folder, "requirements.lock");
      const pydantic = /^pydantic==(\S+)/m.exec(readFileSync(new URL("../../requirements.lock", import.meta.url), "utf8"))[1];
      writeFileSync(
        lock,
        [
          "pydantic==0.0.1 \\",
          "    --hash=sha256:0000",
          "not-a-real-package-icode==1.0",
          // A condition that is never true here: the check leaves this package out.
          "also-not-real-icode==1.0 ; sys_platform == 'no-such-system'",
          "",
        ].join("\n"),
      );
      const result = lockCheck(venvPython(), lock);
      rmSync(folder, { recursive: true, force: true });
      expect(result.ok).toBe(false);
      expect(result.failures).toContain(`pydantic is ${pydantic}, and requirements.lock pins 0.0.1`);
      expect(result.failures).toContain("not-a-real-package-icode 1.0 is not installed");
      expect(result.failures.join("\n")).not.toContain("also-not-real-icode");
    });
  });
});
