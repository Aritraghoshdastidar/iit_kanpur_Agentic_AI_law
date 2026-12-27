#!/usr/bin/env bash
# Task 5 reduced-budget comparison: proposed system with a declared limit of 4 model calls on matched cases.
# Both sides run here with the same timeout: case limit vs declared limit 4. usage: bash experiments/t5/reduced_budget.sh <new tag>
set -u
TAG=${1:-}
(cd "$(dirname "$0")/../.." && . experiments/guard.sh && guard_tag "$TAG") || exit 2
cd "$(dirname "$0")/../../VAIDH_Agentic_AI_Data_230/common"
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1 VAIDH_LLM_TIMEOUT=60   # design.md amendment 1
unset VAIDH_PROMPT_OVERRIDE
O=../../results/t5/budget; mkdir -p $O
VAIDH_MAX_MODEL_CALLS=4 python check.py --only C01 C04 C06 C09 --output $O/$TAG-proposed-max4.json --agent python ../../agent.py
python check.py --only C01 C04 C06 C09 --output $O/$TAG-proposed-caselimit.json --agent python ../../agent.py
