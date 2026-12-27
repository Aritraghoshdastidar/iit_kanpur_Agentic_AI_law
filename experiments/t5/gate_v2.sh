#!/usr/bin/env bash
# Task 5 post-fix: optimiser gate v2 (design.md amendment 3) on the single-agent role, then the frozen X1/X2
# comparison static.v1 / auto.v1 / auto.v2, 3 trials each.
# usage: bash experiments/t5/gate_v2.sh <new optimiser tag> <new final tag> [reuse_v0_dir]   (history: every earlier log)
# committed: opt7 + t5u. Note: the retained candidate is written to prompts/single_agent.auto.v2.md (by design);
# python scripts/reset.py --restore puts the committed prompt back.
set -u
cd "$(dirname "$0")/../.."
TAG=${1:-}; FIN=${2:-}; REUSE=${3:-}
. experiments/guard.sh; guard_tag "$TAG"; guard_tag "$FIN"
HIST=$(ls results/t5/optimizer/opt*/log.json | grep -v "/opt1/" | grep -v "/$TAG/")
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1 VAIDH_LLM_TIMEOUT=60 VAIDH_LLM_CACHE=off
python -m vaidh.optimize.optimizer --tag $TAG --role single_agent --agent baseline.py --gate v2 \
  --select-as auto.v2 --no-degraded ${REUSE:+--reuse-v0 $REUSE} --history $HIST \
  || { echo "optimiser failed (see above); X1/X2 comparison NOT run"; exit 1; }
PROMPT_VERSIONS="single_agent.static.v1 single_agent.auto.v1 single_agent.auto.v2" \
  bash experiments/t5/prompt_final.sh $FIN single_agent baseline.py
