#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 agent_publisher.py "Best Educational FPGA Audio Synthesizer" --outdir business --dry-run
echo "Generated files are under business/site/"
