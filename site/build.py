"""Builds the website into site/dist, running estitch to produce every example output."""

import html
import json
import re
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from string import Template

import estitch
from drawings import MOLECULES, drawing_svg, molecule_svg

SITE = Path(__file__).resolve().parent
DOMAINS = SITE.parent / "data" / "domains"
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


def parse(text):
    """Parses an s-expression into nested lists of strings."""
    stack = [[]]
    for token in re.findall(r"[()]|[^\s()]+", text):
        if token == "(":
            stack.append([])
        elif token == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(token)
    [[node]] = stack
    return node


def term_html(node):
    """Renders a term, colouring abstraction names and their arguments."""
    if isinstance(node, str):
        if node.startswith("fn_"):
            return f'<span class="fn">{node}</span>'
        if match := re.fullmatch(r"\?#(\d)", node):
            return f'<span class="var arg{match[1]}">{node}</span>'
        return html.escape(node)
    parts = [term_html(child) for child in node]
    if isinstance(node[0], str) and node[0].startswith("fn_"):
        parts[1:] = [f'<span class="arg{i}">{part}</span>' for i, part in enumerate(parts[1:])]
    return f"({' '.join(parts)})"


def rule_html(rule):
    """Renders a rewrite rule, keeping each variable on one line."""
    return re.sub(r"\?\w+", r'<span class="var">\g<0></span>', html.escape(rule))


def code_block(lines):
    """Renders already-escaped lines as a code listing."""
    return "<pre><code>" + "".join(f'<span class="line">{line}</span>\n' for line in lines) + "</code></pre>"


def compress(programs, rules):
    """Learns one abstraction."""
    result = estitch.compress(programs, search="best-first", rules=rules, num_abstractions=1)
    assert len(result["library"]) == 1, programs
    return result


def abstraction_html(result):
    """The learned abstraction as `fn_0 = body`."""
    name, body = result["library"][0]["pattern"].split(": ", 1)
    return code_block([f'<span class="fn">{name}</span> = {term_html(parse(body))}'])


def result_html(title, result):
    """One column of a with/without rules comparison."""
    before, after = result["initial_cost"], result["final_cost"]
    return f"""<div class="result">
<h4>{title}</h4>
{abstraction_html(result)}
{code_block(term_html(parse(p)) for p in result["rewritten_programs"])}
<p class="cost">Size {before} → <strong>{after}</strong> ({before / after:.2f}× smaller)</p>
</div>"""


def comparison_html(intro, programs, rules, shown_rules, pictures):
    """A corpus, its rules, and what is learned with and without them."""
    without, with_rules = compress(programs, []), compress(programs, rules)
    assert with_rules["final_cost"] < without["final_cost"], programs
    hidden = len(rules) - len(shown_rules)
    more = f'<p class="note">and {hidden} more rules of the same kinds</p>' if hidden else ""
    return f"""<p>{intro}</p>
{pictures}
<div class="columns">
<div><h4>Programs</h4>{code_block(term_html(parse(p)) for p in programs)}</div>
<div><h4>Rewrite rules</h4>{code_block(map(rule_html, shown_rules))}{more}</div>
</div>
<div class="columns">
{result_html("Learned without the rules", without)}
{result_html("Learned with the rules", with_rules)}
</div>"""


def tabs_html(group, panels):
    """Tabbed panels, given as (title, body) pairs; all are visible if scripts are off."""
    buttons, bodies = [], []
    for i, (title, body) in enumerate(panels):
        key = f"{group}-{i}"
        buttons.append(f'<button role="tab" id="{key}-tab" aria-controls="{key}">{title}</button>')
        bodies.append(f'<section role="tabpanel" id="{key}" aria-labelledby="{key}-tab">{body}</section>')
    return f'<div class="tabs"><div role="tablist">{"".join(buttons)}</div>{"".join(bodies)}</div>'


def quickstart_html():
    """The quickstart script and its real output."""
    script = SITE / "quickstart.py"
    output = subprocess.run([sys.executable, script], check=True, capture_output=True, text=True).stdout
    return tabs_html("quickstart", [
        ("Python", code_block(map(html.escape, script.read_text().splitlines()))),
        ("Output", code_block(map(html.escape, output.splitlines()))),
    ])


def drawings_html():
    """The nuts-and-bolts example, with a picture of each program."""
    corpus = sorted(set(read_programs("cogsci/nuts-bolts.json")), key=lambda p: (len(p), p))
    programs = [p for p in corpus if "tan" in p][:6]
    result = compress(programs, [])
    cards = "".join(
        f"<figure>{drawing_svg(parse(before), 'nut')}<figcaption><code>{term_html(parse(after))}</code></figcaption></figure>"
        for before, after in zip(programs, result["rewritten_programs"])
    )
    return f"""<h4>One of the six programs</h4>
{code_block([term_html(parse(programs[0]))])}
<h4>The abstraction learned from all six</h4>
{abstraction_html(result)}
<h4>All six, rewritten to use it</h4>
<div class="gallery">{cards}</div>
<p class="cost">Size {result["initial_cost"]} → <strong>{result["final_cost"]}</strong>, counting the abstraction itself</p>"""


def rules_html():
    """The examples where rewrite rules change what is learned."""
    arithmetic = read_rules("examples-paper/rules.rewrites")
    conditional = read_rules("conditional/if_branch.rewrites")
    molecule = read_rules("molecules/molecules.rewrites")
    shown = [r for r in molecule if r.split(":")[0] in ("reroot_s_1_3", "reroot_d_1_3", "comm_m2", "rot_m3")]
    pictures = "".join(
        f"<figure>{molecule_svg(name)}<figcaption>{name}</figcaption></figure>" for name in MOLECULES
    )
    return tabs_html("rules", [
        ("Arithmetic", comparison_html(
            "The first two programs add a negated term to a square. The third adds them in the other order, and the "
            "fourth is only a square, which is the same as adding a negated zero.",
            read_programs("examples-paper/corpus_b.json"), arithmetic, arithmetic, "",
        )),
        ("Molecules", comparison_html(
            "A molecule can be written as a tree starting from any atom, so a shared group rarely looks the same twice. "
            "Here the rules let a tree be re-rooted and its branches reordered. estitch then finds the highlighted group "
            "in all six places.",
            MOLECULE_PROGRAMS, molecule, shown, f'<div class="gallery molecules">{pictures}</div>',
        )),
        ("Conditionals", comparison_html(
            "Two of the programs choose between branches and six have the choice already made. The rules say how "
            "<code>if</code> evaluates. Read in reverse, they let all eight be written as one function of a condition.",
            read_programs("conditional/if_branch_unify.json"), conditional, conditional, "",
        )),
    ])


def main():
    """Writes the site to DIST."""
    page = Template((SITE / "index.html").read_text()).substitute(
        version=version("estitch"),
        quickstart=quickstart_html(),
        drawings=drawings_html(),
        rules=rules_html(),
    )
    DIST.mkdir(exist_ok=True)
    (DIST / "index.html").write_text(page)
    for name in ("style.css", "tabs.js"):
        shutil.copy(SITE / name, DIST / name)
    print(f"wrote {DIST / 'index.html'}")


if __name__ == "__main__":
    main()
