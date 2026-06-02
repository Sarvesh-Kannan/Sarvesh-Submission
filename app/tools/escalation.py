# app/tools/escalation.py
"""Append-only escalation sink. This is the 'flag for clinician review' action —
the single place conflicts, interactions, and unexplained med changes are surfaced
so they are never buried."""
from __future__ import annotations

import json
from pathlib import Path

from app.schemas import Escalation


class ClinicianEscalationAction:
    name = "clinician_escalation"

    def __init__(self, log_path):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._count = 0

    def raise_escalation(self, esc: Escalation) -> dict:
        ticket = esc.model_dump()
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(ticket) + "\n")
        self._count += 1
        return ticket

    def count(self) -> int:
        return self._count
