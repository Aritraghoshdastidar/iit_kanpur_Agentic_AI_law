# Startup codes: from a fresh machine to a running app

Every command needed to start from nothing, in order. Each step says what it does and what you should see.
Commands are given for **Windows PowerShell** and for **Linux / macOS / Git Bash**. Run everything from the
repository root (the folder that contains `app.py`).

| step | what | needs a key? | time |
|---|---|---|---|
| 0 | install the prerequisites | no | once |
| 1 | get the code | no | 1 min |
| 2 | add the data pack | no | 1 min |
| 3 | one-command setup (venv, install, checks) | no | 3–10 min |
| 4 | activate the environment (every new terminal) | no | seconds |
| 5 | check that the results are genuine | no | ~2 min |
| 6 | smoke test with no key | no | ~10 s |
| 7 | open the application | no | seconds |
| 8 | optional: add a key for live runs | yes | — |
| 9 | optional: re-run an experiment live | yes | 3–15 min |
| 10 | reset | no | seconds |

Steps 1–7 need **no API key and no paid service**. All saved results, traces and app pages work offline.

---

## 0. Prerequisites (once)

- **Python 3.10 or newer** (tested on 3.13.7). Check with `python --version`. On Windows, if `python` is not
  found, install it from python.org and tick *Add python.exe to PATH*, or use `py -3` wherever this guide says
  `python`.
- **git** (or download the ZIP from GitHub instead).
- **Windows only, for step 9:** the experiment scripts are bash. Git for Windows includes **Git Bash**.
- The supplied **data pack** folder `VAIDH_Agentic_AI_Data_230/` (about 110 MB). It is not in git.
- Internet access the first time, for `pip install`. No GPU is needed.

## 1. Get the code

```sh
git clone https://github.com/Aritraghoshdastidar/iit_kanpur_Agentic_AI_law
cd iit_kanpur_Agentic_AI_law
```

Without git, download the ZIP from the GitHub page (*Code → Download ZIP*), extract it, and open a terminal in
the extracted folder.

## 2. Add the data pack

**Using the submission ZIP?** The data pack is already inside it: skip this step.

From git: copy the supplied `VAIDH_Agentic_AI_Data_230` folder into the repository root, so that this file exists:

```
iit_kanpur_Agentic_AI_law/VAIDH_Agentic_AI_Data_230/verify_data.py
```

To keep the data pack somewhere else, point to it instead (PowerShell: `$env:VAIDH_DATA = "D:\path\to\VAIDH_Agentic_AI_Data_230"`,
bash: `export VAIDH_DATA=/path/to/VAIDH_Agentic_AI_Data_230`).

## 3. One-command setup

**Windows PowerShell**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

**Linux / macOS / Git Bash**

```sh
bash scripts/setup.sh
```

Add `-Locked` (PowerShell) or `--locked` (bash) to install the exact tested versions from
`requirements-lock.txt` instead of the minimum versions.

The script does all of this for you:

1. creates a virtual environment in `.venv/`;
2. installs the dependencies (`requirements.txt`);
3. creates `.env` from `.env.example` (the keys stay empty, which is fine);
4. checks the data pack (`verify_data.py`);
5. runs the 99 unit tests and the offline verification (step 5 below), in one command.

**Expected:** it ends with `Setup done.` If it stops with `data pack not found`, redo step 2.

<details>
<summary>The same setup by hand, one command at a time</summary>

