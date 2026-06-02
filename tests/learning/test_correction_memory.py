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
