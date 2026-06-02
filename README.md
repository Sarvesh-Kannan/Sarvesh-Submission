# Discharge Summary Agent (Part 1)

An agentic AI system that reads a patient's messy, multi-section source notes and produces a structured discharge summary draft for clinician review. The core design principle is **no fabrication**: every clinical field extracted carries a verbatim source quote that is mechanically proven to exist in the source text before it is included in the draft. Fields that cannot be verified are explicitly flagged `MISSING/PENDING - FLAG FOR CLINICIAN REVIEW` rather than invented, guessed, or silently omitted.

---

## Agent Loop Design

The agent is a **LangGraph `StateGraph`** operating over a Pydantic `AgentState`. A central **planner node** acts as a hub: on first entry it seeds a default plan; on every subsequent re-entry it re-reads state and routes to the next worker — and it **dynamically re-plans** based on what it has read (see below). The planner always has full context when deciding what to do next.

**Seeded plan (10 objectives, in order):**

1. Extract: demographics, admission/discharge dates
2. Extract: diagnoses
3. Extract: hospital course, procedures, discharge condition
4. Extract: allergies
5. Extract: follow-up and pending results
6. Extract: admission and discharge medication lists
7. **Verify**: substring no-fabrication gate + conflict detection
8. Reconcile: compute admission → discharge medication diff (on *verified* meds)
9. Run tool: drug interaction lookup (the node *decides* whether to call it)
10. Compose: assemble all sections into `draft.md` and `draft.json`

**Why VERIFY is before RECONCILE/RUN_TOOL:** verification drops any medication whose source quote can't be proven, so reconciliation and the interaction tool only ever operate on verified meds. This ordering is load-bearing for the no-fabrication guarantee — a hallucinated drug can never reach the reconciliation or escalation sections of the clinician-facing draft.

**Dynamic re-planning (ESCALATE):** the plan does **not** seed an escalation step. Instead, after verification/reconciliation/tool use, the planner inserts an `ESCALATE` objective immediately before `COMPOSE` **only if** there is something to escalate (a detected conflict, a flagged medication change, or an interaction finding). If there is nothing to escalate, the step is skipped. This is genuine state-driven re-planning: the agent adds work because of what it found in the notes.

A **hard step cap** (default 15) counts worker actions (extractor, reconciler, tools, verifier, escalate, composer — not planner routing passes). On a normal patient_2 run the agent completes (`COMPLETED`) in 11 steps (10 seeded + 1 dynamically-inserted ESCALATE). **If the cap is hit, the agent does not silently stop:** the planner sets status `STOPPED_STEP_CAP` and routes through the composer so a **partial draft is always written**, with an explicit `INCOMPLETE — step cap reached` section listing the objectives that did not run. An explicit `recursion_limit` is set on graph execution so the loop can never crash.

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

**Example — patient_2 diagnosis vs microbiology:** a `URINARY TRACT INFECTION` diagnosis in Section 1 vs `NO SIGNIFICANT BACTERIURIA` in the final urine culture is detected as a `uti_vs_urine_culture` conflict and escalated. On the real patient_2 run the agent surfaces **two** conflicts (serum sodium and UTI-vs-culture), neither of which it tries to resolve on its own.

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

The plan includes a `RUN_TOOL` objective scheduled after verification (so it only sees verified meds). The tool node **decides whether to call**: if there are no discharge medications it skips the lookup and records that decision in the trace (`DECIDE:skip drug_interaction_lookup`); otherwise it calls the tool. Two tools are implemented:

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
Expected: 66 tests, all passing.

---

## Limitations and Future Work

