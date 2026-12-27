#!/usr/bin/env bash
# Task 5 component ablation: coverage ledger + deterministic completion REMOVED (system "adaptive") vs the
# proposed adaptive_coverage, on story S01 and S02 (matched model, tools, limits, current code).
# Compare with results/t1/t1y{1,2,3}-story-adaptive_coverage.json (same code version, full component).
# usage: bash experiments/t5/ablation.sh <trials> <new tag prefix>   (committed: 2 trials, prefix t5abl)
set -u
cd "$(dirname "$0")/../.."
P=${2:-}
. experiments/guard.sh; guard_tag "$P" story
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1 VAIDH_LLM_TIMEOUT=60   # design.md amendment 1
unset VAIDH_PROMPT_OVERRIDE VAIDH_MAX_MODEL_CALLS
mkdir -p results/t5/ablation
for i in $(seq 1 ${1:-2}); do
  for S in adaptive adaptive_coverage; do
    D=runs/story/$P$i-$S; rm -rf $D
    python -m vaidh.story.runner --system $S --stop-before E04 --run-dir $D 2>>runs/t5-ablation.log
    python -m vaidh.eval.t1 story $D --label $P$i --approach $S --json-out results/t5/ablation/$P$i-story-$S.json >/dev/null 2>&1
  done
done
