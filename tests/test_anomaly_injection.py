"""Do the expectations really catch defects? (mutation testing applied to data)

The reference snapshot is copied as "mutant", eleven known defects are injected, and the
validation must fail on exactly those eleven expectations: not fewer (a blind check), not more
(a false alarm). The last defect makes a TOLERATED problem worse, to prove the tolerances work.
"""

import pytest
from conftest import copy_snapshot, drop_snapshot

from bdpm.load import refresh_quality_tables
from bdpm.validate import run_validation

MUTANT = "mutant"

# (expectation that must fail, SQL that injects the defect into the mutant snapshot)
DEFECTS = {
    ("specialites", "CIS code is unique"):
        "INSERT INTO raw.specialites SELECT * FROM raw.specialites WHERE snapshot = 'mutant' "
        "ORDER BY line_number LIMIT 1",
    ("specialites", "Every line has the 12 fields of the official description"):
        "UPDATE raw.specialites SET field_count = 11 WHERE snapshot = 'mutant' AND line_number = 10",
    ("presentations_rules", "CIP13 has a valid EAN-13 check digit"):
        "UPDATE raw.presentations SET cip13 = left(cip13, 12) || ((right(cip13, 1)::INT + 1) % 10)::TEXT "
        "WHERE snapshot = 'mutant' AND line_number = 1",
    ("presentations", "Prices are written with 2 decimals (French format)"):
        "UPDATE raw.presentations SET prix_medicament = '24.34' WHERE snapshot = 'mutant' AND line_number = 2",
    ("presentations_rules", "Reimbursement rate is 15, 30, 65 or 100 %"):
        "UPDATE raw.presentations SET taux_remboursement = '45%' WHERE snapshot = 'mutant' AND line_number IN "
        "(SELECT line_number FROM raw.presentations WHERE snapshot = 'mutant' AND taux_remboursement = '65%' "
        "ORDER BY line_number LIMIT 20)",
    ("compositions", "Component nature is SA (active substance) or FT (therapeutic fraction)"):
        "UPDATE raw.compositions SET nature_composant = 'ST' WHERE snapshot = 'mutant' AND line_number = 1",
    ("avis_rules", "Opinion date is between 2002 and today"):
        "UPDATE raw.avis_smr SET date_avis = '20310101' WHERE snapshot = 'mutant' AND line_number = 1",
    ("groupes_generiques", "Generic type is 0, 1, 2 or 4 (official list)"):
        "UPDATE raw.groupes_generiques SET type_generique = '3' WHERE snapshot = 'mutant' AND line_number = 1",
    ("disponibilite", "Status label matches the status code"):
        "UPDATE raw.disponibilite SET libelle_statut = 'Remise à disposition' "
        "WHERE snapshot = 'mutant' AND line_number = (SELECT MIN(line_number) FROM raw.disponibilite "
        "WHERE snapshot = 'mutant' AND code_statut = '1')",
    ("mitm_rules", "The link points to the medicine's own page"):
        "UPDATE raw.mitm SET lien = replace(lien, cis, '60000000') WHERE snapshot = 'mutant' AND line_number = 1",
    # A tolerated defect getting worse: 1,237 medicines (7.8 %) have no box today, tolerance 8 %.
    # Removing the boxes of 400 more medicines brings it to 10.3 %: the expectation must fail.
    # (The boxes damaged above are kept, so that each defect stays visible.)
    ("specialites_rules", "Every medicine has at least one box (presentation)"):
        "DELETE FROM raw.presentations WHERE snapshot = 'mutant' AND cis IN ("
        "  SELECT DISTINCT cis FROM raw.presentations WHERE snapshot = 'mutant' "
        "  AND cis NOT IN (SELECT cis FROM raw.disponibilite WHERE snapshot = 'mutant') "
        "  AND cis NOT IN (SELECT cis FROM raw.presentations WHERE snapshot = 'mutant' "
        "                  AND (line_number IN (1, 2) OR taux_remboursement = '45%')) "
        "  ORDER BY cis LIMIT 400)",
}  # fmt: skip


@pytest.fixture(scope="module")
def mutant_validation(conn):
    copy_snapshot(conn, "2026-11", MUTANT)
    with conn.cursor() as cur:
        for sql in DEFECTS.values():
            cur.execute(sql)
        refresh_quality_tables(cur)
    conn.commit()
    try:
        success, outcomes = run_validation(MUTANT)
    finally:
        drop_snapshot(conn, MUTANT)
    return success, {(o.suite, o.description): o for o in outcomes}


def test_mutant_snapshot_is_rejected(mutant_validation):
    assert mutant_validation[0] is False


@pytest.mark.parametrize("expectation", list(DEFECTS), ids=[d[1] for d in DEFECTS])
def test_injected_defect_is_caught(mutant_validation, expectation):
    assert not mutant_validation[1][expectation].success, f"{expectation} did not catch the injected defect"


def test_no_false_alarm(mutant_validation):
    """Only the eleven damaged rules fail: the other 72 expectations still pass on the mutant."""
    failed = {key for key, outcome in mutant_validation[1].items() if not outcome.success}
    assert failed == set(DEFECTS), f"unexpected: {failed - set(DEFECTS)}, missed: {set(DEFECTS) - failed}"
