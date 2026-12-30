"""Assembles the website in site/dist. Needs `make wasm` and `npm ci` to have been run."""

import html
import json
import re
import shutil
import subprocess
from pathlib import Path
from string import Template

from molecules import MOLECULES, molecule_svg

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
    """The demo's examples. `drawn` marks programs that drawing.js can draw."""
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
            "picture": "".join(
                f"<figure>{molecule_svg(name)}<figcaption>{name}</figcaption></figure>" for name in MOLECULES
            ),
        },
        {
            "name": "Conditionals",
            "programs": read_programs("conditional/if_branch_unify.json"),
            "rules": read_rules("conditional/if_branch.rewrites"),
        },
        {"name": "Drawings", "programs": [p for p in nuts if "tan" in p][:6], "rules": [], "drawn": True},
    ]


def main():
    """Writes the site to DIST."""
    pkg = ROOT / "wasm" / "pkg"
    if not pkg.exists():
        raise SystemExit("wasm/pkg is missing: run `make wasm` first")
    (DIST / "pkg").mkdir(parents=True, exist_ok=True)
    page = Template((SITE / "index.html").read_text())
    quickstart = html.escape((SITE / "quickstart.py").read_text().strip())
    (DIST / "index.html").write_text(page.substitute(quickstart=quickstart))
    (DIST / "examples.json").write_text(json.dumps(examples()))
    for path in [SITE / name for name in ("style.css", "demo.js", "syntax.js", "terms.js", "worker.js")] + [ROOT / "wasm" / "estitch.js"]:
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
