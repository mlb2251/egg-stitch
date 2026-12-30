import { createEditor } from "./editor.js";
import { copyInstances, definition, graphOf, moleculeSvg, readMolecule, shortTerm } from "./molecules.js";
import { format, parse, programRanges, programSpans, ruleSpans, splitPrograms } from "./syntax.js";
import { drawingSvg, element, termNode } from "./terms.js";

const $ = (id) => document.getElementById(id);

const EDITS_KEY = "estitch-demo";
const EXAMPLE_KEY = "estitch-demo-example";
// About what fits in the programs box without wrapping.
const INPUT_WIDTH = 40;
const MAX_PICTURES = 24;
// An abstraction as the search prints it.
const PATTERN = /^(\S+): (.*)$/s;

const programs = createEditor($("programs"), { label: "Programs", highlight: programSpans, numbered: true, onEdit: editPrograms });
const rules = createEditor($("rules"), { label: "Rewrite rules", highlight: ruleSpans, onEdit: save });

let worker = null;
let running = false;
let example = null;

/** Discards the worker, and with it any search in progress. */
function stop() {
  worker?.terminate();
  worker = null;
  setRunning(false);
}

/** Updates the controls for whether a search is in progress. */
function setRunning(on) {
  running = on;
  $("run").hidden = on;
  $("stop").hidden = !on;
  $("results").classList.toggle("stale", on);
}

/** Shows a message in place of the results. */
function showMessage(text, isError) {
  $("results").replaceChildren(element("p", isError ? "message error" : "message", text));
}

/** Runs the search on the current inputs, replacing any search in progress. */
function run() {
  if (running) stop();
  let corpus;
  try {
    corpus = splitPrograms(programs.value);
  } catch (error) {
    return showMessage(error.message, true);
  }
  if (corpus.length === 0) return showMessage("Enter at least one program.", true);
  const options = {
    search: "best-first",
    rules: $("use-rules").checked ? rules.value.split("\n") : [],
    num_abstractions: $("count").value,
  };
  worker ??= new Worker("worker.js", { type: "module" });
  worker.onmessage = ({ data }) => {
    setRunning(false);
    if (data.crashed) stop();
    if (data.error) showMessage(data.crashed ? `The search crashed: ${data.error}` : data.error, true);
    else showResult(data.result);
  };
  worker.onerror = () => {
    stop();
    showMessage("The search could not be loaded.", true);
  };
  setRunning(true);
  worker.postMessage({ programs: corpus, options });
}

/** How many columns of code fit across the results. */
function resultColumns() {
  const probe = element("code", "", "0".repeat(100));
  const listing = element("pre", "", probe);
  $("results").replaceChildren(listing);
  const { paddingLeft, paddingRight } = getComputedStyle(listing);
  const space = listing.clientWidth - parseFloat(paddingLeft) - parseFloat(paddingRight);
  return Math.floor((space * 100) / probe.getBoundingClientRect().width);
}

/** A figure of a program, numbered as in the programs box. */
function picture(svg, i) {
  const figure = element("figure", "", element("figcaption", "number", String(i + 1)));
  figure.insertAdjacentHTML("beforeend", svg);
  return figure;
}

/**
 * Draws the programs in the box. Given a molecule result, colours the atoms
 * that each call in it stands for.
 */
function drawPrograms(molecules) {
  const draw = {
    drawings: drawingSvg,
    molecules: (term, i) => {
      const graph = graphOf(readMolecule(term, () => 0), new Map(), false);
      if (molecules) copyInstances(graphOf(molecules.programs[i], molecules.library, true), graph);
      return moleculeSvg(graph);
    },
  }[example.pictures];
  const figures = [];
  const ranges = draw ? programRanges(programs.value).slice(0, MAX_PICTURES) : [];
  ranges.forEach(({ from, to }, i) => {
    try {
      const svg = draw(parse(programs.value.slice(from, to)), i);
      if (svg) figures.push(picture(svg, i));
    } catch {
      // Not everything that can be typed can be drawn.
    }
  });
  $("pictures").replaceChildren(...figures);
}

/** Reads a result as molecules, or gives null if it isn't made of them. */
function readMolecules(result) {
  try {
    const library = new Map(
      result.library.map(({ pattern }) => {
        const [, name, body] = pattern.match(PATTERN);
        return [name, readMolecule(parse(body), () => 0)];
      }),
    );
    let calls = 0;
    const read = result.rewritten_programs.map((program) => readMolecule(parse(program), () => calls++));
    return { library, programs: read };
  } catch {
    return null;
  }
}

