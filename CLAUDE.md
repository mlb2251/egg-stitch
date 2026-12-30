# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

`egg-stitch` is a Rust project that uses the [egg](https://github.com/egraphs-good/egg) library for e-graph based program synthesis. It implements pattern matching and search state management over e-graphs.

The project uses a **patched version of egg** from a fork. Depending on which line of Cargo.toml is uncommented, it will either be from a fork on github or it'll be a local clone located at `../egg`

## Understanding egg

See the tutorials in `../egg/src/tutorials/`


## Style

- Add docstrings to all functions you write
- Keep your code concise. Whenever you finish a request go back and think about whether you could have done it simpler and more concise.


### Code Quality
```bash
# Check code for errors without building
cargo check

# Format code
cargo fmt

# Lint with clippy
cargo clippy
```

### WASM bindings
`wasm/` is a workspace member that runs the search in the browser.
`wasm/estitch.js` wraps the generated module (`wasm/pkg/`) with the same
`compress` interface as the Python package. Building needs `wasm-pack` and the
`wasm32-unknown-unknown` target:
```bash
make wasm   # builds wasm/pkg/ and runs wasm/tests/
```
Use `web_time` rather than `std::time` for clocks: `std`'s panic in the browser.

### Python package
`python/` is a workspace member that builds the `estitch` Python package with
maturin (`pip install ./python`). Its keyword arguments are passed through as
CLI flags, so new `Args` fields need no changes there. Test with
`pytest python/tests`.

To release to PyPI, bump `version` in `python/Cargo.toml` and `Cargo.lock`, merge,
then push a matching `estitch-vX.Y.Z` tag (`.github/workflows/release.yml`).

### Website
`site/build.py` assembles the website in `site/dist/`. Its demo runs `wasm/` in a
worker (`site/worker.js`), on examples taken from `data/domains/`. Its text boxes are CodeMirror (`site/editor.js`),
with the highlighting in `site/syntax.js`:
```bash
make wasm            # once, and after changing the search
npm ci --prefix site # once
make site            # builds, then serves http://localhost:8067
node --test site/tests/*.test.js
```

It is served at https://kavigupta.org/estitch/, from the `estitch/` folder of
`kavigupta/kavigupta.github.com`. Nothing deploys it automatically. To publish what is on
`main`, copy the built files into a clone of that repository and run its publish script:
```bash
git switch main && git pull origin main
# the WebAssembly that CI built for main, in place of `make wasm`
rm -rf wasm/pkg site/dist
gh run download "$(gh run list -w ci.yml -b main -s success -L 1 --json databaseId -q '.[0].databaseId')" -n wasm-pkg -D wasm/pkg
npm ci --prefix site && python3 site/build.py
rsync -a --delete site/dist/ ~/kavigupta.github.com/estitch/
cd ~/kavigupta.github.com
git status           # the publish script commits and pushes everything here
_scripts/publishblog commit "update estitch"
```
Don't push to that repository any other way: the script leaves an unpushed commit on the
clone's `master`, and pushes from elsewhere make its next push fail.

## Testing

### Snapshot (bless/check) suite

The main end-to-end suite is **data-driven**: every bless/check case lives as a
`[[case]]` in `tests/snapshots.toml` (its header documents the fields), and
`tests/snapshots.rs` turns each into one libtest-mimic trial — there is no
handwritten Rust test per fixture. The shared run/strip/bless-or-check machinery
is in `tests/common/mod.rs`. Each case owns one fixture under
`data/expected_outputs/`; a `coverage` trial enforces that the manifest and the
fixture tree correspond exactly (an orphan fixture or a case with no fixture
fails).

```bash
# check all snapshots (or a subset by trial-name substring)
cargo test --release --test snapshots
cargo test --release --test snapshots -- cogsci
# re-bless after a legitimate behavior change
BLESS=1 cargo test --release --test snapshots
```

To add a snapshot: append a `[[case]]` and run `BLESS=1`. Recipes are keyed by
`kind` (stitch / cogsci / dreamcoder / epfl) in `tests/common/mod.rs`.

- `tests/snapshot_asserts.rs` — feature-invariant assertions that ride on top of
  the snapshots (e.g. "a metavar is reused 3×", the EPFL `.aig` corpus
  regenerates). They reuse the shared runner; they do not own fixtures.
- `scripts/check_all_outputs.py` reads the **same** `tests/snapshots.toml` for
  each fixture's equivalence-oracle spec (the `oracle` field: `beta` / `beta-flat`
  / `circuit` / `{rules=…}` / `{skip=…}`) — no hand-maintained path lists.
- `--language typescript` selects the `TypeScript` family: flat n-ary nodes
  over `TsDisc<O>` (structural `define`/`pass`/`app`/`lam{n}` + leaf op `O`, run as `OpDB<Op>`) and working higher-order hooks (one `Lam(n)` enode per
  binder group, one flat `App` per call). Both `lams_cost` and
  `stub_application_size` are constant in arity, because a flat language keeps
  arity in the child vector rather than in a chain of nodes.
- Snapshot cases for that language must set `oracle = "beta-flat"`, which parses
  the flat dialect (`lam{n}` binder groups, variadic `app`, `define` as a let)
  before β-reducing (`scripts/check_all_outputs.py`'s `load_oracles` enforces
  this both ways). Without it those heads parse as ordinary symbols, so the
  check ends up comparing a different program: it may fail spuriously or pass
  vacuously, and in neither case is it checking what you think.

Keep the manifest and CLAUDE.md in sync when the suite changes.

## Development Notes

- The project uses Rust edition 2024
- When working with e-graphs, remember that multiple equivalent expressions are stored in the same e-class
- **Keep this file up to date**: whenever code changes disagree with anything written here, update CLAUDE.md as part of the same change.
