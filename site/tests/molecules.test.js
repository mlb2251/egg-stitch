import assert from "node:assert/strict";
import { test } from "node:test";

import { copyInstances, graphOf, moleculeSvg, readMolecule, shortTerm } from "../molecules.js";
import { format, parse } from "../syntax.js";

const read = (text) => {
  let calls = 0;
  return readMolecule(parse(text), () => calls++);
};
const BODY = "(s4 C (s1 H) (s1 H) (s3 C (d1 O) ?#0))";
const LIBRARY = new Map([["fn_0", read(BODY)]]);
const flat = (term) => (Array.isArray(term) ? `(${term.map(flat).join(" ")})` : String(term));

test("abbreviates as the paper does", () => {
  assert.equal(flat(shortTerm(read(BODY))), "(C H H (C O x))");
  assert.equal(flat(shortTerm(read("(m1 Cl (fn_0 (s2 O (s1 H))))"))), "(Cl (f0 (O H)))");
});

test("finds a call's atoms in a differently rooted molecule", () => {
  const graph = graphOf(read("(m1 O (d3 C (s4 C (s1 Cl) (s1 H) (s1 H)) (s2 O (s1 H))))"), LIBRARY, false);
  copyInstances(graphOf(read("(m1 Cl (fn_0 (s2 O (s1 H))))"), LIBRARY, true), graph);
  const tagged = graph.nodes.filter((node) => node.instance === 0).map((node) => node.label);
  assert.deepEqual(tagged.sort(), ["C", "C", "H", "H", "O"]);
});

test("leaves a different molecule untagged", () => {
  const graph = graphOf(read("(m1 O (d1 O))"), LIBRARY, false);
  copyInstances(graphOf(read("(m1 Cl (fn_0 (s2 O (s1 H))))"), LIBRARY, true), graph);
  assert.ok(graph.nodes.every((node) => node.instance === undefined));
});

test("leaves element arguments out of the call's atoms", () => {
  const library = new Map([["fn_0", read("(s4 C (s1 ?#0) (s1 H) ?#1)")]]);
  const graph = graphOf(read("(m1 N (fn_0 Cl (s1 F)))"), library, true);
  const tagged = graph.nodes.filter((node) => node.instance === 0).map((node) => node.label);
  assert.deepEqual(tagged, ["C", "H"]);
});

test("bonds element arguments to the call", () => {
  const library = new Map([
    ["fn_0", read("(s4 C (s1 ?#0) (d1 ?#1) ?#2)")],
    ["fn_1", read("(d2 C (fn_0 H ?#0 (s1 H)))")],
  ]);
  const bonds = (text) =>
    graphOf(read(text), library, false)
      .nodes.find((node) => "call" in node)
      .edges.map(({ to, order }) => `${order}${to.label}`);
  assert.deepEqual(bonds("(m1 N (fn_0 Cl O (s1 F)))"), ["1Cl", "2O", "1F", "1N"]);
  assert.deepEqual(bonds("(m1 N (fn_1 S))"), ["2S", "2N"]);
});

test("draws finite coordinates and escapes labels", () => {
  const svg = moleculeSvg(graphOf(read("(m1 H (s3 N (s1 <b>) (s4 C (s1 H) (s1 H) (s1 Cl))))"), LIBRARY, false));
  assert.doesNotMatch(svg, /NaN|Infinity|<b>/);
});

test("rejects other programs", () => {
  assert.throws(() => read("(+ a b)"));
  assert.throws(() => graphOf(read("a"), LIBRARY, false));
  assert.equal(format("(m1 O (d1 O))", 80), "(m1 O (d1 O))");
});
