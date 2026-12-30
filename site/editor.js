import { closeBrackets, closeBracketsKeymap } from "@codemirror/autocomplete";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { bracketMatching, indentService } from "@codemirror/language";
import { EditorState, RangeSet, StateField, Transaction } from "@codemirror/state";
import { Decoration, EditorView, GutterMarker, gutter, keymap } from "@codemirror/view";

import { indentation, programRanges, unmatchedParens } from "./syntax.js";

/** Keeps the document decorated with the spans that `highlight` gives for its text. */
function highlighter(highlight) {
  const decorate = (doc) => {
    const text = doc.toString();
    const unmatched = unmatchedParens(text).map((at) => ({ from: at, to: at + 1, className: "unmatched" }));
    const marks = [...highlight(text), ...unmatched].map(({ from, to, className }) =>
      Decoration.mark({ class: className }).range(from, to),
    );
    return Decoration.set(marks, true);
  };
  return StateField.define({
    create: (state) => decorate(state.doc),
    update: (marks, transaction) => (transaction.docChanged ? decorate(transaction.newDoc) : marks),
    provide: (field) => EditorView.decorations.from(field),
  });
}

/** Marks a line of a program in the gutter; `label` is the number to show there. */
class ProgramMarker extends GutterMarker {
  constructor(label) {
    super();
    this.label = label;
    this.elementClass = label ? "program-start" : "program-rest";
  }
  eq(other) {
    return this.label === other.label;
  }
  toDOM() {
    return document.createTextNode(this.label);
  }
}

/** Numbers the programs in a gutter, with a box spanning each one's lines. */
function programNumbers() {
  const mark = (doc) => {
    const numbers = new Map();
    const rest = new Set();
    programRanges(doc.toString()).forEach(({ from, to }, i) => {
      const [first, last] = [doc.lineAt(from).number, doc.lineAt(to).number];
      numbers.set(first, [...(numbers.get(first) ?? []), i + 1]);
      for (let line = first + 1; line <= last; line++) rest.add(line);
    });
    const labels = new Map([...rest].map((line) => [line, ""]));
    for (const [line, on] of numbers) labels.set(line, on.length > 1 ? `${on[0]}–${on.at(-1)}` : `${on[0]}`);
    return RangeSet.of(
      [...labels].map(([line, label]) => new ProgramMarker(label).range(doc.line(line).from)),
      true,
    );
  };
  const field = StateField.define({
    create: (state) => mark(state.doc),
    update: (markers, transaction) => (transaction.docChanged ? mark(transaction.newDoc) : markers),
  });
  return [field, gutter({ class: "program-numbers", markers: (view) => view.state.field(field) })];
}

/** Creates an s-expression editor. `onEdit` is called when the user changes the text. */
export function createEditor(parent, { label, highlight, numbered, onEdit }) {
  const extensions = [
    history(),
    closeBrackets(),
    bracketMatching({ brackets: "()" }),
    indentService.of((context, at) => indentation(context.state.sliceDoc(0, at))),
    keymap.of([...closeBracketsKeymap, ...defaultKeymap, ...historyKeymap]),
    highlighter(highlight),
    numbered ? programNumbers() : [],
    EditorView.lineWrapping,
    EditorView.contentAttributes.of({ "aria-label": label }),
    EditorView.updateListener.of((update) => {
      if (update.transactions.some((t) => t.docChanged && t.annotation(Transaction.userEvent))) onEdit();
    }),
  ];
  const view = new EditorView({ parent, extensions });
  return {
    get value() {
      return view.state.doc.toString();
    },
    set value(text) {
      // A fresh state, so that undo can't bring back the text being replaced.
      view.setState(EditorState.create({ doc: text, extensions }));
    },
  };
}