- **Rules-based mock tools**: `DrugInteractionLookupTool` uses a small hardcoded rules table. A production version would call a real drug database API.
- **Offline mode extracts nothing**: when no API key is set, the entire draft is `MISSING/PENDING`. This is intentional (no fabrication), but means the agent needs a key to produce useful clinical content.
- **Single real patient**: only `data/patients/patient_2/` is included. A synthetic patient corpus is planned for Part 2.
- **Conflict detectors are pattern-specific**: two detectors are implemented — conflicting serum-sodium readings (numeric) and UTI-diagnosis-vs-negative-urine-culture (text). They are deterministic and run even offline, but each new *type* of conflict needs its own detector; there is no general-purpose conflict reasoner.
- **Reasons not parsed from free text**: all ADDED/STOPPED/CHANGED medications without a parsed reason are flagged. Parsing documented reasons from free clinical text is future work (conservative flagging is safer than silent acceptance), which is why expected stops like inpatient IV antibiotics also flag.
- **Shallow LLM-driven re-planning**: the planner re-plans on one concrete axis (inserting ESCALATE when findings exist) and enforces ordering/cap, but it does not yet, e.g., decide to re-extract a section the LLM returned empty. The loop structure supports adding such behaviors.

---

---

## Part 2 — Learning From Doctor Edits

Part 2 implements a measurable **learning-from-edits loop** that reduces clinician edit burden over time without weakening Part 1's no-fabrication guarantees. All code lives under `app/learning/` and `tests/learning/`.

---

### Reward Design

The reward is defined in `app/learning/reward.py` as:

```
edit_burden(draft, edited) = normalized_edit_distance(draft, edited)
    where normalized_edit_distance = levenshtein(a, b) / max(len(a), len(b))
```

`edit_burden` is the section-level average of this quantity: each `## Section` header is used to split the draft, per-section normalized edit distances are computed, and the mean is returned. Less editing required by the clinician → lower burden → higher reward (`draft_reward = 1 − edit_burden`).

---

### Simulated Reviewer

`app/learning/simulated_reviewer.py` implements a hidden, deterministic, idempotent edit policy. It applies:

- **Abbreviation expansion**: `PPI` → `proton pump inhibitor`, `IV` → `intravenous`, `NPO` → `nil per os`, `prn` → `as needed`, `bid` → `twice daily`, `tid` → `three times daily`, etc.
- **Hedging removal**: phrases like `likely`, `possibly`, `probably`, `appears to be` are removed from prose.

The policy is consistent (same input → same output) and applied token by token, so the patterns it introduces are fully learnable by the correction memory.

---

### Learning Mechanism

`app/learning/correction_memory.py` implements a **Correction Memory** — a retrieval-replay post-editor:

1. **Learning** (`learn_from_pair`): given a `(draft, edited)` pair, a `difflib.SequenceMatcher` diff identifies `replace`/`delete` operations at the word level. Each distinct `before → after` substitution is recorded as a rule with a hit count.
2. **Application** (`apply`): rules are applied to a new draft (longest rule first, so multi-word rules win over their fragments). A `re.sub` call with a lambda replacement prevents backslash-in-`after` from being misread as a regex group reference.
3. **Retrieval** (`retrieve`): for RAG-style exemplar lookup, returns the `k` stored `(before, edited)` pairs most similar to the query text by token Jaccard similarity.

---

### Factual-Coverage Guard (Anti-Gaming / Safety)

The `apply` method applies a guard before returning any post-edited text. The guard rejects the candidate if:

- Any `MISSING/PENDING - FLAG FOR CLINICIAN REVIEW` flag present in the original is dropped in the candidate.
- Any `CONFLICT - FLAG FOR CLINICIAN REVIEW` flag present in the original is dropped in the candidate.
- The **ordered sequence** of numeric values differs between original and candidate (blocks both dropping a number and transposing two numbers, e.g. swapping a sodium and a creatinine value).

If the guard fires, `apply` returns the original draft unchanged. This is proven by three dedicated tests:

- `test_guard_blocks_dropping_a_number`
- `test_guard_blocks_dropping_a_flag`
- `test_guard_blocks_transposing_two_numbers`

