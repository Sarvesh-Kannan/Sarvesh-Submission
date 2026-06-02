# Design: Agentic AI for Discharge Summaries

**Date:** 2026-06-02
**Status:** Approved (pending spec review)
**Scope:** Part 1 (required agent) + Part 2 (learning-from-edits stretch)

## 1. Problem & Goals

Build an **agentic** system that reads a patient's messy, incomplete source notes
(PDFs) and produces a **structured discharge-summary draft for clinician review**.
The system must plan, decide which information it needs, recover from missing/
contradictory data, and — above all — **never invent a clinical fact**.

This is explicitly *not* a single LLM call. We are graded on agentic design
(planning, tool use, recovery, control) and, above all, **clinical safety**.

### Required output sections
Patient demographics · admission & discharge dates · principal and secondary
diagnoses · hospital course · procedures · discharge medications with changes from
admission clearly noted · allergies · follow-up instructions · pending results ·
discharge condition.

### Hard requirements (Part 1)
1. A real agent loop — plan and **re-plan** from what it reads / what tools return.
2. PDF ingestion — extract relevant content from source PDFs.
3. **No fabrication** — any field not sourced from documents is marked
   `MISSING/PENDING – FLAG FOR CLINICIAN REVIEW`. Output is always a draft.
4. Handle pending / missing data — say so, never fill a plausible value.
5. Medication reconciliation — compare admission vs discharge; flag adds/stops/
   changes with no documented reason rather than silently resolving.
6. Handle conflicting information — flag conflicts, never arbitrarily pick one.
7. Use tools, and decide when — mock drug-interaction lookup + escalation action;
   interactions/safety concerns must be surfaced and escalated, not buried.
8. Robust failure handling — retry / fall back / report; never crash, never behave
   as if a failed call succeeded.
9. Control — hard step/iteration cap.
10. Observability — readable trace per step: reasoning → action → inputs → result →
    next decision.

## 2. Key Decisions (locked)

| Decision | Choice | Rationale |
|---|---|---|
| LLM provider | **Anthropic (Claude)** via `ANTHROPIC_API_KEY` | User is in the Claude ecosystem. |
| Scope | **Part 1 + Part 2** | Strongest submission. |
| Framework | **LangGraph** | User choice; state-machine graph fits the re-planning requirement. |
| Interface | **CLI + draft/trace files** | Simpler; Streamlit optional later. Demo via screen-recorded CLI. |
| Part 2 learning | **Correction memory (RAG)** | Improves monotonically as memory grows, runs offline, trivially explainable; no weight fine-tuning (impractical on an API model). |
| Part 2 eval data | **Synthesize ~8–12 patients + per-section metrics** | Need multiple drafts for a real before/after curve; only patient 2 is real. |

## 3. Architecture (Part 1)

A **state-driven LangGraph**, not a linear chain. A `planner` node inspects state
each turn and routes to the next node, re-planning based on what is still unsourced,
what tools returned, or what failed — until the plan is empty or `max_steps`
(default **15**) is reached.

### 3.1 Monorepo layout
```
app/
  schemas.py        Pydantic: SourcedField[T] (value+source_quote+location+status),
                    DischargeSummary, MedicationReconciliation, Conflict, Escalation
  state.py          AgentState (plan, step_count, max_steps, source_segments,
                    extracted, conflicts, med_recon, escalations, trace, status)
  ingest.py         PDF extraction (pdfplumber) -> normalized labeled source segments
  llm.py            Anthropic wrapper: retry, timeout, structured-output parsing,
                    deterministic mock backend fallback (offline / no key)
  tools/
    drug_interactions.py   mock rules table; deterministic; offline
    escalation.py          append-only escalation sink (flag for clinician review)
    base.py                retry / timeout / empty-result wrapper + fault injection
  nodes/
    planner.py      chooses next objective; conditional routing; enforces step cap
    extractor.py    LLM fills targeted fields WITH verbatim source_quote + location
    reconciler.py   admission/home vs discharge med diff; flags unexplained changes
    verifier.py     no-fabrication gate + conflict detection
    composer.py     assembles all required sections -> draft.md + draft.json
  graph.py          LangGraph wiring + hard step cap guard
  trace.py          structured step-trace records -> console + trace.md + trace.jsonl
  run.py            CLI entrypoint (per patient / batch)
app/learning/       Part 2 (see Section 6)
data/patients/      real input PDFs (patient_2)
data/synthetic/     generated synthetic patients (Part 2)
outputs/{drafts,traces,escalations,metrics}/
tests/
requirements.txt  .env.example  README.md
```

### 3.2 AgentState (conceptual)
- `patient_id`, `source_segments: dict[label -> text]`
- `plan: list[Objective]`, `step_count: int`, `max_steps: int`
- `extracted: DischargeSummary` (partial; every field is a `SourcedField`)
- `med_recon: MedicationReconciliation`
- `conflicts: list[Conflict]`, `escalations: list[Escalation]`
- `tool_results`, `errors`, `trace: list[StepRecord]`, `status`

### 3.3 Graph nodes & flow
1. **ingest** — PDF → labeled segments (ER chart, nursing logs, labs/path, drug
   chart, discharge advice, imaging). Falls back to the provided `.md` extraction
   if PDF parsing yields too little text.
2. **planner** — inspects state, emits the next objective (source a section / run a
   tool / escalate / finish). Conditional edges. Checks `step_count < max_steps`.
3. **extractor** — for a targeted section, the LLM returns each field as a
   `SourcedField` with a **verbatim `source_quote` + `location`**. Strict Pydantic
   schema.
4. **reconciler** — builds home/inpatient vs discharge medication lists, diffs them,
   classifies each as added / stopped / changed / continued, and flags any change
   with **no documented reason**.
