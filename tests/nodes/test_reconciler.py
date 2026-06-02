# tests/nodes/test_reconciler.py
from app.schemas import MedicationEntry, MedChangeType
from app.nodes.reconciler import reconcile


def test_added_medication_without_reason_is_flagged():
    admission = [MedicationEntry(name="pantoprazole")]
    discharge = [MedicationEntry(name="pantoprazole"),
                 MedicationEntry(name="loperamide")]
    items = reconcile(admission, discharge, reasons={})
    lop = next(i for i in items if i.name == "loperamide")
    assert lop.change == MedChangeType.ADDED
    assert lop.flagged is True


def test_stopped_medication_detected():
    admission = [MedicationEntry(name="meropenem")]
    discharge = []
    items = reconcile(admission, discharge, reasons={})
    mero = next(i for i in items if i.name == "meropenem")
    assert mero.change == MedChangeType.STOPPED


def test_documented_reason_not_flagged():
    admission = []
    discharge = [MedicationEntry(name="ofloxacin")]
    items = reconcile(admission, discharge, reasons={"ofloxacin": "for UTI per culture"})
    ofl = next(i for i in items if i.name == "ofloxacin")
    assert ofl.change == MedChangeType.ADDED
    assert ofl.reason_documented is True
    assert ofl.flagged is False


def test_continued_medication_not_flagged():
    admission = [MedicationEntry(name="pantoprazole")]
    discharge = [MedicationEntry(name="pantoprazole")]
    items = reconcile(admission, discharge, reasons={})
    pan = next(i for i in items if i.name == "pantoprazole")
    assert pan.change == MedChangeType.CONTINUED
    assert pan.flagged is False
