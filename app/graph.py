# app/graph.py
"""Hierarchical Supervisor architecture (LangGraph).

The graph is a classic *supervisor* pattern: a single routing brain — the
SUPERVISOR — evaluates the shared `AgentState` after every step and delegates to
the specialist sub-agent that should act next. Control always returns to the
supervisor, which re-plans (it can dynamically insert an escalation step based on
what was found) and routes again, until the plan is complete or the hard
`max_steps` cap trips.

Sub-agent teams the supervisor delegates to
------------------------------------------
1. EXTRACTION
     - `extractor`   : pulls a target section's fields, each with a verbatim
                       `source_quote` (provenance for the no-fabrication gate).

2. CLINICAL RECONCILIATION
     - `verifier`    : the no-fabrication GATE. Proves every field's quote is a
                       real substring of the source; unsupported -> forced to
                       "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW". Also flags
                       conflicting labs/diagnoses (e.g. serum sodium 128/127/114).
                       Runs BEFORE reconciliation/tools so nothing unverified can
                       reach the draft.
     - `reconciler`  : admission/inpatient vs discharge medication diff; flags
                       adds/stops/changes with no documented reason.
     - `tools`       : runs DrugInteractionLookupTool (decides when) and surfaces
                       interactions/contraindications.
     - `escalate`    : pushes conflicts, flagged med changes and interactions to
                       the clinician-escalation sink. The supervisor inserts this
                       step dynamically, only when there is something to escalate.

3. DRAFTING
     - `composer`    : compiles the required sections. Renders MISSING/CONFLICT
                       flags verbatim, never a guessed value, and labels the output
                       a DRAFT for clinician review. Terminal node.

Safety invariants preserved by this wiring:
  * The verifier gate runs before reconciliation/tools (no unverified fact leaks).
  * `max_steps` is enforced inside the supervisor's router (`route_supervisor`);
    a cap-hit still routes through the composer so a flagged PARTIAL draft is
    always written, and the terminal status is set in the node (persisted), never
    only in the edge function.
  * The supervisor itself does not consume the step budget; only sub-agent work
    counts toward `max_steps`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from langgraph.graph import END, StateGraph

from app.llm import LLMClient
from app.nodes.composer import make_composer_node
from app.nodes.extractor import make_extractor_node
from app.nodes.planner import planner_node, route_after_planner
from app.nodes.reconciler import reconciler_node
from app.nodes.tool_nodes import make_escalate_node, make_tools_node
from app.nodes.verifier import verifier_node
from app.state import AgentState
from app.tools.drug_interactions import DrugInteractionLookupTool
from app.tools.escalation import ClinicianEscalationAction

# Explicit hierarchy: which concrete sub-agent nodes make up each team. Used for
# documentation/observability; the supervisor routes to the leaf node names.
SUBAGENT_TEAMS: dict[str, tuple[str, ...]] = {
    "extraction": ("extractor",),
    "clinical_reconciliation": ("verifier", "reconciler", "tools", "escalate"),
    "drafting": ("composer",),
}


@dataclass
class AgentDeps:
    client: LLMClient
    drafts_dir: Path
    escalations_dir: Path
    correction_memory_path: Optional[Path] = field(default=None)


def supervisor_node(state: AgentState) -> AgentState:
    """The routing brain. Seeds the plan, re-plans (can insert an escalation step
    when conflicts/flags/interactions exist), and enforces the hard step cap by
    setting the terminal status. Implemented on top of the proven planner logic;
    the trace is labelled `supervisor` so the observability stream reads as a
    supervisor delegating to its sub-agents."""
    state = planner_node(state)
    if state.trace:
        state.trace[-1].node = "supervisor"
    return state


def route_supervisor(state: AgentState) -> str:
    """Conditional edge from the supervisor to the next sub-agent. Enforces the
    hard `max_steps` cap: on cap-hit it does NOT start new work — it routes to the
    composer so a flagged partial draft is still written, then ends."""
    return route_after_planner(state)


def build_graph(deps: AgentDeps):
    """Build and compile the supervisor graph. `build_supervisor_graph` is an alias."""
    sink = ClinicianEscalationAction(log_path=Path(deps.escalations_dir) / "escalations.jsonl")
    g = StateGraph(AgentState)

    # --- the routing brain ------------------------------------------------
    g.add_node("supervisor", supervisor_node)

    # --- sub-agents (delegated specialists), grouped by team --------------
    # Extraction team
    g.add_node("extractor", make_extractor_node(deps.client))
    # Clinical Reconciliation team
    g.add_node("verifier", verifier_node)
    g.add_node("reconciler", reconciler_node)
    g.add_node("tools", make_tools_node(DrugInteractionLookupTool()))
    g.add_node("escalate", make_escalate_node(sink))
    # Drafting team
    g.add_node("composer", make_composer_node(
        deps.drafts_dir, correction_memory_path=deps.correction_memory_path))

    # --- supervisor delegates, sub-agents report back ---------------------
    g.set_entry_point("supervisor")
    g.add_conditional_edges("supervisor", route_supervisor, {
        "extractor": "extractor", "verifier": "verifier", "reconciler": "reconciler",
        "tools": "tools", "escalate": "escalate", "composer": "composer",
        "finish": END,
    })
    for sub_agent in ("extractor", "verifier", "reconciler", "tools", "escalate"):
        g.add_edge(sub_agent, "supervisor")
    # Drafting is terminal: once the draft is composed, the graph ends.
    g.add_edge("composer", END)
    return g.compile()


# Backwards/forwards-compatible alias: this module IS the supervisor graph.
build_supervisor_graph = build_graph
