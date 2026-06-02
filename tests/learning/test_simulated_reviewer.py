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
