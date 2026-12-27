import { describe, expect, it } from "vitest";
import { workshopPorts } from "./ports.mjs";

describe("workshop ports", () => {
  it("are 4317, 4318 and 5173 by default, each with what it is", () => {
    expect(workshopPorts({})).toEqual([
      { port: 4317, name: "the Workshop API" },
      { port: 4318, name: "the Workshop sandbox" },
      { port: 5173, name: "the workshop page" },
    ]);
  });

  it("follow WORKSHOP_API_PORT and WORKSHOP_SANDBOX_PORT, as the engine does", () => {
    const ports = workshopPorts({ WORKSHOP_API_PORT: "4417", WORKSHOP_SANDBOX_PORT: "4418" }).map(({ port }) => port);
    expect(ports).toEqual([4417, 4418, 5173]);
  });

  it("keep the default for a value that is empty or not a port", () => {
    for (const value of ["", "abc", "0", "70000", "43.5"]) {
      expect(workshopPorts({ WORKSHOP_API_PORT: value, WORKSHOP_SANDBOX_PORT: value }).map(({ port }) => port)).toEqual([4317, 4318, 5173]);
    }
  });
});
