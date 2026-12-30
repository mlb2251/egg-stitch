import { drawing, element, parse, termNode } from "./terms.js";

const $ = (id) => document.getElementById(id);
const lines = (box) => box.value.split("\n").map((line) => line.trim()).filter(Boolean);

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
  const programs = lines($("programs"));
  if (programs.length === 0) return showMessage("Enter at least one program.", true);
  const options = {
    search: "best-first",
    rules: $("use-rules").checked ? lines($("rules")) : [],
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
  worker.postMessage({ programs, options });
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

/** Fills in an example and runs it. */
function choose(chosen, button) {
  example = chosen;
  $("programs").value = chosen.programs.join("\n");
  $("rules").value = chosen.rules.join("\n");
  $("use-rules").checked = true;
  $("count").value = 1;
  $("picture").innerHTML = chosen.picture ?? "";
  for (const other of $("examples").children) other.setAttribute("aria-pressed", other === button);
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
$("use-rules").addEventListener("change", run);
$("programs").addEventListener("input", () => {
  // The molecule pictures only describe the example as given.
  $("picture").replaceChildren();
  for (const button of $("examples").children) button.setAttribute("aria-pressed", false);
});

const examples = await (await fetch("examples.json")).json();
const buttons = examples.map((item) => {
  const button = element("button", "", item.name);
  button.type = "button";
  button.addEventListener("click", () => choose(item, button));
  return button;
});
$("examples").append(...buttons);
choose(examples[0], buttons[0]);
