# estitch

Python bindings for [egg-stitch](https://github.com/mlb2251/egg-stitch), which
learns reusable abstractions from a corpus of programs, modulo rewrite rules.

The algorithm is described in
[E-Stitch: Top-Down Library Learning with E-Graphs](https://kavigupta.org/resources/2026-12-04/camera-ready-2026-11-30-2142-full.pdf)
(Kavi Gupta, Maddy Bowers and Armando Solar-Lezama, POPL 2027).
An [artifact](https://doi.org/10.5281/zenodo.23253829) reproduces the paper's results.

```
pip install estitch
```

```python
import estitch

result = estitch.compress(
    ["(f (g a b) c)", "(f (g a d) c)", "(f (g a e) c)"],
    search="best-first",
    num_abstractions=1,
)
print(result["library"][0]["pattern"])
print(result["rewritten_programs"])
```

## Options

Rewrite rules are given one per string, as `rules=["add-comm: (+ ?a ?b) => (+ ?b ?a)"]`.
Every other keyword argument is an `egg-stitch` command-line flag, with
underscores in place of dashes.

## Result

`compress` returns a dict. The main entries are:

| Key | Value |
|---|---|
| `library` | The abstractions found, in order; each may use the earlier ones. Empty if none were found. |
| `rewritten_programs` | The programs rewritten to call the abstractions, in input order. |
| `original_programs` | The programs as passed in. |
| `initial_cost` | Cost of the programs before applying rewrite rules. |
| `cost_after_rewrites` | Cost after applying rewrite rules, before any abstraction. |
| `final_cost` | Cost of the rewritten programs plus the abstraction bodies. `None` if no abstraction was found. |
| `compression_ratio` | `cost_after_rewrites / final_cost`, or `None`. |
| `cost_at_end_of_each_iter` | The value of `final_cost` after each abstraction, or `None`. |
| `elapsed_secs` | Total run time. |

Each entry of `library` is a dict including:

| Key | Value |
|---|---|
| `pattern` | The name and body, as `"fn_0: <body>"`, with arguments written `?#0`, `?#1`, ... |
| `lambda` | The body as a closed lambda term; applying it to a call's arguments recovers the original term. |
| `arity` | The number of arguments. |
| `pattern_size` | The cost of the body. |
| `usage_matches` | The number of places in the programs that it matches. |

Invalid programs, rules or options raise `ValueError`.
