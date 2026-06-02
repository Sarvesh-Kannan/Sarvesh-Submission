# Discharge Summary Agent — Part 2 Implementation Plan (Learning From Doctor Edits)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Build a measurable learning loop that reduces clinician edit burden over time, without weakening Part 1's no-fabrication safety guarantees.

**Architecture:** A deterministic, offline pipeline: (1) a synthetic-draft generator produces agent-style discharge drafts with learnable style noise (abbreviations, hedging); (2) a *hidden* deterministic Simulated Reviewer applies a consistent edit policy to produce `(draft, edited)` pairs; (3) a reward module scores edit burden via normalized edit distance + section match rate; (4) a Correction Memory learns phrase-substitution rules from accumulated pairs and replays them on new drafts as a post-editor, gated by a factual-coverage guard that forbids dropping any flag, conflict, escalation, or numeric value; (5) a train/eval harness reports a before/after metric and an improvement curve over iterations on a held-out set.

**Why offline/deterministic:** the metric must be reproducible at zero API cost and must isolate the *learning* signal. Synthetic drafts stand in for the Part 1 composer's output (same `## Section` markdown format); the same Correction Memory post-editor can be hooked onto real Part 1 drafts when an Anthropic key is present (optional integration in the final task).

**Tech Stack:** Python 3.13, stdlib `difflib`/`re` (no new heavy deps), pytest. Reuses `app.ingest.segment_text` and Part 1's flag constants.

---

## Conventions
- All modules under `app/learning/`. Tests under `tests/learning/`.
- Run tests: `.venv/Scripts/python.exe -m pytest -q` from repo root.
- Reuse `app.schemas.MISSING_FLAG`, `CONFLICT_FLAG`, and `app.ingest.segment_text`.
- Commit after each task with the message in its final step.

## File Structure (locked)

| File | Responsibility |
|---|---|
| `app/learning/__init__.py` | empty package marker |
| `app/learning/reward.py` | `levenshtein`, `normalized_edit_distance`, `split_sections`, `section_match_rate`, `edit_burden`, `draft_reward` |
| `app/learning/simulated_reviewer.py` | `SimulatedReviewer` — hidden deterministic edit policy (`edit(md)->md`) |
| `app/learning/synth_patients.py` | `generate_drafts(n, seed)` — synthetic agent-style drafts with learnable style noise |
| `app/learning/correction_memory.py` | `CorrectionMemory` — learn substitution rules from pairs, `apply` (post-edit) with factual-coverage guard, `retrieve` |
| `app/learning/train_eval.py` | `run_experiment(...)` — train/eval loop, before/after + improvement curve; CLI `python -m app.learning.train_eval` |
| `tests/learning/*` | one test module per source module |

---

## Task 1: Reward / edit-distance metrics

**Files:** Create `app/learning/__init__.py` (empty), `app/learning/reward.py`. Test: `tests/learning/test_reward.py` (+ create `tests/learning/__init__.py`).

- [ ] **Step 1: Write the failing test**

```python
# tests/learning/test_reward.py
from app.learning.reward import (levenshtein, normalized_edit_distance,
                                  split_sections, section_match_rate,
                                  edit_burden, draft_reward)


def test_levenshtein_basic():
    assert levenshtein("kitten", "sitting") == 3
    assert levenshtein("", "") == 0
    assert levenshtein("abc", "abc") == 0


def test_normalized_edit_distance_bounds():
    assert normalized_edit_distance("abc", "abc") == 0.0
    assert normalized_edit_distance("", "") == 0.0
    d = normalized_edit_distance("abc", "xyz")
    assert d == 1.0


def test_split_sections_uses_headers():
    md = "## A\nfoo\n## B\nbar\n"
    secs = split_sections(md)
    assert secs["A"] == "foo"
    assert secs["B"] == "bar"


def test_section_match_rate_counts_unchanged_sections():
    a = {"A": "x", "B": "y", "C": "z"}
    b = {"A": "x", "B": "Y CHANGED", "C": "z"}
    assert section_match_rate(a, b) == 2 / 3


def test_edit_burden_zero_for_identical():
    md = "## A\nfoo\n"
    assert edit_burden(md, md) == 0.0


def test_draft_reward_is_one_minus_burden():
    md = "## A\nfoo\n"
    assert draft_reward(md, md) == 1.0
```

