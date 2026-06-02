# app/learning/correction_memory.py
"""Structured correction memory: learns phrase-substitution rules from (draft, edited)
pairs and replays them on future drafts (a retrieval/replay post-editor). A factual-
coverage guard forbids any application that drops a safety flag, conflict/escalation
marker, or numeric value -- so reducing edit burden can never mean getting vaguer or
omitting clinical facts. This keeps the learning loop from degrading Part 1 safety."""
from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

from app.schemas import CONFLICT_FLAG, MISSING_FLAG

_WORD = re.compile(r"\S+")
_NUM = re.compile(r"\d+(?:\.\d+)?")


class CorrectionMemory:
    def __init__(self, store_path):
        self.store_path = Path(store_path)
        # rules: list of {"before": str, "after": str, "count": int}
        # exemplars: list of {"before": str, "after": str} (for retrieve / RAG view)
        self.rules: list[dict] = []
        self.exemplars: list[dict] = []
        if self.store_path.exists():
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            self.rules = data.get("rules", [])
            self.exemplars = data.get("exemplars", [])

    # ---- learning -------------------------------------------------------
    def learn_from_pair(self, draft: str, edited: str) -> None:
        self.exemplars.append({"before": draft, "after": edited})
        a = draft.split()
        b = edited.split()
        sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag in ("replace", "delete"):
                before = " ".join(a[i1:i2]).strip()
                after = " ".join(b[j1:j2]).strip()
                if before and before != after:
                    self._add_rule(before, after)
        self._save()

    def _add_rule(self, before: str, after: str) -> None:
        for r in self.rules:
            if r["before"] == before and r["after"] == after:
                r["count"] += 1
                return
        self.rules.append({"before": before, "after": after, "count": 1})

    # ---- application (post-edit) ---------------------------------------
    def apply(self, draft: str) -> str:
        candidate = draft
        # longest 'before' first so multi-word rules win over their fragments
        for r in sorted(self.rules, key=lambda r: len(r["before"]), reverse=True):
            # replacement passed as a function so backslashes in `after` (e.g. "\1")
            # are treated literally, never as regex group references.
            candidate = re.sub(rf"\b{re.escape(r['before'])}\b",
                               lambda _m, _a=r["after"]: _a, candidate)
        candidate = re.sub(r"[ \t]{2,}", " ", candidate)
        if not self._safe(draft, candidate):
            return draft                      # guard: never degrade safety/coverage
        return candidate

    def _safe(self, original: str, candidate: str) -> bool:
        """Reject edits that drop a safety flag, conflict/escalation marker, or number.

        Numbers are compared as an ORDERED sequence, not just a multiset: the
        post-editor may rephrase prose but must leave every numeric value exactly
        where it is. This blocks dropping a number AND transposing two numbers
        (e.g. swapping a sodium and a creatinine value, or reordering a BP)."""
        if candidate.count(MISSING_FLAG) < original.count(MISSING_FLAG):
            return False
        if candidate.count(CONFLICT_FLAG) < original.count(CONFLICT_FLAG):
            return False
        if _NUM.findall(original) != _NUM.findall(candidate):
            return False
        return True

    # ---- retrieval (RAG view) ------------------------------------------
    def retrieve(self, text: str, k: int = 3) -> list[dict]:
        """Return the k exemplars most similar to `text` (token Jaccard)."""
        toks = set(text.lower().split())

        def sim(ex):
            other = set(ex["before"].lower().split())
            if not other:
                return 0.0
            return len(toks & other) / len(toks | other)

        return sorted(self.exemplars, key=sim, reverse=True)[:k]

    # ---- persistence ----------------------------------------------------
    def _save(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(
            json.dumps({"rules": self.rules, "exemplars": self.exemplars}, indent=2),
            encoding="utf-8")
