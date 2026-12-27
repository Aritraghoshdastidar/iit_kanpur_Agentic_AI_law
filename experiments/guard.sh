# Sourced by the experiment scripts (run from the repository root).
# guard_tag TAG RUNS_SUBDIR: refuse a tag that the committed evidence already uses, so a rerun can never
# overwrite or rm -rf a committed run folder. Choose a new tag (for example rev1). The author re-running a
# historical round in place sets VAIDH_ALLOW_TAG_REUSE=1.
guard_tag() {
  local t=$1 sub=${2:-} hit=""
  [ "${VAIDH_ALLOW_TAG_REUSE:-0}" = 1 ] && return 0
  if [ -z "$t" ]; then echo "a tag is required, for example rev1" >&2; exit 2; fi
  hit=$( (git show HEAD:results/results.csv 2>/dev/null || cat results/results.csv) | cut -d, -f1 \
         | grep -E "^${t}([-.]|[0-9]+(-|$)|$)" | head -1)
  if [ -z "$hit" ] && [ -n "$sub" ]; then
    hit=$(ls -d runs/"$sub"/"$t"-* runs/"$sub"/"$t"[0-9]-* 2>/dev/null | head -1)
  fi
  if [ -n "$hit" ]; then
    echo "refusing tag '$t': it is already used by committed evidence ($hit)." >&2
    echo "Choose a new tag (for example rev1); outputs go to new folders and nothing committed is touched." >&2
    exit 2
  fi
}