- [ ] **Step 2:** Run → FAIL (module missing).

- [ ] **Step 3: Write `app/learning/reward.py`**

```python
# app/learning/reward.py
"""Edit-burden metrics. The reward signal is derived from how much a clinician
must edit a draft: less editing => higher reward. We measure normalized
Levenshtein distance (character level) and section-level match rate."""
from __future__ import annotations

from app.ingest import segment_text


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def normalized_edit_distance(a: str, b: str) -> float:
    """0.0 (identical) .. 1.0 (completely different)."""
    if not a and not b:
        return 0.0
    return levenshtein(a, b) / max(len(a), len(b))


def split_sections(md: str) -> dict[str, str]:
    """Split a draft into {section_heading: body}. Reuses Part 1's segmenter."""
    return segment_text(md)


def section_match_rate(draft_sections: dict[str, str],
                       edited_sections: dict[str, str]) -> float:
    """Fraction of draft sections the reviewer left byte-for-byte unchanged."""
    if not draft_sections:
        return 1.0
    unchanged = sum(1 for k, v in draft_sections.items()
                    if edited_sections.get(k) == v)
    return unchanged / len(draft_sections)


def edit_burden(draft_md: str, edited_md: str) -> float:
    """Normalized edit distance between the submitted draft and the edited draft."""
    return normalized_edit_distance(draft_md, edited_md)


def draft_reward(draft_md: str, edited_md: str) -> float:
    """Higher is better: 1.0 means the reviewer changed nothing."""
    return 1.0 - edit_burden(draft_md, edited_md)
```

- [ ] **Step 4:** Run → PASS (6 passed). **Step 5: Commit**
```bash
git add app/learning/__init__.py app/learning/reward.py tests/learning/
git commit -m "feat(part2): edit-burden reward metrics (levenshtein, section match rate)"
```

---

## Task 2: Simulated Reviewer (hidden deterministic policy)

**Files:** Create `app/learning/simulated_reviewer.py`. Test: `tests/learning/test_simulated_reviewer.py`.

- [ ] **Step 1: Write the failing test**

```python
# tests/learning/test_simulated_reviewer.py
from app.learning.simulated_reviewer import SimulatedReviewer


def test_expands_abbreviations():
    r = SimulatedReviewer()
    out = r.edit("Patient on PPI and IV fluids.")
    assert "proton pump inhibitor" in out
    assert "intravenous" in out
    assert "PPI" not in out


def test_removes_hedging():
    r = SimulatedReviewer()
    out = r.edit("This is likely sepsis and possibly pneumonia.")
    assert "likely" not in out
    assert "possibly" not in out


def test_is_deterministic_and_idempotent():
    r = SimulatedReviewer()
    src = "Give IV PPI SOS. Likely improving."
    once = r.edit(src)
    assert r.edit(src) == once          # deterministic
    assert r.edit(once) == once          # idempotent: editing an edited draft is a no-op


def test_does_not_touch_numbers_or_flags():
    r = SimulatedReviewer()
    src = "Sodium 128 mmol/L. MISSING/PENDING - FLAG FOR CLINICIAN REVIEW"
    out = r.edit(src)
    assert "128" in out
    assert "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW" in out
```

- [ ] **Step 2:** Run → FAIL.

- [ ] **Step 3: Write `app/learning/simulated_reviewer.py`**

