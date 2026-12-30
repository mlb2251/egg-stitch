// Draws programs of the molecules language as in Figure 1 of the paper. An atom
// is `(<bond><degree> <element> <neighbour>...)`, where the bond to its parent is
// `s`, `d` or `t`, or `m` at the root.

const BOND_ORDER = { m: 0, s: 1, d: 2, t: 3 };
const COLORS = ["#0b8fa1", "#7b52ab", "#1e8449", "#2f6fb0", "#c0864d", "#d6457f"];
const PARAMETERS = "xyzwuv";
const MAX_ATOMS = 60;
const SCALE = 30;

export const callColor = (id) => COLORS[id % COLORS.length];
const parameterName = (i) => PARAMETERS[i] ?? `x${i}`;

/**
 * Reads a parsed term into atoms, calls and holes. `nextId` numbers the calls,
 * which are drawn in the same colour wherever they appear. Throws if the term
 * isn't a molecule.
 */
export function readMolecule(term, nextId) {
  if (typeof term === "string") {
    const hole = term.match(/^\?#(\d+)$/);
    return hole ? { hole: Number(hole[1]) } : { symbol: term };
  }
  const [head, ...rest] = term;
  if (/^fn_\d+$/.test(head)) {
    const id = nextId();
    return { call: head, id, args: rest.map((arg) => readMolecule(arg, nextId)) };
  }
  if (!/^[msdt]\d$/.test(head) || rest.length === 0) throw new Error("not a molecule");
  const [element, ...neighbours] = rest.map((part) => readMolecule(part, nextId));
  if (neighbours.some((neighbour) => "symbol" in neighbour)) throw new Error("not a molecule");
  return { order: BOND_ORDER[head[0]], element, neighbours };
}

const shortName = (call) => call.replace("fn_", "f");

/** A coloured leaf for `layout`. */
class CallName {
  constructor({ call, id }) {
    this.text = shortName(call);
    this.color = callColor(id);
  }
  toString() {
    return this.text;
  }
}

/** The paper's short notation for a molecule, e.g. `(N H H (f0 (O H)))`. */
export function shortTerm(molecule) {
  if ("symbol" in molecule) return molecule.symbol;
  if ("hole" in molecule) return parameterName(molecule.hole);
  const [head, children] =
    "call" in molecule
      ? [new CallName(molecule), molecule.args]
      : [shortTerm(molecule.element), molecule.neighbours];
  return children.length > 0 ? [head, ...children.map(shortTerm)] : head;
}

/** `f0 = λx. body` for an abstraction, as text before the body. */
export const definition = (name, arity) => {
  const parameters = Array.from({ length: arity }, (_, i) => parameterName(i)).join(" ");
  return `${shortName(name)} = ${arity > 0 ? `λ${parameters}. ` : ""}`;
};

/** A molecular graph under construction. */
class Graph {
  nodes = [];

  add(label, properties) {
    const node = { label, edges: [], ...properties };
    this.nodes.push(node);
    return node;
  }

  connect(a, b, order) {
    a.edges.push({ to: b, order });
    b.edges.push({ to: a, order });
  }
}

/** The order of the bond to a molecule from its parent. */
function bondOrder(molecule, library) {
  return "call" in molecule ? bondOrder(library.get(molecule.call), library) : (molecule.order ?? 1);
}

/** The order of the bond to the atom whose element is the given hole, if there is one. */
function elementBondOrder(body, hole, library) {
  if (body.element?.hole === hole) return body.order;
  for (const [i, part] of (body.neighbours ?? body.args ?? []).entries()) {
    const order =
      "call" in body && part.hole === hole
        ? elementBondOrder(library.get(body.call), i, library)
        : elementBondOrder(part, hole, library);
    if (order !== undefined) return order;
  }
}

/**
 * Builds the graph of a molecule. `library` maps the names of abstractions to
 * their bodies. Calls become single nodes or, if `expand` is set, the atoms they
 * stand for, tagged with the call's id.
 */
export function graphOf(molecule, library, expand) {
  const graph = new Graph();
  /** Follows holes to the argument they stand for, and the scope it lives in. */
  const resolve = (part, scope) => {
    while ("hole" in part && scope) [part, scope] = [scope.args[part.hole], scope.outer];
    return [part, scope];
  };
  /** Adds `part`, returning its node and the order of the bond to its parent. */
  const build = (unresolved, unresolvedScope) => {
    const [part, scope] = resolve(unresolved, unresolvedScope);
    if ("hole" in part) return { node: graph.add(parameterName(part.hole), { variable: true }), order: 1 };
    if ("call" in part) {
      if (expand) {
        const body = library.get(part.call);
        return build(body, { args: part.args, outer: scope, id: scope?.id ?? part.id });
      }
      const node = graph.add(shortName(part.call), { call: part.id });
      part.args.forEach((arg, i) => {
        if (!("symbol" in arg)) return attach(node, arg, scope);
        // The root of a molecule has order 0, but here it is bonded to the call.
        const order = elementBondOrder(library.get(part.call), i, library) || 1;
        graph.connect(node, graph.add(arg.symbol, {}), order);
      });
      return { node, order: bondOrder(part, library) };
    }
    if ("symbol" in part) throw new Error("not a molecule");
    // An element passed as an argument belongs to the caller.
    const [element, owner] = resolve(part.element, scope);
    const label = element.symbol ?? parameterName(element.hole);
    const node = graph.add(label, { atom: true, instance: owner?.id });
    for (const neighbour of part.neighbours) attach(node, neighbour, scope);
    return { node, order: part.order };
  };
  const attach = (node, part, scope) => {
    const child = build(part, scope);
    graph.connect(node, child.node, child.order);
  };
  const { node, order } = build(molecule, undefined);
  if (order > 0) graph.connect(node, graph.add("{parent}", { variable: true }), order);
  return graph;
}

/** Copies the call ids of `tagged`'s atoms to the same atoms of `graph`, if they are the same molecule. */
export function copyInstances(tagged, graph) {
  const code = (node, parent) => {
    const children = node.edges.filter(({ to }) => to !== parent);
    return `${node.label}(${children.map(({ to, order }) => order + code(to, node)).sort()})`;
  };
  const match = (from, fromParent, to, toParent) => {
    to.instance = from.instance;
    const free = from.edges.filter((edge) => edge.to !== fromParent);
    for (const edge of to.edges) {
      if (edge.to === toParent) continue;
      const wanted = edge.order + code(edge.to, to);
      const i = free.findIndex((other) => other.order + code(other.to, from) === wanted);
      match(free.splice(i, 1)[0].to, from, edge.to, to);
    }
  };
  const root = graph.nodes[0];
  const start = tagged.nodes.find((node) => node.label === root.label && code(node) === code(root));
  if (start) match(start, undefined, root, undefined);
}

/** Folds hydrogens into the atoms they're on, except where that would crowd a label. */
function foldHydrogens(graph) {
  const isHydrogen = (node) => node.atom && node.label === "H" && node.edges.length === 1;
  const folded = new Set();
  for (const node of graph.nodes) {
    node.hydrogens = 0;
    if (!node.atom || isHydrogen(node)) continue;
    const hydrogens = node.edges.filter(({ to }) => isHydrogen(to));
    const others = node.edges.length - hydrogens.length;
    if (node.label === "C" && others > 0) node.label = "";
    else if (others > 1) continue;
    else node.hydrogens = hydrogens.length;
    for (const { to } of hydrogens) folded.add(to);
  }
  const nodes = graph.nodes.filter((node) => !folded.has(node));
  for (const node of nodes) node.edges = node.edges.filter(({ to }) => !folded.has(to));
  return nodes;
}

/** Every ordering of `items`. */
function permutations(items) {
  if (items.length <= 1) return [items];
  return items.flatMap((item, i) => permutations(items.toSpliced(i, 1)).map((rest) => [item, ...rest]));
}

/** The angles by which bonds may leave a node, relative to the bond that enters it. */
function turns(node) {
  const count = node.edges.length - 1;
  const orders = node.edges.map(({ order }) => order);
  const straight = "call" in node || orders.includes(3) || orders.filter((order) => order === 2).length > 1;
  if (count === 1) return straight ? [[0]] : [[60], [-60]];
  if (count === 2) return permutations([60, -60]);
  if (count === 3) return permutations([90, 0, -90]);
  return [Array.from({ length: count }, (_, i) => 360 * ((i + 1) / (count + 1)) - 180)];
}

/** The nodes in order of distance from `start`, with the node each is reached from. */
function walk(start) {
  const order = [{ node: start, parent: null, depth: 0 }];
  for (const { node, parent, depth } of order) {
    for (const { to } of node.edges) if (to !== parent) order.push({ node: to, parent: node, depth: depth + 1 });
  }
  return order;
}

/** Bonds are longer next to wide labels. */
const bondLength = (a, b) => Math.max(...[a, b].map((node) => ("call" in node ? 1.35 : node.label.length > 4 ? 1.7 : 1)));

/** Sets `x` and `y` on each node, keeping atoms apart. */
function place(nodes) {
  // Starting from an end means that every other node is entered by a bond.
  const order = walk(walk(nodes[0]).at(-1).node);
  const root = order[0].node;
  const choices = new Map(nodes.map((node) => [node, node === root ? [[0]] : turns(node)]));
  // Alternating turns make a chain zigzag.
  const chosen = new Map(order.map(({ node, depth }) => [node, depth % Math.min(2, choices.get(node).length)]));
  const position = () => {
    Object.assign(root, { x: 0, y: 0, angle: 0 });
    for (const { node, parent } of order) {
      const angles = choices.get(node)[chosen.get(node)];
      node.edges.filter(({ to }) => to !== parent).forEach(({ to }, i) => {
        to.angle = node.angle + angles[i];
        const length = bondLength(node, to);
        to.x = node.x + length * Math.cos((to.angle * Math.PI) / 180);
        to.y = node.y + length * Math.sin((to.angle * Math.PI) / 180);
      });
    }
  };
  const extent = (angle) => {
    const [c, s] = [Math.cos((angle * Math.PI) / 180), Math.sin((angle * Math.PI) / 180)];
    const heights = nodes.map(({ x, y }) => s * x + c * y);
    return Math.max(...heights) - Math.min(...heights);
  };
  const rotations = Array.from({ length: 12 }, (_, i) => i * 30);
  const energy = () => {
    position();
    let overlap = 0;
    nodes.forEach((a, i) => {
      for (const b of nodes.slice(i + 1)) overlap += Math.max(0, 1.5 - Math.hypot(a.x - b.x, a.y - b.y)) ** 2;
    });
    return overlap * 10 + Math.min(...rotations.map(extent));
  };
  let best = energy();
  for (let improved = true; improved; ) {
    improved = false;
    for (const { node } of order) {
      for (let i = 0; i < choices.get(node).length; i++) {
        const previous = chosen.get(node);
        chosen.set(node, i);
        const candidate = energy();
        if (candidate < best - 1e-6) [best, improved] = [candidate, true];
        else chosen.set(node, previous);
      }
    }
  }
  position();
  const heights = rotations.map(extent);
  const angle = (rotations[heights.findIndex((h) => h < Math.min(...heights) + 1e-6)] * Math.PI) / 180;
  for (const node of nodes) {
    const { x, y } = node;
    node.x = Math.cos(angle) * x - Math.sin(angle) * y;
    node.y = Math.sin(angle) * x + Math.cos(angle) * y;
  }
}

const escape = (text) => text.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

/** SVG text for a node's label, or nothing for a bare carbon. */
function labelSvg(node, x, y) {
  if (!node.label && !node.hydrogens) return "";
  const symbol = escape(node.label);
  const count = node.hydrogens > 1 ? `<tspan dy="3" font-size="10">${node.hydrogens}</tspan>` : "";
  const reset = count ? ' dy="-3"' : "";
  // The bonded atom sits on the node, with its hydrogens on the far side.
  const flipped = node.hydrogens > 0 && node.edges.some(({ to }) => to.x > node.x + 0.3);
  const text = flipped
    ? `H${count}<tspan${reset}>${symbol}</tspan>`
    : symbol + (node.hydrogens > 0 ? `H${count}` : "");
  const anchor = node.hydrogens === 0 ? "middle" : flipped ? "end" : "start";
  const shift = { middle: 0, end: 5, start: -5 }[anchor];
  const color = "call" in node ? callColor(node.call) : node.instance === undefined ? "" : callColor(node.instance);
  const style = color ? ` style="fill:${color};font-weight:700"` : node.variable ? ' font-style="italic"' : "";
  const radius = node.label.length > 2 ? 4 * node.label.length : 9;
  return (
    `<ellipse class="gap" cx="${x}" cy="${y}" rx="${radius}" ry="9"/>` +
    `<text x="${x + shift}" y="${y + 5}" text-anchor="${anchor}"${style}>${text}</text>`
  );
}

/** SVG text for a graph from `graphOf`, or null if it is too large to draw. */
export function moleculeSvg(graph) {
  const nodes = foldHydrogens(graph);
  if (nodes.length > MAX_ATOMS) return null;
  if (nodes.length > 1) place(nodes);
  else Object.assign(nodes[0], { x: 0, y: 0 });
  const at = (value) => Math.round(value * SCALE * 10) / 10;
  let bonds = "";
  for (const [i, a] of nodes.entries()) {
    for (const { to: b, order } of a.edges) {
      if (nodes.indexOf(b) < i) continue;
      const [nx, ny] = [a.y - b.y, b.x - a.x];
      const color = a.instance !== undefined && a.instance === b.instance ? ` style="stroke:${callColor(a.instance)};stroke-width:2.5"` : "";
      for (const offset of { 1: [0], 2: [-0.07, 0.07], 3: [-0.11, 0, 0.11] }[order]) {
        const [dx, dy] = [nx * offset, ny * offset];
        bonds += `<line x1="${at(a.x + dx)}" y1="${at(a.y + dy)}" x2="${at(b.x + dx)}" y2="${at(b.y + dy)}"${color}/>`;
      }
    }
  }
  const labels = nodes.map((node) => labelSvg(node, at(node.x), at(node.y))).join("");
  const margin = Math.max(24, ...nodes.map((node) => 4.5 * node.label.length));
  const [xs, ys] = [nodes.map((node) => at(node.x)), nodes.map((node) => at(node.y))];
  const [left, top] = [Math.min(...xs) - margin, Math.min(...ys) - 12];
  const [width, height] = [Math.max(...xs) + margin - left, Math.max(...ys) + 12 - top];
  return `<svg class="molecule" aria-hidden="true" width="${width}" viewBox="${left} ${top} ${width} ${height}">${bonds}${labels}</svg>`;
}
