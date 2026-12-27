#!/usr/bin/env bash
# Final Task 1 trials for the proposed approach (adaptive_coverage) after the fixes of 23 Dec.
# Usage: bash experiments/t1/finish.sh <new tag prefix>   (the committed trials used t1z: t1z1, t1z2, t1z3)
set -u
cd "$(dirname "$0")/../.."
P=${1:-}
. experiments/guard.sh; guard_tag "$P" story
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
for i in 1 2 3; do
  D=runs/story/$P$i-adaptive_coverage; rm -rf $D
  python -m vaidh.story.runner --system adaptive_coverage --stop-before E04 --run-dir $D 2>>runs/$P-story.log
  python -m vaidh.eval.t1 story $D --label $P$i --approach adaptive_coverage --json-out results/t1/$P$i-story-adaptive_coverage.json >/dev/null 2>&1
done
cd VAIDH_Agentic_AI_Data_230/common
for i in 1 2; do
  python check.py --only C01 C02 --output ../../results/t1/$P$i-common-proposed.json --agent python ../../agent.py 2>>../../runs/$P-common.log
done
