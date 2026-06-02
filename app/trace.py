# app/trace.py
"""Human-readable + machine-readable step traces. Required format per step:
reasoning -> action/tool -> inputs -> result -> next decision."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from app.schemas import StepRecord


def format_step(rec: StepRecord) -> str:
    return (
        f"[Step {rec.step}] ({rec.node})\n"
        f"  reasoning : {rec.reasoning}\n"
        f"  -> action : {rec.action}\n"
        f"  -> inputs : {rec.inputs}\n"
        f"  -> result : {rec.result}\n"
        f"  -> next   : {rec.next_plan}\n"
    )


def write_trace(records: Iterable[StepRecord], md_path, jsonl_path) -> None:
    records = list(records)
    md_path = Path(md_path)
    jsonl_path = Path(jsonl_path)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(format_step(r) for r in records), encoding="utf-8")
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r.model_dump()) + "\n")