The reward can therefore never weaken Part 1: the post-editor only rephrases style, never introduces or removes clinical facts. The Part 1 no-fabrication verifier still runs on any real draft; the post-editor is an additive layer on top of it.

---

### Measured Result (Seed 3, 8 train / 4 held-out)

```
Edit burden (avg normalized edit distance on held-out):
  before (no learning): 0.2432
  after  (all 8 train): 0.0000
  improvement: 100.0%   safety flags preserved: True
  curve (k -> burden):
    k= 0 0.2432 #######################################
    k= 1 0.0679 ###########
    k= 2 0.0073 #
    k= 3 0.0073 #
    k= 4 0.0073 #
    k= 5 0.0000 
    k= 6 0.0000 
    k= 7 0.0000 
    k= 8 0.0000
```

The train/held-out split is **8 training patients / 4 held-out patients** (disjoint — the pool is `generate_drafts(12, seed=3)`, the first 8 are training, the last 4 are evaluation). The held-out set never appears in training; the burden reduction is measured on genuinely unseen drafts.

Results are consistent across seeds: seed 11 shows 26.64% → 0.0% and seed 42 shows 25.78% → 0.0%, both with `safety flags preserved: True`.

---

### Honest Framing — What This Is and Is Not

**This is deterministic rule recovery against a known finite policy, not statistical ML generalization.**

The simulated reviewer is a small, fixed, deterministic rule set (a few abbreviation expansions and hedging-removal patterns). The correction memory, after seeing enough training examples, recovers exactly those rules and replays them perfectly. The burden falling to 0 and the improvement reaching ~100% reflects that the finite policy is fully recovered — not that the system has learned to generalize across a real, noisy clinician population.

A real clinician would be:
- Noisier (inconsistent between sessions)
- Context-dependent (same phrase edited differently in different clinical contexts)
- Making edits at the level of clinical reasoning, not just style phrases

This demonstration cleanly proves the correction-memory principle — accumulate edits, recover rules, replay on unseen drafts with a safety guard — but the numbers (100% improvement, burden → 0) are an artifact of the finite, deterministic reviewer, not evidence of general clinical generalization.

---

### Limitations

- **Cold-start**: with few training pairs the memory has sparse coverage. The curve shows most benefit is realized within 4–5 examples for this reviewer, but a real clinical setting would need many more diverse examples.
- **Synthetic reviewer is far simpler than a real clinician**: a real clinician is noisier, context-dependent, and makes substantive clinical edits that substitution-level rules cannot capture.
- **Substitution-level learning cannot capture clinical reasoning**: the memory learns surface phrase patterns, not why a clinician changed something. It cannot learn "add a warning if creatinine is elevated" — only "change 'IV' to 'intravenous'".
- **Guard protects flags and numbers, not arbitrary prose facts**: the safety guard blocks dropping flags and reordering numbers, but it does not track every prose clinical fact. A sufficiently adversarial rule could rephrase prose in a clinically misleading way without triggering the guard.
- **Reward must stay coupled to no-fabrication verifier**: if the reward signal is decoupled from factual coverage checks, it could be gamed by an optimizer that removes hedging in a clinically unsafe way.

---

### How to Run

**Run the train/eval experiment:**
```bash
python -m app.learning.train_eval --n-train 8 --n-holdout 4 --seed 3
```

Results are written to `outputs/metrics/summary.json` and `outputs/metrics/curve.csv`.

**Use the learned post-editor in the real composer:**
```bash
# First, build a correction memory by training on patient pairs (see train_eval).
# Then pass the path when running the agent:
python -m app.run --patient patient_2 --correction-memory path/to/memory.json
```

When `--correction-memory` points to an existing file, the composer writes both:
- `outputs/drafts/<patient_id>_draft.md` — raw draft (never overwritten)
- `outputs/drafts/<patient_id>_draft.improved.md` — post-edited draft with learned corrections applied (safety-guarded)

If the path does not exist or the flag is omitted, only the raw draft is written — existing behaviour is fully preserved.
