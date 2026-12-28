# estitch

Python bindings for [egg-stitch](https://github.com/mlb2251/egg-stitch), which
learns reusable abstractions from a corpus of programs, modulo rewrite rules.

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

Rewrite rules are given one per string, as `rules=["add-comm: (+ ?a ?b) => (+ ?b ?a)"]`.
Every other keyword argument is an `egg-stitch` command-line flag, with
underscores in place of dashes.
