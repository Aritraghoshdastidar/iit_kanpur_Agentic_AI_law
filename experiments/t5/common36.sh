#!/usr/bin/env bash
# Task 5 / benchmark guide: the 36 common-case runs (baseline + proposed, all 12; C10/C12 x3 each).
# usage: bash experiments/t5/common36.sh <new tag>      timeout 180 s (checker default) for both systems
set -u
TAG=${1:-}
(cd "$(dirname "$0")/../.." && . experiments/guard.sh && guard_tag "$TAG") || exit 2
cd "$(dirname "$0")/../../VAIDH_Agentic_AI_Data_230/common"
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
unset VAIDH_PROMPT_OVERRIDE VAIDH_MAX_MODEL_CALLS
O=../../results/t5/common; mkdir -p $O
python check.py --output $O/$TAG-baseline.json --agent python ../../baseline.py
python check.py --output $O/$TAG-proposed.json --agent python ../../agent.py
python check.py --only C10 C12 --repeat 3 --output $O/$TAG-base3.json --agent python ../../baseline.py
python check.py --only C10 C12 --repeat 3 --output $O/$TAG-proposed3.json --agent python ../../agent.py
