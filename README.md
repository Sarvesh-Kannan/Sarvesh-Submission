# Discharge Summary Agent (Part 1)

An agentic AI system that reads a patient's messy, multi-section source notes and produces a structured discharge summary draft for clinician review. The core design principle is **no fabrication**: every clinical field extracted carries a verbatim source quote that is mechanically proven to exist in the source text before it is included in the draft. Fields that cannot be verified are explicitly flagged `MISSING/PENDING - FLAG FOR CLINICIAN REVIEW` rather than invented, guessed, or silently omitted.

---

## Agent Loop Design

The agent is a **LangGraph `StateGraph`** operating over a Pydantic `AgentState`. A central **planner node** acts as a hub: on first entry it seeds a default plan of 11 worker objectives; on every subsequent re-entry it reads the current plan and routes to the appropriate worker node. This re-planning pattern means the planner always has full context when deciding what to do next.

**Default plan (11 worker objectives, in order):**

1. Extract: demographics, admission/discharge dates
2. Extract: diagnoses
3. Extract: hospital course, procedures, discharge condition
4. Extract: allergies
5. Extract: follow-up and pending results
6. Extract: admission and discharge medication lists
7. Reconcile: compute admission → discharge medication diff
8. Run tool: drug interaction lookup
9. Verify: substring no-fabrication gate + conflict detection
10. Escalate: push conflicts, interactions, and unexplained med changes to clinician sink
11. Compose: assemble all sections into `draft.md` and `draft.json`

A **hard step cap** (default 15) counts only worker actions (extractor, reconciler, tools, verifier, escalate, composer — not planner routing passes). If the cap is reached before COMPOSE, status is set to `STOPPED_STEP_CAP`; with the default plan of 11 objectives the run reliably completes (`COMPLETED`) with 4 steps to spare.

---

## No-Fabrication Guarantee

Every extracted field is a `SourcedField` carrying `value`, `source_quote`, and `location`. After extraction the **deterministic substring verifier** (`app/nodes/verifier.py`) checks that `source_quote` is a real case-insensitive substring of the cited source segment. Any field that fails this check — including fields where the LLM hallucinated a quote — is forced to `MISSING/PENDING - FLAG FOR CLINICIAN REVIEW`. The verifier never invents replacement text.

The same guarantee applies to medications: each `MedicationEntry` carries a `source_quote`; the verifier drops any medication whose quote cannot be found in the source text (it is not added to the draft).

**Offline / no-key mode** is the strongest proof: when no `ANTHROPIC_API_KEY` is set, the mock backend is used with a pass-through handler that returns no fields. The full agent still runs to completion, and every section is flagged `MISSING/PENDING - FLAG FOR CLINICIAN REVIEW`. The draft is never empty — it is a fully structured, fully-flagged document ready for a clinician to fill in. Running `python -m app.run --patient patient_2` without a key demonstrates this.

---

## Conflict Detection

The verifier scans all source segments for the same logical value appearing with different readings across notes, and records a `Conflict` object listing **all sources** without picking a winner. The conflict is shown verbatim in the draft under a dedicated "Conflicts" section and escalated to the clinician sink.

**Example — patient_2 serum sodium:**
- `128.00 mmol/L` in the Diagnostic Laboratory & Imaging Investigations section
- `127.00 mmol/L` in the Routine Biochemistry & ABG section
- `114 mmol/L` in the same Routine Biochemistry & ABG section

All three readings are surfaced with their source locations. The draft reads:
> `128.00 ("sodium flagged critically low at 128.00" @ Diagnostic Laboratory & Imaging Investigations); 127.00 (...); 114 (...) — Serum sodium differs across notes; do not reconcile automatically.`

Similarly, a UTI diagnosis in one section vs "NO SIGNIFICANT BACTERIURIA" in the microbiology culture is the kind of conflict the system is designed to surface.

---

## Medication Reconciliation

The extractor asks the LLM for two separate lists: `admission_medications` (home meds and inpatient drug chart) and `discharge_medications` (discharge prescription). The reconciler (`app/nodes/reconciler.py`) computes the diff:

- **ADDED** at discharge: not on admission list
- **STOPPED**: on admission list but not at discharge
- **CHANGED**: present on both but dose/frequency changed
- **CONTINUED**: unchanged

Any ADDED, STOPPED, or CHANGED medication **without a documented reason** is flagged (`flagged=True`) and escalated to the clinician. Reason-parsing from free text is not attempted (conservative flagging is the correct approach; see Limitations).

---

## Tools and When They Are Called

The planner includes a `RUN_TOOL` objective in the default plan, scheduled after medication extraction and before verification. Two tools are implemented:

