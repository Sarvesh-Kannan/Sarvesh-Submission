# tests/tools/test_drug_interactions.py
from app.tools.drug_interactions import DrugInteractionLookupTool


def test_loperamide_in_infectious_colitis_flagged():
    tool = DrugInteractionLookupTool()
    findings = tool.check(["loperamide"], context={"infectious_colitis": True})
    assert any("loperamide" in f.reason.lower() for f in findings)
    assert any(f.severity == "HIGH" for f in findings)


def test_ondansetron_plus_fluoroquinolone_qt_flagged():
    tool = DrugInteractionLookupTool()
    findings = tool.check(["ondansetron", "ofloxacin"])
    assert any("qt" in f.reason.lower() for f in findings)


def test_safe_combo_returns_no_findings():
    tool = DrugInteractionLookupTool()
    assert tool.check(["pantoprazole"]) == []


def test_unknown_drug_does_not_crash():
    tool = DrugInteractionLookupTool()
    assert tool.check(["zzzunknown"]) == []
