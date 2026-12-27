#!/usr/bin/env bash
# Task 4: replay E05..E13 from the frozen seed for each strategy, with the declared custom fault, then score.
# usage: bash experiments/t4/run.sh <new tag> [strategies...]   e.g. bash experiments/t4/run.sh rev1
set -u
cd "$(dirname "$0")/../.."
TAG=${1:-}; shift || true
. experiments/guard.sh; guard_tag "$TAG" t4
STRATS=${*:-reactive proactive adaptive}
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
DIRS=()
for s in $STRATS; do
  D=runs/t4/$TAG-$s
  rm -rf "$D"
  python -m vaidh.workflow.runner --strategy "$s" --run-dir "$D"
  DIRS+=("$D")
done
mkdir -p results/t4
python -m vaidh.eval.t4 "${DIRS[@]}" > results/t4/$TAG.json
echo "scored -> results/t4/$TAG.json"
