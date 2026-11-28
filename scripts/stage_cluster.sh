#!/bin/bash
# Copy what a training job needs from this machine to a Slurm cluster: code, encoder folders and one data set.
# Nothing here is a credential: no .env, no token, no hub cache.
# Usage: scripts/stage_cluster.sh <ssh host> <store> <code folder> <code name> <data set under data/synth, e.g. train_v0>
# The ssh host is the login name of the cluster in your ssh config. The store is your folder on its shared storage.
# The code folder holds src/, scripts/, pyproject.toml and uv.lock. Give a frozen copy (.cache/stage_v0) when
# the working tree is being edited, or "." for the working tree.
# The code name is the folder of the copy on the cluster ($store/git/<code name>). A queued or running job reads
# its code from this folder when it starts: give a new name to a new code version while jobs of the old one wait.
set -eu
host=$1
store=$2
code=$(cd "$3" && pwd)
code_name=$4
data=$5
cd "$(dirname "$0")/.."

for file in src/piily/train.py scripts/train.sbatch pyproject.toml uv.lock; do
    [ -f "$code/$file" ] || { echo "missing $code/$file" >&2; exit 1; }
done
ssh "$host" "mkdir -p $store/git/$code_name $store/models $store/exp/data/piily/$data $store/exp/logs"
rsync -a --delete --exclude .venv --exclude .cache --exclude results --exclude data --exclude __pycache__ --exclude .pytest_cache \
    --exclude .ruff_cache "$code/" "$host:$store/git/$code_name/"
for model in mmBERT-small mmBERT-base mdeberta-v3-base; do
    rsync -a --exclude .cache ".cache/backbones/$model/" "$host:$store/models/$model/"
done
rsync -a "data/synth/$data/docs.jsonl" "$host:$store/exp/data/piily/$data/docs.jsonl"
ssh "$host" "ls -l $store/git/$code_name $store/models/* $store/exp/data/piily/$data"
