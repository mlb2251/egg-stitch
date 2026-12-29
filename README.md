

> **Note:** The experiment runner (`expts/`, `run.py`) and visualization tools (`viz/`) were vibe-coded and have not been carefully reviewed. Use at your own risk.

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
