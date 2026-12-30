import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { before, test } from "node:test";

import { compress, init } from "../estitch.js";

const NAMES = ["p", "q", "r", "s", "t"];
const PROGRAMS = NAMES.map((x) => `(f (g a (h ${x} b)) (g c d))`);

before(async () => {
  await init({ module_or_path: await readFile(new URL("../pkg/estitch_wasm_bg.wasm", import.meta.url)) });
});

test("finds an abstraction", () => {
  const result = compress(PROGRAMS, { search: "best-first" });
  assert.deepEqual(result.original_programs, PROGRAMS);
  assert.equal(result.library.length, 1);
  assert.deepEqual(result.rewritten_programs, NAMES.map((x) => `(fn_0 ${x})`));
  assert.ok(result.elapsed_secs >= 0 && result.timestamp > 1.7e9);
});

test("options reach the search", () => {
  assert.deepEqual(compress(PROGRAMS, { search: "best-first", num_abstractions: 0 }).library, []);
});

test("smc runs without a seed", () => {
  const options = { search: "smc", num_steps: 20, num_particles: 100, temperature: 10 };
  assert.equal(compress(PROGRAMS, options).search, "smc");
});

test("rules are applied", () => {
  const result = compress(["(+ (f x) 0)"], { search: "best-first", rules: ["zero: (+ ?a 0) => ?a"] });
  assert.ok(result.cost_after_rewrites < result.initial_cost);
});

test("bad input throws", () => {
  assert.throws(() => compress(PROGRAMS, { search: "nonsense" }), /nonsense/);
  assert.throws(() => compress(PROGRAMS, { search: "best-first", rules: ["no arrow: (f a)"] }), /missing arrow/);
  assert.throws(() => compress(["(f a"], { search: "best-first" }), Error);
  // A rejected call leaves the module usable.
  assert.equal(compress(PROGRAMS, { search: "best-first" }).library.length, 1);
});
