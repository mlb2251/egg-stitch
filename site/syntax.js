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

/** Splits text into its top-level terms, each on one line. */
export function splitPrograms(text) {
  const [stray] = unmatchedParens(text);
  if (stray !== undefined) {
    const line = text.slice(0, stray).split("\n").length;
    throw new Error(`Unmatched "${text[stray]}" on line ${line} of the programs.`);
  }
  const programs = [];
  let depth = 0;
  let start = 0;
  for (const { 0: token, index } of text.matchAll(TOKENS)) {
    if (depth === 0 && token !== ")") start = index;
    if (token === "(") depth++;
    if (token === ")") depth--;
    if (depth === 0) programs.push(text.slice(start, index + token.length).replace(/\s+/g, " "));
  }
  return programs;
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