/** A row of the results: a number, optionally a picture, and code. */
function row(i, svg, code) {
  const node = element("div", "program", element("span", "number", String(i + 1)));
  if (svg) node.insertAdjacentHTML("beforeend", `<div class="picture">${svg}</div>`);
  node.append(element("code", "", code));
  return node;
}

/** Shows what a search learned. */
function showResult(result) {
  if (result.library.length === 0) return showMessage("No abstraction makes these programs smaller.", false);
  const width = resultColumns() - 5;
  const molecules = example.pictures === "molecules" ? readMolecules(result) : null;
  drawPrograms(molecules);
  const learned = result.library.map(({ pattern, arity }) => {
    const [, name, body] = pattern.match(PATTERN);
    if (!molecules) {
      return element("div", "definition", element("code", "", element("span", "fn", name), " = ", termNode(parse(body), width, name.length + 3)));
    }
    const text = definition(name, arity);
    const node = element("div", "definition", element("code", "", text, termNode(shortTerm(molecules.library.get(name)), width, text.length)));
    node.insertAdjacentHTML("beforeend", moleculeSvg(graphOf(molecules.library.get(name), molecules.library, false)) ?? "");
    return node;
  });
  const rewritten = result.rewritten_programs.map((program, i) => {
    if (!molecules) return row(i, null, termNode(parse(program), width));
    const molecule = molecules.programs[i];
    const svg = i < MAX_PICTURES ? moleculeSvg(graphOf(molecule, molecules.library, false)) : null;
    return row(i, svg, termNode(shortTerm(molecule), svg ? Math.min(width, 36) : width));
  });
  const { initial_cost: before, final_cost: after } = result;
  $("results").replaceChildren(
    element("h3", "", "Learned"),
    element("div", "listing", ...learned),
    element("h3", "", "Rewritten programs"),
    element("div", "listing", ...rewritten),
    element("p", "cost", `Size ${before} → `, element("strong", "", String(after)), ` (${(before / after).toFixed(2)}×)`),
  );
}

/** The inputs an example starts with. */
const originalInputs = ({ programs, rules }) => ({
  programs: programs.map((program) => format(program, INPUT_WIDTH)).join("\n"),
  rules: rules.join("\n"),
  useRules: true,
  count: "1",
});

/** Reads a stored value, or null if there is none. */
function load(key) {
  try {
    return JSON.parse(localStorage.getItem(key));
  } catch {
    return null;
  }
}

/** Stores a value across visits, where the browser allows it. */
function store(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage is full or disabled; the page still works until it closes.
  }
}

/** Edited inputs by example name. */
const edits = load(EDITS_KEY) ?? {};

/** Remembers the current inputs under the chosen example. */
function save() {
  const inputs = {
    programs: programs.value,
    rules: rules.value,
    useRules: $("use-rules").checked,
    count: $("count").value,
  };
  const original = originalInputs(example);
  if (Object.keys(original).every((key) => inputs[key] === original[key])) delete edits[example.name];
  else edits[example.name] = inputs;
  store(EDITS_KEY, edits);
  $("reset").disabled = !(example.name in edits);
}

/** Keeps up with an edit to the programs. */
function editPrograms() {
  save();
  drawPrograms(null);
}

/** Shows an example, with any edits made to it, and runs it. */
function choose(chosen) {
  example = chosen;
  store(EXAMPLE_KEY, chosen.name);
  const inputs = edits[chosen.name] ?? originalInputs(chosen);
  programs.value = inputs.programs;
  rules.value = inputs.rules;
  $("use-rules").checked = inputs.useRules;
  $("count").value = inputs.count;
  for (const button of $("examples").children) button.setAttribute("aria-pressed", button.textContent === chosen.name);
  $("reset").disabled = !(example.name in edits);
  drawPrograms(null);
  run();
}

$("demo-form").addEventListener("submit", (event) => {
  event.preventDefault();
  run();
});
$("stop").addEventListener("click", () => {
  stop();
  showMessage("Stopped.", false);
});
$("use-rules").addEventListener("change", () => {
  save();
  run();
});
$("count").addEventListener("input", save);
$("reset").addEventListener("click", () => {
  delete edits[example.name];
  choose(example);
  save();
});

const examples = await (await fetch("examples.json")).json();
for (const item of examples) {
  const button = element("button", "", item.name);
  button.type = "button";
  button.addEventListener("click", () => choose(item));
  $("examples").append(button);
}
const named = (wanted) => examples.find(({ name }) => name === wanted);
choose(named(load(EXAMPLE_KEY)) ?? named("Molecules"));
