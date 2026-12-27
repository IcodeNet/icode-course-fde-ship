// The ports a workshop serves on, as the pinned Icode Workshop engine chooses them (packages/web), so the browser test
// checks the ports the workshop it starts will really use, before it starts and after it stops.
//
// - The Workshop API runs the tests, reads and saves the playground files, and records the track: 4317, or
//   WORKSHOP_API_PORT when that is set.
// - The Workshop sandbox is a second address the page loads lesson previews and apps from, in frames, so they cannot
//   reach the page itself: 4318, or WORKSHOP_SANDBOX_PORT when that is set.
// - The Vite page is the workshop as the learner sees it in the browser: always 5173, which the engine does not let
//   anyone change.
export const DEFAULT_API_PORT = 4317;
export const DEFAULT_SANDBOX_PORT = 4318;
export const PAGE_PORT = 5173;

/** A port number from an environment variable, or `fallback` when it is not set or is not a port (1 to 65535). */
function portFrom(value, fallback) {
  const port = Number(value);
  return value !== undefined && value !== "" && Number.isInteger(port) && port > 0 && port < 65536 ? port : fallback;
}

/** The workshop's ports for an environment, each with what it is: [{ port, name }], API first and the page last. */
export function workshopPorts(env = process.env) {
  return [
    { port: portFrom(env.WORKSHOP_API_PORT, DEFAULT_API_PORT), name: "the Workshop API" },
    { port: portFrom(env.WORKSHOP_SANDBOX_PORT, DEFAULT_SANDBOX_PORT), name: "the Workshop sandbox" },
    { port: PAGE_PORT, name: "the workshop page" },
  ];
}