**`DrugInteractionLookupTool`** (`app/tools/drug_interactions.py`) — deterministic, offline, rules-based:
- Loperamide (antimotility) in infectious colitis / bloody stool context → HIGH severity (toxic megacolon risk)
- Ondansetron + fluoroquinolone (ofloxacin) → MEDIUM severity (additive QT prolongation)
- NSAID (mefenamic acid) with documented renal concern / elevated creatinine → MEDIUM severity (nephrotoxicity risk)

Brand/messy name aliases (Oflox, Emeset, Zedott, Meromac, etc.) are normalized before rule matching.

**`ClinicianEscalationAction`** (`app/tools/escalation.py`) — append-only escalation sink. The escalate node pushes each conflict, interaction finding, and unexplained med change here. Results are written to `outputs/escalations/escalations.jsonl`.

---

## Failure Handling

All external and tool calls go through **`call_with_resilience`** (`app/tools/base.py`), which provides:
- **Retry** with configurable attempts (default 3) and exponential backoff
- **Timeout** detection (cooperative; SDK-level timeout is also set on the Anthropic call)
- **Empty-result detection**: a `None` or empty response is treated as a failure, not success
- **Fault injection**: pass `--fault-injection` on the CLI to force all tool calls to fail, demonstrating the recovery path

The `--fault-injection` flag is useful for verifying that the agent reports tool failures in the trace and escalations without crashing or pretending the call succeeded.

The Anthropic SDK call includes a 60-second SDK-level timeout (`anthropic.Anthropic(timeout=60.0)`) so hung network calls are actually interrupted, not just post-hoc detected.

---

## Observability

Every agent step produces a `StepRecord` appended to `state.trace`:

```
[Step N] (node_name)
  reasoning : <why this action was chosen>
  -> action : <action type>
  -> inputs : <what was passed in>
  -> result : <what happened>
  -> next   : <what the planner will do next>
```

After the run, traces are written to:
- `outputs/traces/<patient_id>_trace.md` — human-readable
- `outputs/traces/<patient_id>_trace.jsonl` — machine-readable (one JSON object per line)

---

## Setup and Run

**Requirements:** Python 3.13, Windows (or any OS with a `.venv`). The venv is at `.venv/` in the project root.

```bash
# Create and activate virtual environment (Windows)
python -m venv .venv
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure (optional — agent runs offline without a key)
copy .env.example .env
# Edit .env and add ANTHROPIC_API_KEY=<your-key> for real extraction
```

**Environment variables (`.env`):**
```
ANTHROPIC_API_KEY=        # optional; if absent, runs in offline/mock mode
LLM_BACKEND=              # "anthropic" or "mock"; auto-detected if blank
ANTHROPIC_MODEL=claude-sonnet-4-6
```

**Run on a single patient:**
```bash
python -m app.run --patient patient_2
```

**Run on all patients under `data/patients/`:**
```bash
python -m app.run --all
```

**Fault-injection demo (forces tool failures):**
```bash
python -m app.run --patient patient_2 --fault-injection
```

**Outputs** (git-ignored):
- `outputs/drafts/<patient_id>_draft.md` — structured Markdown discharge summary
- `outputs/drafts/<patient_id>_draft.json` — machine-readable summary
- `outputs/traces/<patient_id>_trace.md` — human-readable step trace
- `outputs/traces/<patient_id>_trace.jsonl` — JSONL step trace
- `outputs/escalations/escalations.jsonl` — all escalations raised

**Run tests:**
```bash
python -m pytest -q
```
Expected: 58+ tests, all passing.

---

## Limitations and Future Work

- **Rules-based mock tools**: `DrugInteractionLookupTool` uses a small hardcoded rules table. A production version would call a real drug database API.
- **Offline mode extracts nothing**: when no API key is set, the entire draft is `MISSING/PENDING`. This is intentional (no fabrication), but means the agent needs a key to produce useful clinical content.
- **Single real patient**: only `data/patients/patient_2/` is included. A synthetic patient corpus is planned for Part 2.
- **Conflict detection covers serum sodium**: the verifier detects conflicting sodium readings across segments using a regex. The pattern is extensible to other numeric lab values, but is not yet generalized.
- **Reasons not parsed from free text**: all ADDED/STOPPED/CHANGED medications without a parsed reason are flagged. Parsing documented reasons from free clinical text is future work (conservative flagging is safer than silent acceptance).
- **No UTI vs culture conflict detector yet**: the verifier currently only detects numeric conflicts (sodium). Text-level diagnosis conflicts (e.g. "UTI" vs "NO SIGNIFICANT BACTERIURIA" in culture results) are visible in the raw notes but not yet automatically surfaced as structured conflicts.

---

## Part 2 (Planned)

Part 2 will implement a **learning-from-edits loop**: a simulated reviewer edits the draft, the agent measures edit distance (reward signal), stores corrections in a RAG correction memory, and applies them to future patients — with an anti-gaming guard to prevent reward hacking. See `docs/superpowers/plans/` for the upcoming Part 2 plan.
