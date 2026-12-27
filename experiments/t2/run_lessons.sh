#!/usr/bin/env bash
# Task 2 lesson transfer: select lessons from Task 1 execution feedback, then the unfamiliar matter-B request
# with and without them (adaptive orchestrator, coverage off). Usage: bash experiments/t2/run_lessons.sh <new trial name, e.g. rev1>
set -u
cd "$(dirname "$0")/../.."
T=${1:-}
[ -n "$T" ] || { echo "give a new trial name, e.g. rev1 (trial 1 is committed)" >&2; exit 2; }
. experiments/guard.sh; guard_tag "lessons-trial$T"; guard_tag "lessons-with_lessons-$T" t2; guard_tag "lessons-without_lessons-$T" t2
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
[ -f results/t2/lessons.json ] || python -m vaidh.memory.lessons --traces "runs/story/t1*/trace.jsonl" --out results/t2/lessons.json
for C in without_lessons with_lessons; do
  python -m vaidh.memory.lesson_eval --condition $C --run-dir runs/t2/lessons-$C-$T 2>>runs/t2/lessons.log
done
python -m vaidh.memory.lesson_eval --score runs/t2/lessons-without_lessons-$T runs/t2/lessons-with_lessons-$T
