"""Assembles the website in site/dist. Needs `make wasm` and `npm ci` to have been run."""

import html
import io
import json
import keyword
import re
import shutil
import subprocess
import tokenize
from pathlib import Path
from string import Template

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
DOMAINS = ROOT / "data" / "domains"
DIST = SITE / "dist"

ACID = "(s4 C (s1 H) (s1 H) (s3 C (d1 O) (s2 O (s1 H))))"
MOLECULE_PROGRAMS = [
    "(m1 O (d3 C (s4 C (s1 Cl) (s1 H) (s1 H)) (s2 O (s1 H))))",
    f"(m1 H (s3 N (s3 C (s4 C (s3 N {ACID} {ACID}) (s1 H) (s1 H)) (d1 O)) (s1 H)))",
    f"(m1 H (s3 N (s3 C (s4 C (s3 N (s1 H) (s1 H)) (s1 H) (s1 H)) (d1 O)) {ACID}))",
]


def read_programs(path):
    """Reads a corpus from data/domains."""
    return json.loads((DOMAINS / path).read_text())


def read_rules(path):
    """Reads a rules file from data/domains, dropping comments."""
    lines = (line.strip() for line in (DOMAINS / path).read_text().splitlines())
    return [re.sub(r"\s+", " ", line) for line in lines if line and not line.startswith("//")]


def examples():
    """The demo's examples. `pictures` says how to draw the programs, if they can be."""
    nuts = sorted(set(read_programs("cogsci/nuts-bolts.json")), key=lambda p: (len(p), p))
    return [
        {
            "name": "Arithmetic",
            "programs": read_programs("examples-paper/corpus_b.json"),
            "rules": read_rules("examples-paper/rules.rewrites"),
        },
        {
            "name": "Molecules",
            "programs": MOLECULE_PROGRAMS,
            "rules": read_rules("molecules/molecules.rewrites"),
            "pictures": "molecules",
        },
        {
            "name": "Conditionals",
            "programs": read_programs("conditional/if_branch_unify.json"),
            "rules": read_rules("conditional/if_branch.rewrites"),
        },
        {"name": "Drawings", "programs": [p for p in nuts if "tan" in p][:6], "rules": [], "pictures": "drawings"},
    ]


def highlight_python(source):
    """HTML for Python source, with its keywords, strings, numbers and calls marked."""
    starts = [0]
    for line in source.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    parts, at = [], 0
    for token, following in zip(tokens, tokens[1:]):
        if token.type == tokenize.NAME and keyword.iskeyword(token.string):
            kind = "py-keyword"
        elif token.type == tokenize.NAME and following.string == "(":
            kind = "py-call"
        else:
            kind = {tokenize.STRING: "py-string", tokenize.NUMBER: "py-number"}.get(token.type)
        if kind:
            start = starts[token.start[0] - 1] + token.start[1]
            end = starts[token.end[0] - 1] + token.end[1]
            parts += [html.escape(source[at:start]), f'<span class="{kind}">{html.escape(source[start:end])}</span>']
            at = end
    return "".join(parts) + html.escape(source[at:])


def main():
    """Writes the site to DIST."""
    pkg = ROOT / "wasm" / "pkg"
    if not pkg.exists():
        raise SystemExit("wasm/pkg is missing: run `make wasm` first")
    (DIST / "pkg").mkdir(parents=True, exist_ok=True)
    page = Template((SITE / "index.html").read_text())
    quickstart = highlight_python((SITE / "quickstart.py").read_text().strip())
    (DIST / "index.html").write_text(page.substitute(quickstart=quickstart))
    (DIST / "examples.json").write_text(json.dumps(examples()))
    for path in [SITE / name for name in ("style.css", "preview.png", "demo.js", "molecules.js", "syntax.js", "terms.js", "worker.js")] + [ROOT / "wasm" / "estitch.js"]:
        shutil.copy(path, DIST)
    for name in ("estitch_wasm.js", "estitch_wasm_bg.wasm"):
        shutil.copy(pkg / name, DIST / "pkg")
    shutil.copytree(SITE / "fonts", DIST / "fonts", dirs_exist_ok=True)
    licenses = sorted(p for p in (SITE / "node_modules").glob("**/LICENSE*") if "esbuild" not in str(p))
    (DIST / "editor-licenses.txt").write_text("\n".join(f"{p.parent.relative_to(SITE / 'node_modules')}\n\n{p.read_text()}" for p in licenses))
    subprocess.run(["npm", "run", "--silent", "bundle"], cwd=SITE, check=True)
    print(f"wrote {DIST}")


if __name__ == "__main__":
    main()