```python
# app/learning/simulated_reviewer.py
"""A stand-in clinician with a fixed, deterministic editing policy that is HIDDEN
from the agent. It expands a known set of abbreviations and removes hedging words.
The policy is consistent (so it is learnable) and idempotent (editing an already-
edited draft changes nothing). It never alters numbers or safety flags."""
from __future__ import annotations

import re

# Ordered so multi-word/longer keys are handled before substrings if any overlap.
_ABBREVIATIONS = {
    "PPI": "proton pump inhibitor",
    "IV": "intravenous",
    "BP": "blood pressure",
    "PR": "pulse rate",
    "RR": "respiratory rate",
    "SOS": "as needed",
    "TDS": "three times daily",
    "BD": "twice daily",
    "OD": "once daily",
}
_HEDGES = ["likely", "possibly", "probably"]


class SimulatedReviewer:
    """edit(draft_md) -> edited_md. Deterministic; hidden from the agent."""

    def edit(self, md: str) -> str:
        out = md
        for abbr, full in _ABBREVIATIONS.items():
            out = re.sub(rf"\b{re.escape(abbr)}\b", full, out)
        for hedge in _HEDGES:
            # remove the hedge word (case-insensitive) and collapse the doubled space
            out = re.sub(rf"\b{hedge}\b\s*", "", out, flags=re.IGNORECASE)
        out = re.sub(r"[ \t]{2,}", " ", out)
        return out
```

- [ ] **Step 4:** Run → PASS (4 passed). **Step 5: Commit**
```bash
git add app/learning/simulated_reviewer.py tests/learning/test_simulated_reviewer.py
git commit -m "feat(part2): hidden deterministic simulated reviewer (abbrev + hedging policy)"
```

---

## Task 3: Synthetic draft generator

**Files:** Create `app/learning/synth_patients.py`. Test: `tests/learning/test_synth_patients.py`.

These synthetic drafts mimic the Part 1 composer's output format (`## Section` blocks)
and deliberately contain the abbreviations/hedges the reviewer will edit, plus numbers
and a MISSING flag, so there is a learnable signal AND something the safety guard must
protect.

- [ ] **Step 1: Write the failing test**

```python
# tests/learning/test_synth_patients.py
from app.learning.synth_patients import generate_drafts


def test_generates_requested_count_deterministically():
    a = generate_drafts(5, seed=7)
    b = generate_drafts(5, seed=7)
    assert len(a) == 5
    assert [d.patient_id for d in a] == [d.patient_id for d in b]
    assert a[0].draft_md == b[0].draft_md           # deterministic by seed


def test_drafts_contain_learnable_noise_and_protected_content():
    drafts = generate_drafts(3, seed=1)
    joined = "\n".join(d.draft_md for d in drafts)
    assert "PPI" in joined or "IV" in joined        # learnable abbreviations present
    assert any(h in joined for h in ("likely", "possibly", "probably"))
    assert "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW" in joined
    # every draft has section headers
    assert all(d.draft_md.lstrip().startswith("#") for d in drafts)


def test_different_seeds_differ():
    assert generate_drafts(3, seed=1)[0].draft_md != generate_drafts(3, seed=2)[0].draft_md
```

- [ ] **Step 2:** Run → FAIL.

- [ ] **Step 3: Write `app/learning/synth_patients.py`**