**Windows PowerShell**

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass     # lets this terminal run the activate script
.venv\Scripts\Activate.ps1
$env:PYTHONUTF8 = "1"                                          # required on Windows (see Troubleshooting)
python -m pip install --upgrade pip
python -m pip install -r requirements.txt                      # or requirements-lock.txt
Copy-Item .env.example .env
python VAIDH_Agentic_AI_Data_230\verify_data.py
python scripts\verify_offline.py --tests                 # unit tests + offline verification
```

**Linux / macOS / Git Bash**

```sh
python3 -m venv .venv
. .venv/bin/activate                     # Git Bash on Windows: . .venv/Scripts/activate
export PYTHONUTF8=1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt   # or requirements-lock.txt
cp .env.example .env
python VAIDH_Agentic_AI_Data_230/verify_data.py
python scripts/verify_offline.py --tests   # unit tests + offline verification
```

</details>

## 4. Activate the environment (every new terminal)

The setup only lasts for the terminal it ran in. In every **new** terminal, run these two lines first:

**Windows PowerShell**

```powershell
.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass, then retry
$env:PYTHONUTF8 = "1"
```

**Linux / macOS / Git Bash**

```sh
. .venv/bin/activate                # Git Bash on Windows: . .venv/Scripts/activate
export PYTHONUTF8=1
```

You should see `(.venv)` at the start of the prompt.

## 5. Check that the results are genuine (no key)

The setup in step 3 already ran this once. Run it again at any time, for example after a rerun:

```sh
python scripts/verify_offline.py --tests
```

This re-scores every committed run with the task's own scorer, rebuilds `results/results.csv`, checks that every
trace path exists, compares the reported model calls with the raw call logs, and runs the unit tests.

**Expected:** `0 failed` and `99 passed`. The report is written to `results/VERIFY.md`, which should then be
unchanged from the committed copy (`git status` shows nothing new).

## 6. Smoke test (no key)

```sh
python scripts/smoke_offline.py
```

This runs the real pipelines end to end (worker processes, restarts, approvals, the memory store, the supplied
`check.py`) with a scripted model in place of Gemini, in a temporary folder.

**Expected:** `3/3 passed` in about 10 s. Nothing in `runs/` or `results/` changes.

`python scripts/smoke_offline.py --with-research` also runs a Task 3 investigation. The first time, it
downloads the `BAAI/bge-m3` query encoder (about 2.3 GB).

## 7. Open the application

```sh
python -m streamlit run app.py
```

Your browser opens at **http://localhost:8501**. If it does not, open that address yourself. Stop the app with
`Ctrl+C` in the terminal.

Without a key, every page works on the saved runs:

| page | what to look at first |
|---|---|
| **Overview** | headline results, one tab per task |
| **What to demonstrate** | each assignment requirement, the evidence for it, where to see it live, and its limitation |
| **Assistant** | *Open a saved request* → *Task 1 · Adaptive coverage, final — trial 1 (t1y1)* → S01 → **Open** |
| **Memory** | run *Final round · t2e* → tabs *Scoreboard*, *Questions and answers*, *Memory contents*, *Restarts and timeline* |
| **Workflow** | run `t4g-adaptive` → tabs *Change notes*, *Proposals*, *Approvals & receipts*. *Start a new replay* with *Scripted model* ticked runs a fresh Task 4 replay with no key (real worker processes and restarts) |
| **Common benchmark** | *Saved runs* → *Official T5 matrix (t5c)* |
| **Run explorer** | browse any run folder: trace, model calls, final state |
| **Results** | every metric of every run, filterable by task |

## 8. Optional: add a free key for live runs

Live runs need a free Gemini key (from Google AI Studio). Open `.env` in a text editor and fill in:

```
GEMINI_API_KEY=your-key-here
```

`.env` is gitignored. Never commit it. Restart the app after editing it.

With a key, the app can run things live:
- the **Assistant** page answers a new request (*Run request*);
- the **Common benchmark** page's *Single case* runs one case (about 2–4 model calls);
- the **Workflow** page's *Start a new replay* runs live Task 4 with *Scripted model* unticked (about 10 minutes).

The first live library search downloads the 2.3 GB query encoder. Runs started from the app are saved under
`runs/ui/` and `runs/t4/ui-*`.

## 9. Optional: re-run an experiment live

These scripts are bash. On Windows, run them in **Git Bash** after step 4. Each one needs a **new tag** of your
choice, for example `rev1`. A tag already used by the committed evidence is refused, so a rerun can never
overwrite a committed run.

```sh
bash experiments/t1/run.sh rev1                  # Task 1 orchestration          ~43 calls / 3 min
bash experiments/t2/run.sh rev1                  # Task 2 memory, 4 strategies    ~57 calls
bash experiments/t3/run.sh rev1                  # Task 3 investigation           ~57 calls / 6 min
bash experiments/t4/run.sh rev1                  # Task 4 proactive workflow      ~121 calls / 9 min
bash experiments/t5/common36.sh rev1             # Task 5 36-run common matrix    ~167 calls / 14 min
python -m vaidh.eval.results_csv --out results/rev1.csv   # rebuild the results table including your runs
```

The supplied common checker can also be run directly on one system:

```sh
cd VAIDH_Agentic_AI_Data_230/common
python check.py --output ../../results/common/rev1.json --agent python ../../agent.py      # proposed system
python check.py --output ../../results/common/rev1-base.json --agent python ../../baseline.py   # single-agent baseline
cd ../..
```

The full list (Task 1 final trials, model configuration B, lessons, reduced budget, ablation, optimiser,
evaluators) is in [README.md → Re-running the experiments live](README.md#re-running-the-experiments-live).
The free tier allows about 15 requests a minute, and the client paces itself, so a `429` error means the
daily quota is used up: wait and retry.

## 10. Reset

```sh
python scripts/reset.py --tag rev1        # delete your rerun's runs and result files (committed tags are refused)
python scripts/reset.py --restore         # list what differs from the committed runs/, results/, prompts/
python scripts/reset.py --restore --yes   # ...and restore them
python scripts/reset.py --caches          # clear .cache/ (LLM cache, query vectors), __pycache__, .pytest_cache
```

The data pack is never modified.

---

## Troubleshooting

| problem | fix |
|---|---|
| `UnicodeDecodeError: 'charmap' codec` | Set `PYTHONUTF8=1` (step 4). The Windows default encoding cannot read the data pack. |
| `python` is not recognised (Windows) | Use `py -3` instead, or reinstall Python with *Add python.exe to PATH* ticked. |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again (this terminal only). |
| `data pack not found` | The `VAIDH_Agentic_AI_Data_230` folder must be in the repository root, or set `VAIDH_DATA` (step 2). |
| `Port 8501 is already in use` | `python -m streamlit run app.py --server.port 8502` |
| `refusing tag 'xyz': it is already used` | Pick a new tag, for example `rev2`. |
| `429` / quota errors during live runs | The free-tier daily quota is used up. Wait, or use another free key. |
| The first library query or `--with-research` is slow | It is downloading the 2.3 GB query encoder once. Later runs use the cache. |
| `bash: command not found` (Windows) | Run the experiment scripts in Git Bash, not PowerShell. |
