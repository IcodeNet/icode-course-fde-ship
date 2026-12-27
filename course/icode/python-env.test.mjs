import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join } from "node:path";
import { describe, expect, it } from "vitest";
import { LIBRARIES, TOOLS, atLeast, parseVersion, useCourseVenv, venvBin, venvPython } from "./python-env.mjs";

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
});
