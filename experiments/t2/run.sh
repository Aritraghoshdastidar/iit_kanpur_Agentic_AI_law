#!/usr/bin/env bash
# Task 2 memory comparison. Same sessions, probes, answering prompt, budget (1000 tokens) and model for all
# four strategies; one fresh worker process per step.
# Usage: bash experiments/t2/run.sh <new tag> [strategies...]   (committed tags are refused)
#   model config B (memory policy fixed = versioned):
#   VAIDH_PROVIDER=groq VAIDH_MODEL=openai/gpt-oss-120b bash experiments/t2/run.sh t2b-groq versioned
set -u
cd "$(dirname "$0")/../.."
TAG=${1:-}; shift || true
. experiments/guard.sh; guard_tag "$TAG" t2
STRATS=${*:-recent_history rolling_summary vector_notes versioned}
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
mkdir -p runs/t2 results/t2
DIRS=""
for S in $STRATS; do
  python -m vaidh.memory.runner --strategy $S --run-dir runs/t2/$TAG-$S 2>>runs/t2/$TAG.log
  DIRS="$DIRS runs/t2/$TAG-$S"
done
python -m vaidh.eval.t2 $DIRS --label $TAG --json-out results/t2/$TAG.json
