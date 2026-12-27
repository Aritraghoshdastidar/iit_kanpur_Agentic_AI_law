#!/usr/bin/env bash
# Task 5 prompt comparison on the FROZEN stress cases X1/X2: static / manual / automatic finisher, 3 trials each.
# Run only after <role>.auto.v1 is frozen by the optimiser.
# usage: bash experiments/t5/prompt_final.sh <new tag> [role=finisher] [adapter=agent.py]
set -u
TAG=${1:-}; ROLE=${2:-finisher}; AG=${3:-agent.py}
(cd "$(dirname "$0")/../.." && . experiments/guard.sh && guard_tag "$TAG") || exit 2
cd "$(dirname "$0")/../../VAIDH_Agentic_AI_Data_230/common"
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1 VAIDH_LLM_TIMEOUT=60   # design.md amendment 1
unset VAIDH_MAX_MODEL_CALLS
O=../../results/t5/prompts; mkdir -p $O
S=../../experiments/t5/stress
for P in ${PROMPT_VERSIONS:-$ROLE.static.v1 $ROLE.manual.v1 $ROLE.auto.v1}; do
  VAIDH_PROMPT_OVERRIDE="$ROLE=$P" python check.py --cases $S/cases.json --expected $S/expected.json \
    --repeat 3 --output $O/$TAG-$P.json --agent python ../../$AG
done