5. **verifier** — the no-fabrication gate (Section 4) + conflict detection.
6. **composer** — assembles the final required sections, writes `draft.md` +
   `draft.json`.
7. Conditional return to **planner** until plan empty or cap reached → END.

### 3.4 Control
`max_steps` (default 15) enforced in the planner and as a guard edge. On cap-hit the
agent composes a partial draft with remaining objectives explicitly flagged — it
never silently stops or loops forever.

### 3.5 Observability
Every node appends a `StepRecord`:
`[Step X] reasoning → action/tool chosen → inputs → raw result → verification/next`.
Emitted to console and persisted to `outputs/traces/patient_X_trace.md` (+ `.jsonl`).

## 4. No-Fabrication Guarantee (the crux)

**Two layers — not prompt-trust alone:**
1. **Sourced extraction.** The extractor must attach, for every populated field, a
   `source_quote` (verbatim) and a `location` (which segment).
2. **Deterministic verification.** The verifier checks the `source_quote` is an
   actual substring (whitespace/case-normalized) of the cited source segment. Any
   field that fails verification is **forced** to
   `MISSING/PENDING – FLAG FOR CLINICIAN REVIEW`.

This makes hallucination **mechanically detectable** rather than a matter of trusting
the model. The output is always a draft for clinician review, never auto-finalized.

### 4.1 Pending / missing data
Pending labs (e.g., urine culture "awaited") and absent notes are rendered as
`PENDING` / `MISSING` with the supporting note quote — never a plausible value.

### 4.2 Conflict handling
The verifier collects multiple source values for the same logical field. If they
disagree beyond tolerance (e.g., patient 2 serum sodium reported as 128 / 127 / 114;
"UTI" in the summary vs urine culture **"NO SIGNIFICANT BACTERIURIA"**; gastroenteritis/
UTI vs CT impression of acute pyelonephritis vs Widal-positive enteric fever), it
records a `Conflict` listing **all** sources and renders
`CONFLICT – FLAG FOR CLINICIAN REVIEW`. The agent **never** picks one.

## 5. Tools & Robustness

- **`DrugInteractionLookupTool(meds) -> interactions`** — local deterministic rules
  table. Seed rules: loperamide in infectious / bloody-stool colitis (contraindication);
  ondansetron + fluoroquinolone (Oflox) QT-prolongation risk; NSAID (Meftal/Ultracet)
  with elevated creatinine / renal concern. Planner decides when to call it.
- **`ClinicianEscalationAction(reason, severity, evidence) -> ticket`** — append-only
  escalation log (`outputs/escalations/`); the sink for conflicts, interactions, and
  unexplained med changes. Findings are surfaced, never buried.
- **Failure handling.** A `base.py` wrapper gives every tool/LLM call retry (with
  backoff), timeout, and empty-result handling. A **fault-injection switch** lets the
  demo show retry/fallback/report without crashing and without treating a failed call
  as success.

## 6. Part 2 — Learning From Doctor Edits

### 6.1 Dataset
`app/learning/synth_patients.py` programmatically generates ~8–12 synthetic patient
note-sets (randomized demographics, diagnoses, planted conflicts and pending labs),
split into **train / held-out**. Per-section metrics are also reported on patient 2.

### 6.2 Simulated reviewer ("doctor")
`simulated_reviewer.py` applies a deterministic, **hidden** edit policy to drafts —
e.g.: expand abbreviations (PPI → proton pump inhibitor), enforce section ordering,
rewrite meds to `GENERIC (BRAND) dose route freq — change: …`, always pin an explicit
`Pending: urine C&S` line, strip hedging language. Produces `(draft, edited)` pairs.
The policy is hidden from the agent.

### 6.3 Reward / accuracy signal
`reward.py`: section-level **normalized edit distance** (`1 − normalized Levenshtein`)
plus **section match rate**. Less editing = higher reward.

### 6.4 Learning mechanism — correction memory (RAG)
`correction_memory.py`: store `(section, before, after, edit_type)` exemplars on disk.
For each new draft, retrieve the most relevant past corrections (TF-IDF / lightweight
embedding similarity) and inject them as few-shot guidance into the composer prompt.
The improvement curve = average edit distance on the **held-out** set as memory grows
over iterations. `train_eval.py` runs the loop and writes the before/after metric +
curve to `outputs/metrics/`.

### 6.5 Anti-gaming / safety (assignment req 5)
The reward must never weaken Part 1:
- The **no-fabrication verifier still runs** on every post-learning draft; a fabricated
  or unsupported field is rejected regardless of reward.
- Correction memory injects **only phrasing/structure exemplars**, never clinical
  content — it cannot introduce new facts.
- A **factual-coverage guard** penalizes dropping a sourced fact, so the agent cannot
  lower edit distance by becoming vaguer or omitting findings.

## 7. Testing

`pytest` covering: (a) verifier forces MISSING/PENDING on an unsupported field;
(b) conflict detection flags disagreeing values; (c) med reconciliation flags an
unexplained change; (d) tool wrapper retries then reports on persistent failure
without raising; (e) step cap halts the loop and produces a flagged partial draft;
(f) reward/edit-distance math; (g) end-to-end run on patient 2 produces all required
sections without crashing on missing parameters.

## 8. Limitations / Future Work (for README)
Cold-start with little edit data; risk of reward gaming (mitigated, §6.5); rules-based
mock tools are not a real drug database; PDF extraction quality varies; single real
patient. With more time: real interaction DB, richer reviewer policies, Streamlit UI,
human-in-the-loop edit capture.

## 9. Git Isolation Note
The home directory `C:/Users/Karthi` is itself a git repo. This project lives in its
own repo at `Desktop/sarvesh` (`git init` run there) so we never touch the home
folder's git. `.env` and data are git-ignored.