```python
# app/learning/synth_patients.py
"""Generate synthetic agent-style discharge drafts for the learning experiment.
Each draft uses the same '## Section' markdown shape as the Part 1 composer and
deliberately contains (a) learnable style noise (abbreviations + hedging the hidden
reviewer will normalize) and (b) protected content (numbers + a MISSING flag) that
the correction memory's safety guard must never drop. Deterministic by seed."""
from __future__ import annotations

import random
from dataclasses import dataclass

from app.schemas import MISSING_FLAG

_DIAGNOSES = ["acute gastroenteritis", "urinary tract infection",
              "community acquired pneumonia", "acute pyelonephritis",
              "diabetic ketoacidosis"]
_MEDS = ["PPI 40mg OD", "ondansetron 4mg TDS", "ofloxacin 200mg BD",
         "paracetamol 650mg SOS", "loperamide 2mg BD"]
_HEDGES = ["likely", "possibly", "probably"]


@dataclass
class SyntheticDraft:
    patient_id: str
    draft_md: str


def generate_drafts(n: int, seed: int = 0) -> list[SyntheticDraft]:
    rng = random.Random(seed)
    out: list[SyntheticDraft] = []
    for i in range(n):
        dx = rng.choice(_DIAGNOSES)
        hedge = rng.choice(_HEDGES)
        meds = rng.sample(_MEDS, k=3)
        na = rng.randint(120, 138)
        creat = round(rng.uniform(0.8, 1.7), 2)
        md = (
            f"# Discharge Summary DRAFT - Patient synth_{i:02d}\n"
            f"## Principal Diagnosis\n{hedge} {dx}\n"
            f"## Hospital Course\nPatient given IV fluids and PPI. "
            f"Condition {hedge} improving. BP and PR monitored.\n"
            f"## Discharge Medications\n" + "\n".join(f"- {m}" for m in meds) + "\n"
            f"## Labs\nSodium {na} mmol/L. Creatinine {creat} mg/dL.\n"
            f"## Allergies\n{MISSING_FLAG}\n"
        )
        out.append(SyntheticDraft(patient_id=f"synth_{i:02d}", draft_md=md))
    return out
```

- [ ] **Step 4:** Run → PASS (3 passed). **Step 5: Commit**
```bash
git add app/learning/synth_patients.py tests/learning/test_synth_patients.py
git commit -m "feat(part2): synthetic agent-style draft generator with learnable noise"
```

---

## Task 4: Correction Memory (learn + replay, with safety guard)

**Files:** Create `app/learning/correction_memory.py`. Test: `tests/learning/test_correction_memory.py`.

The memory learns phrase-substitution rules from `(draft, edited)` pairs using
`difflib`, then replays them on new drafts. A **factual-coverage guard** rejects any
application that would drop a safety flag, a conflict/escalation marker, or a numeric
value — so the loop can never reduce edit burden by becoming vaguer or omitting facts.

- [ ] **Step 1: Write the failing test**

```python
# tests/learning/test_correction_memory.py
from app.learning.correction_memory import CorrectionMemory
from app.learning.simulated_reviewer import SimulatedReviewer


def test_learns_and_replays_a_substitution(tmp_path):
    mem = CorrectionMemory(store_path=tmp_path / "mem.json")
    mem.learn_from_pair("Give PPI now.", "Give proton pump inhibitor now.")
    out = mem.apply("Start PPI today.")
    assert "proton pump inhibitor" in out
    assert "PPI" not in out


def test_learning_reduces_edit_burden(tmp_path):
    reviewer = SimulatedReviewer()
    mem = CorrectionMemory(store_path=tmp_path / "m.json")
    train = ["Patient on PPI.", "Give IV fluids.", "Condition likely stable."]
    for d in train:
        mem.learn_from_pair(d, reviewer.edit(d))
    from app.learning.reward import edit_burden
    holdout = "Start PPI and IV. Patient likely improving."
    raw_burden = edit_burden(holdout, reviewer.edit(holdout))
    learned = mem.apply(holdout)
    learned_burden = edit_burden(learned, reviewer.edit(learned))
    assert learned_burden < raw_burden     # learning lowered the burden


def test_guard_blocks_dropping_a_number(tmp_path):
    mem = CorrectionMemory(store_path=tmp_path / "g.json")
    # Teach a malicious rule that would delete a numeric value.
    mem.learn_from_pair("Sodium 128 mmol/L low", "Sodium  mmol/L low")
    out = mem.apply("Sodium 128 mmol/L low")
    assert "128" in out                    # guard reverted the unsafe edit


def test_guard_blocks_dropping_a_flag(tmp_path):
    mem = CorrectionMemory(store_path=tmp_path / "f.json")
    flag = "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW"
    mem.learn_from_pair(f"Allergies: {flag}", "Allergies: none")
    out = mem.apply(f"Allergies: {flag}")
    assert flag in out                     # safety flag preserved


def test_persists_rules(tmp_path):
    p = tmp_path / "persist.json"
    m1 = CorrectionMemory(store_path=p)
    m1.learn_from_pair("on PPI", "on proton pump inhibitor")
    m2 = CorrectionMemory(store_path=p)   # reload from disk
    assert "proton pump inhibitor" in m2.apply("on PPI")


def test_retrieve_returns_relevant_exemplars(tmp_path):
    mem = CorrectionMemory(store_path=tmp_path / "r.json")
    mem.learn_from_pair("Give PPI", "Give proton pump inhibitor")
    mem.learn_from_pair("Give IV", "Give intravenous")
    hits = mem.retrieve("Need PPI now", k=1)
    assert hits and "PPI" in hits[0]["before"]
```

