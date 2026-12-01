"""One pytest test per Great Expectations expectation, on the reference snapshot.

The validation runs once (session fixture); each test reads its own expectation's result, so the
pytest report lists all 83 rules one by one, with the measured values when one fails.
"""

import pytest

from bdpm.expectations import build_suites

EXPECTATIONS = [(s.name, e.description) for s in build_suites() for e in s.expectations]


def test_the_whole_reference_snapshot_passes(reference_validation):
    success, outcomes = reference_validation
    assert len(outcomes) == len(EXPECTATIONS), "every expectation produced a result"
    assert success, [key for key, o in outcomes.items() if not o.success]


@pytest.mark.parametrize(("suite", "description"), EXPECTATIONS, ids=[f"{s} - {d}" for s, d in EXPECTATIONS])
def test_expectation(reference_validation, suite, description):
    outcome = reference_validation[1][(suite, description)]
    assert outcome.success, (
        f"{outcome.unexpected_count} rows ({outcome.unexpected_percent:.3f} %) break it, "
        f"tolerance mostly={outcome.mostly}; examples: {outcome.partial_unexpected}"
    )


def test_every_expectation_has_a_dimension_and_a_description():
    for suite in build_suites():
        for expectation in suite.expectations:
            assert expectation.description, f"{suite.name}: expectation without description"
            assert expectation.meta["dimension"] in {
                "completeness", "validity", "consistency", "uniqueness", "timeliness", "referential integrity"
            }  # fmt: skip


def test_every_tolerated_defect_is_documented():
    """A rule with a tolerance (mostly < 1) hides real defects: it must say which ones (meta.finding)."""
    undocumented = [
        f"{s.name}: {e.description}"
        for s in build_suites()
        for e in s.expectations
        if getattr(e, "mostly", 1) is not None and getattr(e, "mostly", 1) < 1 and "finding" not in e.meta
    ]
    assert undocumented == []
