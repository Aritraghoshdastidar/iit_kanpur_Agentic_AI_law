#!/usr/bin/env bash
# Runs every case the Streamlit "Common benchmark" page offers, through the same check.py + adapter path.
set -u
ROOT=$(pwd -W)
PY=/c/Python313/python.exe
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1 VAIDH_LLM_CACHE=off VAIDH_LLM_TIMEOUT=60
DATA=$($PY -c "from vaidh import config;print(config.DATA/'common')")
for adapter in agent.py baseline.py; do
  for cid in C01 C02 C03 C04 C05 C06 C07 C08 C09 C10 C11 C12 X1 X2; do
    if [[ $cid == C* ]]; then cases=cases.json; exp=expected.json
    else cases="$ROOT/experiments/t5/stress/cases.json"; exp="$ROOT/experiments/t5/stress/expected.json"; fi
    out="$ROOT/runs/ui/all/${adapter%.py}-$cid.json"
    (cd "$DATA" && $PY check.py --cases "$cases" --expected "$exp" --only $cid --output "$out" \
        --agent $PY "$ROOT/$adapter" > /dev/null 2>&1)
    $PY -c "import json,sys;r=json.load(open(sys.argv[1],encoding='utf-8'))[0];u=r['result'].get('usage') or {};print(sys.argv[2],sys.argv[3],'PASS' if r['passed'] else 'FAIL',r['failed_checks'],u.get('model_calls'),u.get('failed_model_calls'),flush=True)" "$out" "${adapter%.py}" $cid || echo "${adapter%.py} $cid NO_RESULT"
  done
done
echo ALL_DONE