- [ ] **Step 2:** Run → FAIL.

- [ ] **Step 3: Write `app/learning/correction_memory.py`**

```python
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
            candidate = re.sub(rf"\b{re.escape(r['before'])}\b",
                               r["after"], candidate)
        candidate = re.sub(r"[ \t]{2,}", " ", candidate)
        if not self._safe(draft, candidate):
            return draft                      # guard: never degrade safety/coverage
        return candidate

    def _safe(self, original: str, candidate: str) -> bool:
        """Reject edits that drop a safety flag, conflict/escalation marker, or number."""
        if candidate.count(MISSING_FLAG) < original.count(MISSING_FLAG):
            return False
        if candidate.count(CONFLICT_FLAG) < original.count(CONFLICT_FLAG):
            return False
        orig_nums = sorted(_NUM.findall(original))
        cand_nums = sorted(_NUM.findall(candidate))
        # every number in the original must still be present in the candidate
        for n in orig_nums:
            if cand_nums.count(n) < orig_nums.count(n):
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
```

- [ ] **Step 4:** Run → PASS (6 passed). **Step 5: Commit**
```bash
git add app/learning/correction_memory.py tests/learning/test_correction_memory.py
git commit -m "feat(part2): correction memory learns+replays edits with safety guard"
```

---

## Task 5: Train/eval harness + improvement curve

**Files:** Create `app/learning/train_eval.py`. Test: `tests/learning/test_train_eval.py`.

- [ ] **Step 1: Write the failing test**

```python
# tests/learning/test_train_eval.py
from app.learning.train_eval import run_experiment


def test_experiment_reports_curve_and_improvement(tmp_path):
    res = run_experiment(n_train=8, n_holdout=4, seed=3,
                         metrics_dir=tmp_path / "metrics")
    curve = res["curve"]                     # list of {"k":int,"avg_edit_distance":float}
    assert curve[0]["k"] == 0
    assert len(curve) == 9                    # k = 0..8
    # learning helps: after training on all, burden is below the no-learning baseline
    assert res["after"] <= res["before"]
    assert res["after"] < res["before"]       # strictly improves on this synthetic policy
    # monotonic non-increasing (more data never increases burden here)
    dists = [pt["avg_edit_distance"] for pt in curve]
    assert all(dists[i + 1] <= dists[i] + 1e-9 for i in range(len(dists) - 1))
    # artifacts written
    assert (tmp_path / "metrics" / "curve.csv").exists()
    assert (tmp_path / "metrics" / "summary.json").exists()


def test_safety_preserved_after_learning(tmp_path):
    # The held-out submissions after learning must still contain every MISSING flag
    res = run_experiment(n_train=6, n_holdout=3, seed=5,
                         metrics_dir=tmp_path / "m")
    assert res["safety_flags_preserved"] is True
```

