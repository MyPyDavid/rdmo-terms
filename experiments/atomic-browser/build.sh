#!/usr/bin/env bash
# Run from the Terms checkout. Copy the pinned SDK into the disposable app.
set -euo pipefail

reference=${ATOMIC_CHECKOUT:-../../ontola/atomic-server}
graph=${1:-build/atomic-small}
experiment=experiments/atomic-browser
work=build/browser-src
revision=4b6b44ace0c6aecc04492567f46816eb244e009a

mkdir -p "$work/sdk/lib" "$work/sdk/utils" "$work/public"
GIT_CONFIG_GLOBAL=/dev/null git -C "$reference" archive "$revision" browser/lib/src |
    tar --strip-components=2 -xf - -C "$work/sdk/lib"
GIT_CONFIG_GLOBAL=/dev/null git -C "$reference" archive "$revision" browser/utils/src |
    tar --strip-components=2 -xf - -C "$work/sdk/utils"
cp "$experiment"/{package.json,package-lock.json,index.html,main.js,vite.config.js} "$work/"
cp "$graph/resources.jsonad.json" "$graph/schema/ontology.jsonad.json" "$work/public/"
if [[ -n ${ATOMIC_WASM_DIR:-} ]]; then
    mkdir -p "$work/public/wasm"
    cp "$ATOMIC_WASM_DIR"/{atomic_wasm.js,atomic_wasm_bg.wasm} "$work/public/wasm/"
fi
npm --prefix "$work" --cache build/npm-cache ci
npm --prefix "$work" run build
