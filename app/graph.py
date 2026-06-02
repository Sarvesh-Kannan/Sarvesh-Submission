# app/graph.py
"""Wire the nodes into a LangGraph StateGraph. The planner is the hub: after every
worker node we return to the planner, which re-plans and routes again until the
plan is exhausted or the step cap trips."""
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


@dataclass
class AgentDeps:
    client: LLMClient
    drafts_dir: Path
    escalations_dir: Path
    correction_memory_path: Optional[Path] = field(default=None)


def build_graph(deps: AgentDeps):
    sink = ClinicianEscalationAction(log_path=Path(deps.escalations_dir) / "escalations.jsonl")
    g = StateGraph(AgentState)
    g.add_node("planner", planner_node)
    g.add_node("extractor", make_extractor_node(deps.client))
    g.add_node("reconciler", reconciler_node)
    g.add_node("tools", make_tools_node(DrugInteractionLookupTool()))
    g.add_node("verifier", verifier_node)
    g.add_node("escalate", make_escalate_node(sink))
    g.add_node("composer", make_composer_node(deps.drafts_dir,
                                              correction_memory_path=deps.correction_memory_path))

    g.set_entry_point("planner")
    g.add_conditional_edges("planner", route_after_planner, {
        "extractor": "extractor", "reconciler": "reconciler", "tools": "tools",
        "verifier": "verifier", "escalate": "escalate", "composer": "composer",
        "finish": END,
    })
    for worker in ("extractor", "reconciler", "tools", "verifier", "escalate"):
        g.add_edge(worker, "planner")
    # composer is terminal: once it runs, the graph ends.
    g.add_edge("composer", END)
    return g.compile()
