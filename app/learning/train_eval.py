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

from app.schemas import CONFLICT_FLAG, MISSING_FLAG
from app.learning.correction_memory import CorrectionMemory
from app.learning.reward import edit_burden
from app.learning.simulated_reviewer import SimulatedReviewer
from app.learning.synth_patients import generate_drafts


def _avg_burden(memory: CorrectionMemory, reviewer: SimulatedReviewer,
                holdout) -> tuple[float, bool]:
    burdens, safe = [], True
    for d in holdout:
        submission = memory.apply(d.draft_md)
        if (submission.count(MISSING_FLAG) < d.draft_md.count(MISSING_FLAG)
                or submission.count(CONFLICT_FLAG) < d.draft_md.count(CONFLICT_FLAG)):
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
