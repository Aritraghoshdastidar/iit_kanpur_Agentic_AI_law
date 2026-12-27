#!/usr/bin/env bash
# Improvement round after the first full results (23 Dec, afternoon). New tags only; earlier runs are kept.
#   T4 t4c: saved-work dependency check in observation windows (all three strategies)
#   T3 t3b: new strategy issue_retrieve on R01/R02 + held-out R03 for issue_retrieve and retrieve_read_metadata
#   T2 t2c: memory prompts v2 (concrete values, multi-part answers, out-of-scope refusal) + value rendering
set -u
# Historical round, kept for the record: it re-creates committed tags in place, so it only runs with
# VAIDH_ALLOW_TAG_REUSE=1. To reproduce, use the per-task scripts with a new tag.
[ "${VAIDH_ALLOW_TAG_REUSE:-0}" = 1 ] || { echo "historical script: set VAIDH_ALLOW_TAG_REUSE=1 to re-run it in place" >&2; exit 2; }
cd "$(dirname "$0")/.."
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
bash experiments/t4/run.sh t4c
mkdir -p runs/t3 results/t3
DIRS=""
for S in issue_retrieve retrieve_read_metadata; do
  for Q in R01 R02 R03; do
    [ "$S" = retrieve_read_metadata ] && [ "$Q" != R03 ] && continue   # R01/R02 control already in t3a
    D=runs/t3/t3b-$S-$Q; rm -rf $D
    python -m vaidh.research.runner --strategy $S --question $Q --run-dir $D 2>>runs/t3/t3b.log
    DIRS="$DIRS $D"
  done
done
python -m vaidh.eval.t3 $DIRS --label t3b --json-out results/t3/t3b.json
bash experiments/t2/run.sh t2c
echo "improve_round done"
