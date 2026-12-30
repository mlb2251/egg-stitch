PORT ?= 8066

dev:
	python3 run.py $(or $(RUN),dev)

.PHONY: server
server:
	python3 viz/server.py $(PORT)

# ── WASM ───────────────────────────────────────────────────────────────────────
# Prerequisites (one-time):
#   cargo install wasm-pack
#   rustup target add wasm32-unknown-unknown

.PHONY: wasm
wasm:
	wasm-pack build wasm --target web
	node --test wasm/tests/estitch.test.js

# stitch:
