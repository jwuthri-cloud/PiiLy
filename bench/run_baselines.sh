#!/bin/bash
# Run detectors on every prepared test set, skipping finished pairs, then score.
# Usage: bench/run_baselines.sh <threads> <detector> [<detector> ...]
set -u
cd "$(dirname "$0")/.."
threads=$1; shift
for detector in "$@"; do
  for data in data/eval/*.jsonl; do
    dataset=$(basename "$data" .jsonl)
    [ -f "results/predictions/$detector/$dataset.timing.json" ] && continue
    PYTHONPATH=src .venv/bin/python -m piily.eval predict "$detector" "$dataset" --threads "$threads" || echo "FAILED $detector $dataset"
  done
done
PYTHONPATH=src .venv/bin/python -m piily.eval score > results/eval/scores.txt
