# app/run.py
"""CLI entrypoint. Runs the agent on one patient or all patients under data/patients,
writing the draft, JSON, and step trace to outputs/."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

from app.graph import AgentDeps, build_graph
from app.ingest import extract_segments
from app.llm import LLMClient
from app.state import AgentState
from app.trace import write_trace

DATA_DIR = Path("data/patients")
OUT_DIR = Path("outputs")


def run_patient(patient_dir, out_dir, client: Optional[LLMClient] = None,
                max_steps: int = 15, fault_injection: bool = False,
                correction_memory_path: Optional[Path] = None,
                no_vision: bool = False, max_pages: Optional[int] = None) -> str:
    patient_dir = Path(patient_dir)
    out_dir = Path(out_dir)
    client = client or LLMClient()
    if client.backend == "mock" and not client.has_mock("extract"):
        client.register_mock("extract", lambda prompt: {})
        print("[warn] No LLM configured (no GEMINI_API_KEY/ANTHROPIC_API_KEY). Running "
              "with NO extraction - all clinical fields will be flagged MISSING (no "
              "fabrication). Set GEMINI_API_KEY in .env for real extraction.")
    else:
        print(f"[info] LLM backend: {client.backend} ({client.model})")
    segments = extract_segments(patient_dir, client=client,
                                use_vision=not no_vision, max_pages=max_pages)
    if not segments:
        print(f"[warn] no readable source for {patient_dir.name}; nothing to extract")
    deps = AgentDeps(client=client, drafts_dir=out_dir / "drafts",
                     escalations_dir=out_dir / "escalations",
                     correction_memory_path=correction_memory_path)
    graph = build_graph(deps)
    state = AgentState(patient_id=patient_dir.name, source_segments=segments,
                       max_steps=max_steps, fault_injection=fault_injection)
    final = AgentState.model_validate(graph.invoke(state, config={"recursion_limit": 50}))
    write_trace(final.trace, out_dir / "traces" / f"{patient_dir.name}_trace.md",
                out_dir / "traces" / f"{patient_dir.name}_trace.jsonl")
    print(f"[{patient_dir.name}] status={final.status} steps={final.step_count} "
          f"conflicts={len(final.summary.conflicts)} escalations={len(final.summary.escalations)}")
    return final.status


def main():
    ap = argparse.ArgumentParser(description="Discharge Summary Agent")
    ap.add_argument("--patient", help="patient folder name under data/patients")
    ap.add_argument("--all", action="store_true", help="run all patients")
    ap.add_argument("--max-steps", type=int, default=15)
    ap.add_argument("--fault-injection", action="store_true",
                    help="force tool failures to demonstrate recovery")
    ap.add_argument("--correction-memory", metavar="PATH", default=None,
                    help="path to a CorrectionMemory JSON file; if given and the file "
                         "exists, a post-edited *_draft.improved.md is written alongside "
                         "the raw draft (raw draft is never overwritten)")
    ap.add_argument("--no-vision", action="store_true",
                    help="disable Claude-vision PDF reading (use markdown/pdfplumber)")
    ap.add_argument("--max-pages", type=int, default=None,
                    help="cap the number of PDF pages sent to vision (cost control)")
    args = ap.parse_args()

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    cm_path = Path(args.correction_memory) if args.correction_memory else None
    if args.all:
        for pdir in sorted(p for p in DATA_DIR.iterdir() if p.is_dir()):
            run_patient(pdir, OUT_DIR, max_steps=args.max_steps,
                        fault_injection=args.fault_injection,
                        correction_memory_path=cm_path,
                        no_vision=args.no_vision, max_pages=args.max_pages)
    elif args.patient:
        run_patient(DATA_DIR / args.patient, OUT_DIR, max_steps=args.max_steps,
                    fault_injection=args.fault_injection,
                    correction_memory_path=cm_path,
                    no_vision=args.no_vision, max_pages=args.max_pages)
    else:
        ap.error("provide --patient NAME or --all")


if __name__ == "__main__":
    main()
