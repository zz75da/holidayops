"""The dossiers table of the offline evaluation (R022, ADR 025)."""

from holidayops_core.evaluation.dossiers import known_references
from holidayops_core.extraction.extractor import DOSSIER_REFERENCE
from holidayops_core.synthetic import emails as email_data
from holidayops_core.synthetic import ood


def test_every_gold_reference_is_a_known_dossier() -> None:
    known = known_references()
    gold = [*email_data.generate(), *ood.load(ood.DEFAULT_PATH)]
    cited = {e.fields["dossier_reference"]["value"] for e in gold}
    cited.discard(None)
    assert cited and cited <= known
    assert "SO-2027-00318" in known  # cited by ood-003


def test_known_references_all_have_the_booking_format() -> None:
    assert all(DOSSIER_REFERENCE.match(r) for r in known_references())


def test_a_reference_no_email_issued_is_unknown() -> None:
    assert "SO-2027-99999" not in known_references()
    assert "INV-88213" not in known_references()
