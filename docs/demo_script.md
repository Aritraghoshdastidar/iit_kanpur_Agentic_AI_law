# Demo outline (3–5 min, recorded by the author)

Start the UI with `streamlit run app.py` and have a Gemini key in `.env`. If the quota is spent, use the saved runs:
the Run explorer and the scripted workflow replay work offline.

1. **0:00–0:30 Intro (camera).** Introduce yourself and state the problem: one assistant for matter A, with
   permissions enforced in tools.
2. **0:30–1:30 Assistant page.**
   - Pick actor nisha and story request S01. Show the plan, the brief with verified citations, and the trace.
   - Switch to a restricted actor to show that visibility limits what is read.
3. **1:30–2:30 Workflow page.** Replay the scripted run and point out:
   - the stale approval blocked after v1→v2;
   - the restart with 2 PIDs;
   - exactly one committed effect, with the duplicate suppressed.
4. **2:30–3:15 Common benchmark page.** Run one case (for example C02) through `check.py` and show PASS and
   the call count.
5. **3:15–4:15 Results page.** Cover these points:
   - T1 adaptive_coverage reached 9/9 and 8/8.
   - In the 36-run matrix, the proposed system scored 11/12 against 4/12 for the baseline, with fewer calls.
   - Failure / limitation: the auto prompt went 0/6 on unseen stress cases, so it was rolled back. Window
     recall was 0.
6. **4:15–4:45 Own contribution and lessons (camera).**
