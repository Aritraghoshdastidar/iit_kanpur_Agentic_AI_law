#!/usr/bin/env bash
# Task 5 prompt comparison on the FROZEN stress cases X1/X2: static / manual / automatic finisher, 3 trials each.
# Run only after finisher.auto.v1 is frozen by the optimiser. usage: bash experiments/t5/prompt_final.sh <tag>
set -u
TAG=${1:?tag}
cd "$(dirname "$0")/../../VAIDH_Agentic_AI_Data_230/common"
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1 VAIDH_LLM_TIMEOUT=60   # design.md amendment 1
unset VAIDH_MAX_MODEL_CALLS
O=../../results/t5/prompts; mkdir -p $O
S=../../experiments/t5/stress
for P in finisher.static.v1 finisher.manual.v1 finisher.auto.v1; do
  VAIDH_PROMPT_OVERRIDE="finisher=$P" python check.py --cases $S/cases.json --expected $S/expected.json \
    --repeat 3 --output $O/$TAG-$P.json --agent python ../../agent.py
done
