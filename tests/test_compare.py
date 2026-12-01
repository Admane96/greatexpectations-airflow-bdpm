"""Monitoring between two versions: the comparison finds exactly what changed, and alerts when it is abnormal.

"Next month" is simulated from the reference: known changes are applied, then the comparison must
report exactly those changes.
"""

import pytest
from conftest import copy_snapshot, drop_snapshot

from bdpm.compare import compare

NEXT = "simulated-next-month"


@pytest.fixture(scope="module")
def normal_month(conn):
    copy_snapshot(conn, "2026-11", NEXT)
    with conn.cursor() as cur:
        # 10 medicines disappear, 3 new ones arrive
        cur.execute(
            "DELETE FROM raw.specialites WHERE snapshot = %s AND cis IN (SELECT cis FROM raw.specialites "
            "WHERE snapshot = %s ORDER BY cis LIMIT 10)",
            (NEXT, NEXT),
        )
        for i in range(3):
            cur.execute(
                "INSERT INTO raw.specialites (snapshot, line_number, field_count, cis, denomination, "
                "etat_commercialisation) VALUES (%s, 99990 + %s, 12, %s, %s, 'Commercialisée')",
                (NEXT, i, f"9999999{i}", f"NOUVEAU MEDICAMENT {i}"),
            )
        # 4 medicines stop being marketed
        cur.execute(
            "UPDATE raw.specialites SET etat_commercialisation = 'Non commercialisée' WHERE snapshot = %s "
            "AND cis IN (SELECT cis FROM raw.specialites WHERE snapshot = %s AND etat_commercialisation = "
            "'Commercialisée' AND cis NOT LIKE '9999999%%' ORDER BY cis DESC LIMIT 4)",
            (NEXT, NEXT),
        )
        # 6 prices rise by 5 %, 2 prices are multiplied by 3
        cur.execute(
            "UPDATE raw.presentations SET prix_medicament = replace((round(replace(prix_medicament, ',', "
            "'.')::NUMERIC * 1.05, 2))::TEXT, '.', ',') WHERE snapshot = %s AND cip13 IN (SELECT cip13 FROM "
            "raw.presentations WHERE snapshot = %s AND prix_medicament ~ '^[0-9]+,[0-9]{2}$' "
            "ORDER BY cip13 LIMIT 6)",
            (NEXT, NEXT),
        )
        cur.execute(
            "UPDATE raw.presentations SET prix_medicament = replace((round(replace(prix_medicament, ',', "
            "'.')::NUMERIC * 3, 2))::TEXT, '.', ',') WHERE snapshot = %s AND cip13 IN (SELECT cip13 FROM "
            "raw.presentations WHERE snapshot = %s AND prix_medicament ~ '^[0-9]+,[0-9]{2}$' "
            "ORDER BY cip13 DESC LIMIT 2)",
            (NEXT, NEXT),
        )
        # 2 new shortage notices
        cur.execute(
            "INSERT INTO raw.disponibilite (snapshot, line_number, field_count, cis, code_statut, "
            "libelle_statut, date_debut, date_mise_a_jour, lien) SELECT %s, 9000 + row_number() OVER (), 8, "
            "cis, '1', 'Rupture de stock', '01/12/2026', '01/12/2026', 'https://ansm.sante.fr/x' FROM "
            "(SELECT cis FROM raw.specialites WHERE snapshot = %s ORDER BY cis LIMIT 2 OFFSET 100) s",
            (NEXT, NEXT),
        )
    conn.commit()
    try:
        yield compare(conn, "2026-11", NEXT)
    finally:
        drop_snapshot(conn, NEXT)


def test_added_and_removed_medicines_are_found(normal_month):
    assert [m["cis"] for m in normal_month.medicines_added] == ["99999990", "99999991", "99999992"]
    assert len(normal_month.medicines_removed) == 10


def test_medicines_no_longer_marketed_are_found(normal_month):
    assert len(normal_month.marketing_stopped) == 4


def test_price_changes_are_counted_and_large_ones_listed(normal_month):
    assert normal_month.prices_changed == 8
    assert len(normal_month.large_price_changes) == 2
    assert all(change["change"] == pytest.approx(2.0, abs=0.01) for change in normal_month.large_price_changes)


def test_new_shortages_are_found(normal_month):
    assert len(normal_month.new_shortages) == 2


def test_row_counts_are_compared(normal_month):
    counts = {r["table"]: r for r in normal_month.row_counts}
    assert counts["specialites"]["new"] - counts["specialites"]["base"] == -7


def test_a_normal_month_raises_only_the_price_alert(normal_month):
    assert normal_month.alerts == ["2 box prices changed by more than 50 %"]


def test_a_broken_extract_raises_alerts(conn):
    """A truncated download (30 % of the medicines and half of the boxes missing) must raise alerts."""
    broken = "simulated-broken-extract"
    copy_snapshot(conn, "2026-11", broken)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM raw.specialites WHERE snapshot = %s AND line_number %% 10 < 3", (broken,))
        cur.execute("DELETE FROM raw.presentations WHERE snapshot = %s AND line_number %% 2 = 0", (broken,))
    conn.commit()
    try:
        result = compare(conn, "2026-11", broken)
    finally:
        drop_snapshot(conn, broken)
    assert any(a.startswith("specialites: row count changed by -30.0%") for a in result.alerts), result.alerts
    assert any(a.startswith("presentations: row count changed by -50.0%") for a in result.alerts)
    assert any("medicines removed" in a for a in result.alerts)
