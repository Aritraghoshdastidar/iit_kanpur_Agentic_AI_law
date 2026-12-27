#!/usr/bin/env bash
# Task 1 orchestration comparison. Same model, tools, budget (20 model calls / 40 tool calls per request)
# and inputs for every system; only the orchestration changes.
# Usage: bash experiments/t1/run.sh <new tag>   (e.g. rev1; committed tags are refused)
set -u
cd "$(dirname "$0")/../.."
TAG=${1:-}
. experiments/guard.sh; guard_tag "$TAG" story
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
mkdir -p runs/story results/t1

# Story: S01 (initial brief, high complexity) and S02 (update after new documents, medium)
for SYS in single plan_execute adaptive; do
  python -m vaidh.story.runner --system $SYS --stop-before E04 --run-dir runs/story/$TAG-$SYS 2>>runs/$TAG-story.log
done

# Common cases of lower complexity: C01 (change after a deliverable), C02 (tool failure + distractors)
cd VAIDH_Agentic_AI_Data_230/common
for SYS in baseline plan_execute agent; do
  python check.py --only C01 C02 --output ../../results/t1/$TAG-common-$SYS.json --agent python ../../$SYS.py 2>>../../runs/$TAG-common.log
done
