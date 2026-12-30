import { closeBrackets, closeBracketsKeymap } from "@codemirror/autocomplete";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { bracketMatching, indentService } from "@codemirror/language";
import { EditorState, StateField, Transaction } from "@codemirror/state";
import { Decoration, EditorView, keymap } from "@codemirror/view";

import { indentation, unmatchedParens } from "./syntax.js";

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

/** Creates an s-expression editor. `onEdit` is called when the user changes the text. */
export function createEditor(parent, { label, highlight, onEdit }) {
  const extensions = [
    history(),
    closeBrackets(),
    bracketMatching({ brackets: "()" }),
    indentService.of((context, at) => indentation(context.state.sliceDoc(0, at))),
    keymap.of([...closeBracketsKeymap, ...defaultKeymap, ...historyKeymap]),
    highlighter(highlight),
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
