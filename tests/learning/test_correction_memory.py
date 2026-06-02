from app.learning.correction_memory import CorrectionMemory
from app.learning.simulated_reviewer import SimulatedReviewer


def test_learns_and_replays_a_substitution(tmp_path):
    mem = CorrectionMemory(store_path=tmp_path / "mem.json")
    mem.learn_from_pair("Give PPI now.", "Give proton pump inhibitor now.")
    out = mem.apply("Start PPI today.")
    assert "proton pump inhibitor" in out
    assert "PPI" not in out


def test_guard_blocks_transposing_two_numbers(tmp_path):
    mem = CorrectionMemory(store_path=tmp_path / "t.json")
    # A rule that reorders numbers preserves the multiset but corrupts the facts.
    mem.learn_from_pair("BP 128 over 80 today", "BP 80 over 128 today")
    out = mem.apply("BP 128 over 80 today")
    assert out == "BP 128 over 80 today"   # ordered-number guard reverts the swap


def test_apply_is_safe_with_backslash_in_replacement(tmp_path):
    mem = CorrectionMemory(store_path=tmp_path / "b.json")
    # An 'after' with a backslash escape (which would raise re.error if passed as a
    # regex replacement template) must be treated literally. Use a digit-free escape
    # so the ordered-number guard doesn't independently revert it.
    mem.rules.append({"before": "foo", "after": r"bar\dbaz", "count": 1})
    out = mem.apply("the foo here")          # must not raise re.error
    assert r"bar\dbaz" in out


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
