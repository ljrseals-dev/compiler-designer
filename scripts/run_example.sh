#!/usr/bin/env bash
# Run the educational NextDC-Agent on the counter example
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "=== NextDC-Agent educational demo ==="
echo

python -m src.nextdc_agent --rtl examples/counter.v --period 5.0 --json

echo
echo "=== Alternative: full nextdc compile flow ==="
python -m src.nextdc compile examples/counter.v --out build/counter || true

echo
echo "Done. Artifacts (if produced) are under build/"
