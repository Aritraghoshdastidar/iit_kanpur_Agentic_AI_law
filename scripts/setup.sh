#!/usr/bin/env bash
# One-time setup for reviewers (Linux, macOS, or Git Bash on Windows). Run from the repository root:
#   bash scripts/setup.sh            # minimum versions (requirements.txt)
#   bash scripts/setup.sh --locked   # exact tested versions (requirements-lock.txt)
# It creates .venv, installs the dependencies, creates .env from the template, checks the data pack,
# runs the unit tests and the offline verification. No API key is needed for any of these steps.
set -euo pipefail
cd "$(dirname "$0")/.."
REQ=requirements.txt
[ "${1:-}" = "--locked" ] && REQ=requirements-lock.txt
export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1

PY=${PYTHON:-python3}
command -v "$PY" >/dev/null 2>&1 || PY=python
"$PY" -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10+ needed (tested on 3.13)"'

if [ ! -d .venv ]; then
  echo "== creating .venv"
  "$PY" -m venv .venv
fi
if [ -f .venv/bin/activate ]; then . .venv/bin/activate; else . .venv/Scripts/activate; fi

echo "== installing $REQ"
python -m pip install --upgrade pip -q
python -m pip install -r "$REQ" -q

if [ ! -f .env ]; then
  cp .env.example .env
  echo "== created .env from .env.example (add GEMINI_API_KEY only if you want live runs)"
fi

DATA=${VAIDH_DATA:-VAIDH_Agentic_AI_Data_230}
if [ ! -f "$DATA/verify_data.py" ]; then
  echo "!! data pack not found at $DATA"
  echo "   place the supplied VAIDH_Agentic_AI_Data_230 folder in the repository root, or set VAIDH_DATA"
  exit 1
fi
echo "== checking the data pack"
python "$DATA/verify_data.py"

echo "== unit tests"
python -m pytest tests -q

echo "== offline verification (re-scores the committed runs; no model calls)"
python scripts/verify_offline.py

echo
echo "Setup done. Next:"
echo "  . .venv/bin/activate   (Windows Git Bash: . .venv/Scripts/activate)"
echo "  python scripts/smoke_offline.py      # end-to-end runs with the scripted model, no key"
echo "  python -m streamlit run app.py       # the application"
