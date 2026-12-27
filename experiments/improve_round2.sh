#!/usr/bin/env bash
# Improvement round 2 (23 Dec, after the second key's daily quota ran out during t2c; t2c -> invalid/).
#   T4 t4d: + deterministic dependency notes when a window ends unresolved, + tolerant "doc:v1" ids
#   T2 t2d: clean rerun of the t2c configuration (memory prompts v2 + value rendering)
#   X1/X2 stress on the final proposed system (finisher static, current code), 3 trials
# usage: bash experiments/improve_round2.sh [t4tag=t4e] [t2tag=t2e] [stresstag=fix3]   (t4d/t2d/fix2 = invalid, 429)
set -u
# Historical round, kept for the record: it re-creates committed tags in place, so it only runs with
# VAIDH_ALLOW_TAG_REUSE=1. To reproduce, use the per-task scripts with a new tag.
[ "${VAIDH_ALLOW_TAG_REUSE:-0}" = 1 ] || { echo "historical script: set VAIDH_ALLOW_TAG_REUSE=1 to re-run it in place" >&2; exit 2; }
T4=${1:-t4e}; T2=${2:-t2e}; FX=${3:-fix3}
cd "$(dirname "$0")/.."
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
bash experiments/t4/run.sh $T4
bash experiments/t2/run.sh $T2
cd VAIDH_Agentic_AI_Data_230/common
S=../../experiments/t5/stress; mkdir -p ../../results/t5/fix
VAIDH_LLM_TIMEOUT=60 python check.py --cases $S/cases.json --expected $S/expected.json --repeat 3 \
  --output ../../results/t5/fix/$FX-stress-proposed.json --agent python ../../agent.py
echo "improve_round2 done"
