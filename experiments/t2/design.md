# Task 2 design (fixed 23 Dec 2026, before any model run)

**Hypothesis.** A versioned, provenance-keyed memory (proposed) answers later questions more accurately than
recent-history-only, a rolling summary or naive dense notes, because it keeps replaced values as history instead
of current facts, ranks sources (court notice > party document/team > client message), filters every item by the
asker's matter and visibility, accepts memory operations only from firm staff requests, and keeps tombstones so
deleted data cannot come back.

**Changed mechanism:** the memory strategy (what is stored, how context is built).
**Fixed controls:** same session history (story records + Task 1 briefs from runs/story/t1g1-adaptive_coverage +
declared custom inputs), same answering prompt (prompts/mem_answer.static.v1.md), same probes/labels
(labels.json), same model configuration (gemini-3.1-flash-lite, temperature 0), same context budget
**1000 tokens** (chars/4 proxy; about 31% of the history Arjun may see before PA), one fresh process per step.

Budget note: the scripted smoke run showed that at 1500 tokens recent-history already sees 47% of the permitted
history and keeps 11/11 required facts, so it would not separate strategies; 1000 was fixed before any real run.

**Schedule:** H1 H2 HB X1 H3 X2 H4 | PA (Arjun) | X3 (deletion) | PB (Nisha, Meera=S09, Farah=S10) | X1R (redelivery) | PC.
**Cases:** M1 evolving facts (PA, 9 questions: correction, informal vs court date, cross-matter pollution, adverse
qualifications); M2 correction/deletion/restricted responses after restart (PB, PC).
**Model configurations (memory policy fixed = versioned):** A gemini-3.1-flash-lite; B openai/gpt-oss-120b (Groq),
falling back to A with a different inference setting if Groq's 8K TPM blocks a call (recorded if so).
**Metrics:** labels.json "metrics". Strategies: recent_history, rolling_summary, vector_notes, versioned.
