

> **Note:** The experiment runner (`expts/`, `run.py`) and visualization tools (`viz/`) were vibe-coded and have not been carefully reviewed. Use at your own risk.

# Paper

The algorithm is described in
[E-Stitch: Top-Down Library Learning with E-Graphs](https://kavigupta.org/resources/2026-12-04/camera-ready-2026-11-30-2142-full.pdf)
(Kavi Gupta, Maddy Bowers and Armando Solar-Lezama, POPL 2027).
An [artifact](https://doi.org/10.5281/zenodo.23253829) reproduces the paper's results.

```bibtex
@article{gupta2027estitch,
  author  = {Gupta, Kavi and Bowers, Maddy and Solar-Lezama, Armando},
  title   = {{E-Stitch}: Top-Down Library Learning with {E-Graphs}},
  journal = {Proc. ACM Program. Lang.},
  volume  = {11},
  number  = {POPL},
  articleno = {54},
  numpages = {47},
  year    = {2027},
  month   = jan,
  doi     = {10.1145/3871756}
}
```

# Python package

The search can be called from Python as `estitch`; see [python/README.md](python/README.md).
To install it from a checkout, with a Rust toolchain available:
```
pip install ./python
```

# Key commands

Install the Python dependencies for the experiment/plotting scripts with:
```
pip install -r requirements.txt
```

Launch results visualization server (if not already running) with:
```
make server
```

View experiments at [http://localhost:8066/viz/](http://localhost:8066/viz/).
