#!/usr/bin/env bash
# Install the local chain: Chopsticks plus the official Subtensor v501 runtime.
set -euo pipefail
cd "$(dirname "$0")/../localnet"
npm ci --no-audit --no-fund
[ -f subtensor.wasm ] || curl -fsSL -o subtensor.wasm https://github.com/opentensor/subtensor/releases/download/v501/subtensor.wasm
echo "ba1a9fd86c8b373ea53cf09000c4d2fd33f0a062bdb7942900e0cca5a90e8ec1  subtensor.wasm" | sha256sum -c -
node genesis.mjs
