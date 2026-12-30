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

.PHONY: deploy-site
deploy-site:
	site/deploy.sh

# ── WASM ───────────────────────────────────────────────────────────────────────
# Prerequisites (one-time):
#   cargo install wasm-pack
#   rustup target add wasm32-unknown-unknown

.PHONY: wasm
wasm:
	wasm-pack build wasm --target web
	node --test wasm/tests/estitch.test.js

# stitch:
