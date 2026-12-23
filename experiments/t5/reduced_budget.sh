#!/usr/bin/env bash
# Task 5 reduced-budget comparison: proposed system with a declared limit of 4 model calls on matched cases.
# Compare with the same cases in results/t5/common/<tag>-proposed.json (case limit). usage: ... <tag>
set -u
TAG=${1:?tag}
cd "$(dirname "$0")/../../VAIDH_Agentic_AI_Data_230/common"
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
unset VAIDH_PROMPT_OVERRIDE
O=../../results/t5/budget; mkdir -p $O
VAIDH_MAX_MODEL_CALLS=4 python check.py --only C01 C04 C06 C09 --output $O/$TAG-proposed-max4.json --agent python ../../agent.py
