import { createEditor } from "./editor.js";
import { programSpans, ruleSpans, splitPrograms } from "./syntax.js";
import { drawing, element, parse, termNode } from "./terms.js";

const $ = (id) => document.getElementById(id);

const STORAGE_KEY = "estitch-demo";

const programs = createEditor($("programs"), { label: "Programs", highlight: programSpans, onEdit: save });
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

/** One line of a code listing. */
const codeLine = (...children) => element("span", "line", ...children);

/** Shows what a search learned. */
function showResult(result) {
  if (result.library.length === 0) return showMessage("No abstraction makes these programs smaller.", false);
  const library = result.library.map(({ pattern }) => {
    const [, name, body] = pattern.match(/^(\S+): (.*)$/s);
    return codeLine(element("span", "fn", name), " = ", termNode(parse(body)));
  });
  const rewritten = result.rewritten_programs.map((program, i) => {
    const line = codeLine(termNode(parse(program)));
    const picture = example?.drawn && drawing(result.original_programs[i]);
    return picture ? element("figure", "", picture, element("figcaption", "", element("code", "", line))) : line;
  });
  const { initial_cost: before, final_cost: after } = result;
  const drawn = rewritten.some((node) => node.tagName === "FIGURE");
  $("results").replaceChildren(
    element("h3", "", "Learned"),
    element("pre", "", element("code", "", ...library)),
    element("h3", "", "Rewritten programs"),
    drawn ? element("div", "gallery", ...rewritten) : element("pre", "", element("code", "", ...rewritten)),
    element("p", "cost", `Size ${before} → `, element("strong", "", String(after)), ` (${(before / after).toFixed(2)}×)`),
  );
}

/** The inputs an example starts with. */
const originalInputs = ({ programs, rules }) => ({
  programs: programs.join("\n"),
  rules: rules.join("\n"),
  useRules: true,
  count: "1",
});

/** Edited inputs by example name, kept across visits where the browser allows it. */
const edits = (() => {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) ?? {};
  } catch {
    return {};
  }
})();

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
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(edits));
  } catch {
    // Storage is full or disabled; the edits still last until the page closes.
  }
  showEdited();
}

/** Updates what depends on whether the chosen example has been edited. */
function showEdited() {
  $("reset").disabled = !(example.name in edits);
  // The molecule pictures only describe the original programs.
  $("picture").hidden = !example.picture || programs.value !== originalInputs(example).programs;
}

/** Shows an example, with any edits made to it, and runs it. */
function choose(chosen) {
  example = chosen;
  const inputs = edits[chosen.name] ?? originalInputs(chosen);
  programs.value = inputs.programs;
  rules.value = inputs.rules;
  $("use-rules").checked = inputs.useRules;
  $("count").value = inputs.count;
  $("picture").innerHTML = chosen.picture ?? "";
  for (const button of $("examples").children) button.setAttribute("aria-pressed", button.textContent === chosen.name);
  showEdited();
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
choose(examples[0]);
