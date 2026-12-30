#!/usr/bin/env bash
# Publishes the website, with the current wasm/pkg, to https://kavigupta.org/estitch/.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=${SITE_REPO:-git@github.com:kavigupta/kavigupta.github.com.git}

rm -rf site/dist
npm ci --prefix site
python3 site/build.py

clone=$(mktemp -d)
trap 'rm -rf "$clone"' EXIT
git clone --quiet --depth 1 --branch master --filter=blob:none --sparse "$repo" "$clone"
git -C "$clone" sparse-checkout set estitch
rm -rf "$clone/estitch"
cp -r site/dist "$clone/estitch"
git -C "$clone" add estitch
if git -C "$clone" diff --cached --quiet; then
  echo "already up to date"
  exit
fi
git -C "$clone" commit --quiet -m "Update estitch from mlb2251/estitch@$(git describe --always --dirty --exclude '*')"
git -C "$clone" show --stat --format=%s
git -C "$clone" push origin master
