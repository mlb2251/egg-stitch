/** Parses an s-expression into nested arrays of strings. */
export function parse(text) {
  const stack = [[]];
  for (const token of text.match(/[()]|[^\s()]+/g) ?? []) {
    if (token === "(") stack.push([]);
    else if (token === ")") {
      const done = stack.pop();
      stack.at(-1).push(done);
    } else stack.at(-1).push(token);
  }
  return stack[0][0];
}

/** Creates an element holding the given nodes and strings. */
export function element(tag, className, ...children) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.append(...children);
  return node;
}

const isAbstraction = (node) => typeof node === "string" && /^fn_\d+$/.test(node);

/** Renders a parsed term, colouring abstraction names and their arguments. */
export function termNode(node) {
  if (typeof node === "string") {
    if (isAbstraction(node)) return element("span", "fn", node);
    const argument = node.match(/^\?#(\d+)$/);
    return argument ? element("span", `var arg${argument[1] % 4}`, node) : node;
  }
  const out = element("span", "", "(");
  node.forEach((child, i) => {
    if (i > 0) out.append(" ");
    const part = termNode(child);
    out.append(i > 0 && isAbstraction(node[0]) ? element("span", `arg${(i - 1) % 4}`, part) : part);
  });
  out.append(")");
  return out;
}

/** Evaluates an arithmetic term. */
function number(node) {
  if (typeof node === "string") return node === "pi" ? Math.PI : Number(node);
  const [op, ...args] = node;
  const [a, b] = args.map(number);
  return { "+": a + b, "-": a - b, "*": a * b, "/": a / b, tan: Math.tan(a) }[op];
}

/** Wraps SVG text in the transform `(M scale angle x y)`. */
function transformed(body, [, ...args]) {
  const [scale, angle, x, y] = args.map(number);
  const [c, s] = [scale * Math.cos(angle), scale * Math.sin(angle)];
  const matrix = [c, s, -s, c, x, y];
  if (!matrix.every(Number.isFinite)) throw new Error("not a drawing");
  return `<g transform="matrix(${matrix.join(" ")})">${body}</g>`;
}

const SHAPES = {
  l: '<line x1="0" y1="0" x2="1" y2="0"/>',
  c: '<circle r="0.5"/>',
  r: '<rect x="-0.5" y="-0.5" width="1" height="1"/>',
};

/** SVG text for a term of the nuts-and-bolts drawing language. */
function shapes(node) {
  if (typeof node === "string" && node in SHAPES) return SHAPES[node];
  const [op, ...args] = node;
  if (op === "C") return args.map(shapes).join("");
  if (op === "T") return transformed(shapes(args[0]), args[1]);
  if (op === "repeat") {
    const [body, count, step] = [shapes(args[0]), number(args[1]), args[2]];
    if (!(count <= 100)) throw new Error("not a drawing");
    let out = "";
    for (let i = 0; i < count; i++) out = body + (out && transformed(out, step));
    return out;
  }
  throw new Error("not a drawing");
}

/** Picture of a drawing program, or null if it isn't one. */
export function drawing(program) {
  try {
    const node = element("div", "drawing");
    node.innerHTML = `<svg aria-hidden="true" viewBox="-5.6 -5.6 11.2 11.2">${shapes(parse(program))}</svg>`;
    return node;
  } catch {
    return null;
  }
}
