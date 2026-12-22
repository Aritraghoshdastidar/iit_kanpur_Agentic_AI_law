#!/usr/bin/env bash
# Final Task 1 trials for the proposed approach (adaptive_coverage) after the fixes of 23 Dec.
set -u
cd "$(dirname "$0")/../.."
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
for i in 1 2 3; do
  D=runs/story/t1z$i-adaptive_coverage; rm -rf $D
  python -m vaidh.story.runner --system adaptive_coverage --stop-before E04 --run-dir $D 2>>runs/t1z-story.log
  python -m vaidh.eval.t1 story $D --label t1z$i --approach adaptive_coverage --json-out results/t1/t1z$i-story-adaptive_coverage.json >/dev/null 2>&1
done
cd VAIDH_Agentic_AI_Data_230/common
for i in 1 2; do
  python check.py --only C01 C02 --output ../../results/t1/t1z$i-common-proposed.json --agent python ../../agent.py 2>>../../runs/t1z-common.log
done
