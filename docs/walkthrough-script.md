# Codebase Walkthrough Script (~3 minutes)

Spoken script for explaining the important Python files and the data flow.
Open each file in the order shown as you narrate (~450 words at speaking pace).

---

**[Start here — `app/schemas.py`]**

"Let me walk the codebase in the order the data flows. I start with `schemas.py`,
because it defines our vocabulary. The key type is `SourcedField` — every clinical
value is stored with four things: the value, a **verbatim source quote**, its
location, and a status of SOURCED, MISSING, or CONFLICT. That provenance is what
makes 'no fabrication' enforceable. There's also `MedicationEntry`, `Conflict`,
`Escalation`, and `DischargeSummary`, which holds all the required output sections.

**[`app/state.py`]**

Next, `state.py` defines `AgentState` — the shared memory that LangGraph passes
between nodes: the plan, a step counter with a hard cap, the source text segments,
and the running trace.

**[`app/graph.py`]**

`graph.py` is the map. It's a **supervisor architecture**: one `supervisor` node
routes to sub-agents — extractor, verifier, reconciler, tools, escalate, composer —
and control returns to the supervisor each turn until the plan is done or the step
cap trips.

**[`app/nodes/planner.py`]**

`planner.py` is the supervisor's brain. It seeds the plan, enforces `max_steps`, and
**dynamically inserts an escalation step only when something needs escalating**.

**[`app/nodes/extractor.py`]**

`extractor.py` asks the LLM to pull each section's fields — but every field must come
back with a **verbatim quote** from the source.

**[`app/nodes/verifier.py` — the heart]**

This file is the core guardrail. `quote_supported` checks that the LLM's quote is
actually a substring of the source text. If it isn't, the field is forced to
**MISSING — flag for clinician review**. So hallucination is *mechanically* caught,
not just discouraged. It also runs the conflict detectors — for example, UTI
diagnosed versus a negative urine culture, or three different sodium values.

**[`reconciler.py` + `tools/`]**

`reconciler.py` diffs admission versus discharge medications and flags undocumented
changes. `tools/drug_interactions.py` is a mock interaction checker, and
`escalation.py` is the append-only sink where flags are surfaced — wrapped by
`tools/base.py`, which gives retries and failure handling.

**[`composer.py`]**

`composer.py` assembles everything into the draft, rendering MISSING and CONFLICT
flags and labelling it a DRAFT.

**[Ingestion + API]**

Briefly: `vision_ingest.py` and `llm.py` turn scanned PDFs into text via Gemini
vision, and `api/service.py` streams the live trace to the UI over server-sent events.

**[Data interpretation]**

So the data journey is: raw PDF → text segments → extracted `SourcedField`s with
quotes → the verifier proves or drops each one → assembled into the
`DischargeSummary` JSON and a Markdown draft, with a full step trace. Every field you
see is traceable back to a real line in the chart — and anything unprovable is
flagged, never guessed."

---

## File order at a glance

`schemas.py` → `state.py` → `graph.py` → `nodes/planner.py` → `nodes/extractor.py` →
**`nodes/verifier.py`** → `nodes/reconciler.py` → `tools/drug_interactions.py` +
`tools/escalation.py` + `tools/base.py` → `nodes/composer.py` → `vision_ingest.py` +
`llm.py` → `api/service.py` + `api/main.py` → `learning/` (Part 2).
