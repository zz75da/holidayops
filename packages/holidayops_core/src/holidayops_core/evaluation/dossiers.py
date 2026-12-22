"""The dossiers table of the offline evaluation (rule R022, ADR 025).

In production the rules check an extracted reference against ``ops.dossier``. Offline there
is no database, so the evaluation uses the dossiers of the synthetic world: every reference
in the frozen generated fixture (all splits) and every reference cited in the hand-written OOD
gold. An email that cites a reference is about an existing booking in that world, so a
correctly extracted reference is recognised, and a mistyped or invented one is not. The
adversarial and external sets add nothing: none of their emails is about a known dossier.
"""

from functools import cache

from holidayops_core.synthetic import fixtures, ood


@cache
def known_references() -> frozenset[str]:
    emails = [*fixtures.generated(), *ood.load(ood.DEFAULT_PATH)]
    refs = {e.fields.get("dossier_reference", {}).get("value") for e in emails}
    return frozenset(r for r in refs if isinstance(r, str))
