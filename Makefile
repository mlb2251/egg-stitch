PORT ?= 8066

dev:
	python3 run.py $(or $(RUN),dev)

.PHONY: server
server:
	python3 viz/server.py $(PORT)

.PHONY: site
site:
	python3 site/build.py
	python3 -m http.server --directory site/dist 8067

# ── WASM ───────────────────────────────────────────────────────────────────────
# Prerequisites (one-time):
#   cargo install wasm-pack
#   rustup target add wasm32-unknown-unknown

.PHONY: wasm
wasm:
	wasm-pack build --target web --features wasm

.PHONY: wasm-prof
wasm-prof:
	wasm-pack build --no-opt --target web --features wasm

.PHONY: wasm-debug
wasm-debug:
	wasm-pack build --dev --target web --features wasm

.PHONY: wasm-dev
wasm-dev: wasm server

# stitch:
