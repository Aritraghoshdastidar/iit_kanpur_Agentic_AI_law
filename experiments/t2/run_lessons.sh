#!/usr/bin/env bash
# Task 2 lesson transfer: select lessons from Task 1 execution feedback, then the unfamiliar matter-B request
# with and without them (adaptive orchestrator, coverage off). Usage: bash experiments/t2/run_lessons.sh <trial>
set -u
cd "$(dirname "$0")/../.."
T=${1:-1}
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
[ -f results/t2/lessons.json ] || python -m vaidh.memory.lessons --traces "runs/story/t1*/trace.jsonl" --out results/t2/lessons.json
for C in without_lessons with_lessons; do
  python -m vaidh.memory.lesson_eval --condition $C --run-dir runs/t2/lessons-$C-$T 2>>runs/t2/lessons.log
done
python -m vaidh.memory.lesson_eval --score runs/t2/lessons-without_lessons-$T runs/t2/lessons-with_lessons-$T
