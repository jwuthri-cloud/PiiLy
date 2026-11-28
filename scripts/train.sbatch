#!/bin/bash
# Fine-tune PiiLy models on a Slurm GPU cluster with a preemptible QoS: one array task per run, one GPU each.
# Preempted jobs are requeued: a run resumes from $OUT/checkpoint.pt on shared storage.
# The job needs no token and calls no API: the encoders are local folders, downloaded before the job.
#
# <store> is your folder on the shared storage of the cluster (every node must see it).
# Before submitting:
#   1. Copy the code to <store>/git/<code name>, the data to <store>/exp/data/piily/<data set>/docs.jsonl and the
#      encoder folders to <store>/models/ (scripts/stage_cluster.sh does the three).
#   2. mkdir -p <store>/exp/logs
#   3. Submit with a unique job name, the log file, the tasks to run, then the store, the code name, the data set
#      and the number of epochs:
#        sbatch --job-name=piily-<run> --output=<store>/exp/logs/%x_%A_%a.out --array=0-3 \
#            scripts/train.sbatch <store> <code name> <data set> <epochs>
#      A run with 3 epochs has the name <encoder>-<data set>-lr<lr>-seed<seed>; another number adds -ep<epochs>.
# The partition and QoS names below are site settings: change them for your cluster.
#SBATCH --job-name=piily-train
#SBATCH --partition=general,overflow
#SBATCH --qos=low
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=16
#SBATCH --mem=128G
#SBATCH --time=0-12:00:00
#SBATCH --open-mode=append
#SBATCH --requeue
set -eu

STORE=$1
CODE_NAME=$2
DATA_NAME=$3
EPOCHS=$4
# array task -> encoder folder, learning rate, seed
RUNS=("mmBERT-small 5e-5 0" "mmBERT-small 5e-5 1" "mdeberta-v3-base 3e-5 0" "mdeberta-v3-base 3e-5 1"
      "mmBERT-base 3e-5 0" "mmBERT-base 3e-5 1"
      "mmBERT-small 5e-5 2" "mmBERT-small 5e-5 3" "mmBERT-small 5e-5 4")  # tasks 6-8: more seeds of mmBERT-small
read -r MODEL LR SEED <<< "${RUNS[$SLURM_ARRAY_TASK_ID]}"

MODEL_DIR=$STORE/models/$MODEL                              # encoder folder: config.json, weights, tokenizer.json
DATA_FILE=$STORE/exp/data/piily/$DATA_NAME/docs.jsonl       # piily.types.Doc JSONL
RUN_NAME=$MODEL-$DATA_NAME-lr$LR-seed$SEED
[ "$EPOCHS" = 3 ] || RUN_NAME=$MODEL-$DATA_NAME-lr$LR-ep$EPOCHS-seed$SEED
OUT=$STORE/exp/runs/piily/$RUN_NAME                         # checkpoints for resume: shared storage, a requeued job lands on another node
FINAL=$STORE/exp/models/piily/$RUN_NAME                     # the final model, without the resume checkpoint

export HF_HOME=$STORE/hf_cache
export HF_HUB_OFFLINE=1                              # never call the hub from the job
# the 7-day cooldown as a date: uv 0.9.0 on the cluster does not read "7 days"
export UV_EXCLUDE_NEWER=$(date -u -d "7 days ago" +%Y-%m-%dT%H:%M:%SZ) PIP_UPLOADED_PRIOR_TO=P7D
export NCCL_NVLS_ENABLE=0
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"
export PYTHONPATH=src PYTHONUNBUFFERED=1

# On SIGTERM (preemption or scancel) stop the children, then stay alive until Slurm ends the job.
# A script that exits by itself with an error is marked FAILED, and Slurm does not requeue a FAILED job.
cleanup() {
    trap '' SIGTERM SIGINT SIGQUIT
    kill -TERM -$$ 2>/dev/null
    wait
    rm -rf "${SCRATCH:-}"
    sleep infinity
}
trap cleanup SIGTERM SIGINT SIGQUIT

# per-job scratch on local disk for temporary files, removed at exit
df -h /tmp
SCRATCH=$(mktemp -d /tmp/${USER}_${SLURM_JOB_ID}_XXXX)
trap 'rm -rf "$SCRATCH"' EXIT
export TMPDIR=$SCRATCH

# node-local venv from the shared uv cache
export UV_PROJECT_ENVIRONMENT=/home/$USER/venvs/piily UV_CACHE_DIR=$STORE/.cache/uv UV_LINK_MODE=copy
cd "$STORE/git/$CODE_NAME"
uv sync --frozen --group train

# The workload runs under srun so Slurm tracks and cleans up its children.
# At a preemption Slurm sends SIGTERM to the steps first, and the job ends only after the grace time. A script that
# exits by itself in that time is marked FAILED and is not requeued. So after a step that a
# signal ended, stay alive: Slurm then ends the job itself and requeues it. If Slurm does not end the job within
# 10 minutes, the signal had another cause (for example the memory limit): fail then.
step() {
    local rc=0
    srun "$@" || rc=$?
    if [ "$rc" -ge 128 ]; then
        echo "step ended by signal $((rc - 128)): waiting for Slurm to end the job"
        sleep 600
    fi
    return "$rc"
}
mkdir -p "$OUT" "$FINAL"
# stop if PyTorch does not see the GPU: piily.train would then train on the CPU without an error
step uv run --no-sync python -c 'import torch; assert torch.cuda.is_available(), "PyTorch does not see the GPU"'
step uv run --no-sync python -m piily.train --train "$DATA_FILE" --model "$MODEL_DIR" --out "$OUT" --seed "$SEED" --lr "$LR" \
    --epochs "$EPOCHS" --threads "$SLURM_CPUS_PER_TASK"
step uv run --no-sync python -m piily.export_onnx "$OUT"

# copy the final model out: every file of $OUT but the resume checkpoint
find "$OUT" -maxdepth 1 -type f ! -name checkpoint.pt -exec cp {} "$FINAL"/ \;
ls -l "$FINAL"
