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
