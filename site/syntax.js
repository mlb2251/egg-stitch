const TOKENS = /[()]|[^\s()]+/g;

/** Pairs up parentheses, giving the offsets of those without a partner. */
export function unmatchedParens(text) {
  const [open, unmatched] = [[], []];
  for (const { 0: paren, index } of text.matchAll(/[()]/g)) {
    if (paren === "(") open.push(index);
    else if (open.length > 0) open.pop();
    else unmatched.push(index);
  }
  return [...open, ...unmatched].sort((a, b) => a - b);
}

/** The range of each top-level term. An unclosed one runs to the end of the text. */
export function programRanges(text) {
  const ranges = [];
  let depth = 0;
  for (const { 0: token, index } of text.matchAll(TOKENS)) {
    if (depth === 0) ranges.push({ from: index });
    if (token === "(") depth++;
    else if (token === ")") depth = Math.max(0, depth - 1);
    ranges.at(-1).to = index + token.length;
  }
  return ranges;
}

/** Splits text into its top-level terms, each on one line. */
export function splitPrograms(text) {
  const [stray] = unmatchedParens(text);
  if (stray !== undefined) {
    const line = text.slice(0, stray).split("\n").length;
    throw new Error(`Unmatched "${text[stray]}" on line ${line} of the programs.`);
  }
  return programRanges(text).map(({ from, to }) => text.slice(from, to).replace(/\s+/g, " "));
}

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

const flatLength = (node) =>
  !Array.isArray(node) ? String(node).length : 1 + node.length + node.reduce((sum, child) => sum + flatLength(child), 0);

/**
 * Lays out a parsed term within `width` columns: on one line if it fits, and
 * otherwise with each child from the first nested one on its own line. Calls
 * `render(node, parts)`, where `parts` alternates rendered children and the
 * whitespace between them, or is null for a leaf.
 */
export function layout(node, width, render, column = 0, closing = 0) {
  if (!Array.isArray(node)) return render(node, null);
  const fits = column + flatLength(node) + closing <= width;
  const nested = node.findIndex(Array.isArray);
  const parts = [];
  node.forEach((child, i) => {
    const breaks = !fits && nested >= 0 && i >= Math.max(nested, 1);
    if (i > 0) parts.push(breaks ? `\n${" ".repeat(column + 2)}` : " ");
    const childClosing = i === node.length - 1 ? closing + 1 : 0;
    parts.push(layout(child, fits ? Infinity : width, render, column + (breaks ? 2 : 1), childClosing));
  });
  return render(node, parts);
}

/** Formats a program to fit within `width` columns where possible. */
export function format(program, width) {
  return layout(parse(program), width, (node, parts) => (parts ? `(${parts.join("")})` : node));
}

/** Highlighting for programs: the operator of each application. */
export function programSpans(text) {
  return [...text.matchAll(/(?<=\()[^\s()]+/g)].map(({ 0: token, index }) => ({
    from: index,
    to: index + token.length,
    className: "operator",
  }));
}

/** Highlighting for rules. Each rule's variables are coloured in order of appearance. */
export function ruleSpans(text) {
  const spans = [];
  let lineStart = 0;
  for (const line of text.split("\n")) {
    const add = (from, length, className) => {
      if (length > 0) spans.push({ from: lineStart + from, to: lineStart + from + length, className });
    };
    const comment = line.indexOf("//");
    const rule = comment < 0 ? line : line.slice(0, comment);
    const colon = rule.indexOf(":");
    add(0, colon + 1, "rule-name");
    const variables = [];
    for (const { 0: token, index } of rule.slice(colon + 1).matchAll(TOKENS)) {
      const at = colon + 1 + index;
      if (token === "=>" || token === "<=>") add(at, token.length, "arrow");
      else if (/^!/.test(token)) add(at, token.length, "arrow");
      else if (/^\?./.test(token)) {
        if (!variables.includes(token)) variables.push(token);
        add(at, token.length, `arg${variables.indexOf(token) % 4}`);
      }
    }
    if (comment >= 0) add(comment, line.length - comment, "comment");
    lineStart += line.length + 1;
  }
  return spans;
}

/** Column at which to indent a new line at the end of `text`. */
export function indentation(text) {
  const open = [];
  for (const { 0: paren, index } of text.matchAll(/[()]/g)) {
    if (paren === "(") open.push(index);
    else open.pop();
  }
  if (open.length === 0) return 0;
  return open.at(-1) - (text.lastIndexOf("\n", open.at(-1)) + 1) + 2;
}
