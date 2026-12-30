import init, { compress as compressJson } from "./pkg/estitch_wasm.js";

export { init };

/**
 * Learns abstractions from s-expression programs, as `estitch.compress` does in
 * Python. `init()` must have resolved first. Blocks until the search finishes,
 * so call it from a worker.
 */
export function compress(programs, { search, rules = [], ...options }) {
  for (const name of ["input", "output"]) {
    if (name in options) throw new TypeError(`${name} is only meaningful on the command line`);
  }
  const flags = [];
  for (const [name, value] of Object.entries({ search, ...options })) {
    const flag = `--${name.replaceAll("_", "-")}`;
    if (value === true) flags.push(flag);
    else if (value != null && value !== false) flags.push(`${flag}=${value}`);
  }
  // The JSON omits an empty library.
  return { library: [], ...JSON.parse(compressJson(programs, rules.join("\n"), flags)) };
}
