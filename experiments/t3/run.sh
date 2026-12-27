#!/usr/bin/env bash
# Task 3 investigation comparison: every strategy on R01 and R02, same model, tools, budget (20 model /
# 40 tool calls) and client context versions; verification inside each strategy; evaluator judge afterwards.
# Usage: bash experiments/t3/run.sh <new tag> [strategies...]   (committed tags are refused)
set -u
cd "$(dirname "$0")/../.."
TAG=${1:-}; shift || true
. experiments/guard.sh; guard_tag "$TAG" t3
STRATS=${*:-single_verify retrieve_read_plain retrieve_read_metadata iterative adversarial}
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
mkdir -p runs/t3 results/t3
DIRS=""
for S in $STRATS; do
  for Q in R01 R02; do
    D=runs/t3/$TAG-$S-$Q; rm -rf $D
    python -m vaidh.research.runner --strategy $S --question $Q --run-dir $D 2>>runs/t3/$TAG.log
    DIRS="$DIRS $D"
  done
done
python -m vaidh.eval.t3 $DIRS --label $TAG --json-out results/t3/$TAG.json