- [ ] **Step 2:** Run → FAIL.

- [ ] **Step 3: Write `app/learning/train_eval.py`**

```python
# app/learning/train_eval.py
"""Train/eval harness for the learning loop. For k = 0..N_train, train a fresh
CorrectionMemory on the first k (draft, reviewer-edited) pairs and measure the
average clinician edit burden on a held-out set:
    burden(k) = mean over held-out of edit_distance(submission_k, reviewer(submission_k))
where submission_k = memory.apply(draft). burden(0) is the no-learning baseline.
Lower burden = less editing needed. Also verifies safety flags survive learning."""
from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from app.schemas import MISSING_FLAG
from app.learning.correction_memory import CorrectionMemory
from app.learning.reward import edit_burden
from app.learning.simulated_reviewer import SimulatedReviewer
from app.learning.synth_patients import generate_drafts


def _avg_burden(memory: CorrectionMemory, reviewer: SimulatedReviewer,
                holdout) -> tuple[float, bool]:
    burdens, safe = [], True
    for d in holdout:
        submission = memory.apply(d.draft_md)
        if submission.count(MISSING_FLAG) < d.draft_md.count(MISSING_FLAG):
            safe = False
        burdens.append(edit_burden(submission, reviewer.edit(submission)))
    return (sum(burdens) / len(burdens) if burdens else 0.0), safe


def run_experiment(n_train: int = 8, n_holdout: int = 4, seed: int = 0,
                   metrics_dir="outputs/metrics") -> dict:
    reviewer = SimulatedReviewer()
    pool = generate_drafts(n_train + n_holdout, seed=seed)
    train, holdout = pool[:n_train], pool[n_train:]
    metrics_dir = Path(metrics_dir)
    metrics_dir.mkdir(parents=True, exist_ok=True)

    curve, safety_ok = [], True
    with tempfile.TemporaryDirectory() as tmp:
        for k in range(n_train + 1):
            mem = CorrectionMemory(store_path=Path(tmp) / f"mem_{k}.json")
            for d in train[:k]:
                mem.learn_from_pair(d.draft_md, reviewer.edit(d.draft_md))
            avg, safe = _avg_burden(mem, reviewer, holdout)
            safety_ok = safety_ok and safe
            curve.append({"k": k, "avg_edit_distance": round(avg, 6)})

    before, after = curve[0]["avg_edit_distance"], curve[-1]["avg_edit_distance"]
    improvement_pct = round(100.0 * (before - after) / before, 2) if before else 0.0
    summary = {"before": before, "after": after, "improvement_pct": improvement_pct,
               "n_train": n_train, "n_holdout": n_holdout, "seed": seed,
               "safety_flags_preserved": safety_ok, "curve": curve}

    (metrics_dir / "summary.json").write_text(json.dumps(summary, indent=2),
                                              encoding="utf-8")
    lines = ["k,avg_edit_distance"] + [f"{p['k']},{p['avg_edit_distance']}" for p in curve]
    (metrics_dir / "curve.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


def main():
    ap = argparse.ArgumentParser(description="Part 2 learning-loop experiment")
    ap.add_argument("--n-train", type=int, default=8)
    ap.add_argument("--n-holdout", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--metrics-dir", default="outputs/metrics")
    args = ap.parse_args()
    res = run_experiment(args.n_train, args.n_holdout, args.seed, args.metrics_dir)
    print(f"Edit burden (avg normalized edit distance on held-out):")
    print(f"  before (no learning): {res['before']:.4f}")
    print(f"  after  (all {res['n_train']} train): {res['after']:.4f}")
    print(f"  improvement: {res['improvement_pct']:.1f}%   "
          f"safety flags preserved: {res['safety_flags_preserved']}")
    print("  curve (k -> burden):")
    peak = max(p["avg_edit_distance"] for p in res["curve"]) or 1.0
    for p in res["curve"]:
        bar = "#" * int(40 * p["avg_edit_distance"] / peak)
        print(f"    k={p['k']:>2} {p['avg_edit_distance']:.4f} {bar}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4:** Run → PASS (2 passed). **Step 5: Commit**
```bash
git add app/learning/train_eval.py tests/learning/test_train_eval.py
git commit -m "feat(part2): train/eval harness with before/after metric + improvement curve"
```

---

## Task 6: Run the experiment, optional composer hook, README Part 2

**Files:** Modify `README.md`; optionally `app/nodes/composer.py` (a guarded post-edit hook). Test: existing suite.

- [ ] **Step 1: Run the experiment for real and capture results**

Run: `.venv/Scripts/python.exe -m app.learning.train_eval --n-train 8 --n-holdout 4 --seed 3`
Confirm it prints a decreasing curve, a positive improvement %, and
`safety flags preserved: True`. Confirm `outputs/metrics/summary.json` and
`outputs/metrics/curve.csv` exist. Quote the printed before/after + curve in the commit
and README.

- [ ] **Step 2: Optional — wire the correction memory into the real composer (guarded)**

In `app/nodes/composer.py` `make_composer_node`, accept an optional
`correction_memory_path=None`. After writing the raw draft, if a path is provided and a
memory exists there, compute `improved = CorrectionMemory(path).apply(raw_md)` and write
it to `<patient>_draft.improved.md` (NEVER overwrite the raw draft, and the
factual-coverage guard inside `apply` protects safety). Add a `--correction-memory PATH`
flag to `app/run.py` that threads it through `AgentDeps`. This shows the learned
post-editor attaching to the real Part 1 pipeline without touching the safety path.
(Keep this minimal; if it risks destabilizing Part 1, skip it and note in the README
that the learning loop is demonstrated via `train_eval` instead.) Run the full suite
after any change.

- [ ] **Step 3: Write the Part 2 README section**

Append a "## Part 2 — Learning From Doctor Edits" section to `README.md` covering:
reward design (normalized edit distance + section match rate); the hidden Simulated
Reviewer policy; the Correction Memory (learn substitution rules via `difflib`, replay
as a post-editor); the **before/after numbers and the improvement curve** from Step 1;
the anti-gaming **factual-coverage guard** (and the two guard tests proving a number /
flag is never dropped to lower edit distance); how this preserves Part 1 safety; and
**limitations**: cold-start with little data, the policy is synthetic (a real clinician
is noisier), substitution-level learning won't capture deep clinical reasoning, and the
reward must stay coupled to the no-fabrication verifier. How to run:
`python -m app.learning.train_eval`.

- [ ] **Step 4: Full suite green + commit**
```bash
.venv/Scripts/python.exe -m pytest -q   # all Part 1 + Part 2 tests pass
git add -A
git commit -m "docs(part2): run experiment, optional composer hook, README results"
```

---

## Self-Review (completed during planning)
- **Spec §6 coverage:** reward signal (Task 1) ✓; simulated reviewer (Task 2) ✓;
  synthetic corpus + train/held-out split (Task 3, 5) ✓; learning mechanism =
  correction memory RAG (Task 4) ✓; measurable before/after + curve (Task 5, 6) ✓;
  anti-gaming guard + safety preservation (Task 4 `_safe`, Task 5
  `safety_flags_preserved`) ✓.
- **No placeholders:** every task has complete test + implementation code.
- **Type consistency:** `SyntheticDraft.draft_md`, `CorrectionMemory(store_path=)`,
  `edit_burden`, `SimulatedReviewer().edit`, `run_experiment(...)` keys
  (`before`/`after`/`curve`/`safety_flags_preserved`) used identically across tasks.
- **Reuse:** `reward.split_sections` reuses `app.ingest.segment_text`; flag constants
  reused from `app.schemas`. No new dependencies.
