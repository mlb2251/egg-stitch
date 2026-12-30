import assert from "node:assert/strict";
import { test } from "node:test";

import { indentation, programSpans, ruleSpans, splitPrograms, unmatchedParens } from "../syntax.js";

/** The highlighted pieces of `text` with their classes. */
const pieces = (spans, text) => spans(text).map(({ from, to, className }) => [text.slice(from, to), className]);

test("splits programs across and within lines", () => {
  assert.deepEqual(splitPrograms("(f a)\n\n(g\n   (h b)\n   c) x\n(k)"), ["(f a)", "(g (h b) c)", "x", "(k)"]);
  assert.deepEqual(splitPrograms(" \n"), []);
});

test("reports the line of a stray parenthesis", () => {
  assert.throws(() => splitPrograms("(f a)\n(g (h b)"), /Unmatched "\(" on line 2/);
  assert.throws(() => splitPrograms("(f a))"), /Unmatched "\)" on line 1/);
  assert.deepEqual(unmatchedParens(") (a (b)"), [0, 2]);
});

test("highlights operators", () => {
  assert.deepEqual(pieces(programSpans, "(+ (f a) b)"), [["+", "operator"], ["f", "operator"]]);
});

test("colours variables alike on both sides of a rule", () => {
  assert.deepEqual(pieces(ruleSpans, "comm: (+ ?x ?y) <=> (+ ?y ?x) // note: ?x\nz: ?y => ?y"), [
    ["comm:", "rule-name"],
    ["?x", "arg0"],
    ["?y", "arg1"],
    ["<=>", "arrow"],
    ["?y", "arg1"],
    ["?x", "arg0"],
    ["// note: ?x", "comment"],
    ["z:", "rule-name"],
    ["?y", "arg0"],
    ["=>", "arrow"],
    ["?y", "arg0"],
  ]);
  assert.deepEqual(pieces(ruleSpans, "constant_folding: !round (params (places 3))"), [
    ["constant_folding:", "rule-name"],
    ["!round", "arrow"],
  ]);
});

test("indents inside the innermost open parenthesis", () => {
  assert.equal(indentation("(f a)"), 0);
  assert.equal(indentation("(f a\n  (g b"), 4);
});
