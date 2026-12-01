"""Data monitoring: what changed between two versions of the database, and is it normal?

The expectations check one version at a time. Some problems only show when comparing versions:
half of the medicines disappearing, prices multiplied by ten, a file losing a column...
"""

from __future__ import annotations

from dataclasses import dataclass, field

from bdpm.sources import FILES

# Alert thresholds (tuned for a monthly update of a national reference database).
MAX_ROW_COUNT_CHANGE = 0.10  # a table growing or shrinking by more than 10 %
MAX_REMOVED_MEDICINES = 0.02  # more than 2 % of the medicines disappearing
MAX_PRICE_CHANGE = 0.50  # a box price moving by more than 50 %


@dataclass
class Comparison:
    base: str
    new: str
    row_counts: list[dict] = field(default_factory=list)
    medicines_added: list[dict] = field(default_factory=list)
    medicines_removed: list[dict] = field(default_factory=list)
    marketing_stopped: list[dict] = field(default_factory=list)
    prices_changed: int = 0
    large_price_changes: list[dict] = field(default_factory=list)
    new_shortages: list[dict] = field(default_factory=list)
    alerts: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _rows(cur, sql: str, params: tuple) -> list[dict]:
    cur.execute(sql, params)
    columns = [d[0] for d in cur.description]
    return [dict(zip(columns, row, strict=True)) for row in cur.fetchall()]


def compare(conn, base: str, new: str) -> Comparison:
    result = Comparison(base=base, new=new)
    with conn.cursor() as cur:
        for source in FILES:
            cur.execute(
                f"SELECT COUNT(*) FILTER (WHERE snapshot = %s), COUNT(*) FILTER (WHERE snapshot = %s) "
                f"FROM raw.{source.table}",
                (base, new),
            )
            before, after = cur.fetchone()
            change = (after - before) / before if before else None
            result.row_counts.append({"table": source.table, "base": before, "new": after, "change": change})
            if change is not None and abs(change) > MAX_ROW_COUNT_CHANGE:
                result.alerts.append(f"{source.table}: row count changed by {change:+.1%} ({before:,} → {after:,})")

        result.medicines_added = _rows(
            cur,
            "SELECT n.cis, trim(n.denomination) AS denomination FROM raw.specialites n WHERE n.snapshot = %s "
            "AND NOT EXISTS (SELECT 1 FROM raw.specialites b WHERE b.snapshot = %s AND b.cis = n.cis) ORDER BY 1",
            (new, base),
        )
        result.medicines_removed = _rows(
            cur,
            "SELECT b.cis, trim(b.denomination) AS denomination FROM raw.specialites b WHERE b.snapshot = %s "
            "AND NOT EXISTS (SELECT 1 FROM raw.specialites n WHERE n.snapshot = %s AND n.cis = b.cis) ORDER BY 1",
            (base, new),
        )
        base_medicines = next(r["base"] for r in result.row_counts if r["table"] == "specialites")
        if base_medicines and len(result.medicines_removed) / base_medicines > MAX_REMOVED_MEDICINES:
            result.alerts.append(
                f"{len(result.medicines_removed):,} medicines removed "
                f"({len(result.medicines_removed) / base_medicines:.1%} of {base_medicines:,})"
            )

        result.marketing_stopped = _rows(
            cur,
            "SELECT n.cis, trim(n.denomination) AS denomination FROM raw.specialites n "
            "JOIN raw.specialites b ON b.cis = n.cis AND b.snapshot = %s "
            "WHERE n.snapshot = %s AND b.etat_commercialisation = 'Commercialisée' "
            "AND n.etat_commercialisation = 'Non commercialisée' ORDER BY 1",
            (base, new),
        )

        prices = _rows(
            cur,
            "SELECT n.cip13, n.libelle_presentation, b.prix_medicament AS old_price, n.prix_medicament AS new_price, "
            "(n.prix_medicament - b.prix_medicament) / b.prix_medicament AS change "
            "FROM clean.presentations n JOIN clean.presentations b ON b.cip13 = n.cip13 AND b.snapshot = %s "
            "WHERE n.snapshot = %s AND b.prix_medicament > 0 AND n.prix_medicament <> b.prix_medicament "
            "ORDER BY abs((n.prix_medicament - b.prix_medicament) / b.prix_medicament) DESC",
            (base, new),
        )
        result.prices_changed = len(prices)
        result.large_price_changes = [
            {**p, "old_price": float(p["old_price"]), "new_price": float(p["new_price"]), "change": float(p["change"])}
            for p in prices
            if abs(p["change"]) > MAX_PRICE_CHANGE
        ]
        if result.large_price_changes:
            result.alerts.append(f"{len(result.large_price_changes)} box prices changed by more than 50 %")

        result.new_shortages = _rows(
            cur,
            "SELECT n.cis, n.libelle_statut, n.date_debut FROM raw.disponibilite n WHERE n.snapshot = %s "
            "AND NOT EXISTS (SELECT 1 FROM raw.disponibilite b WHERE b.snapshot = %s AND b.cis = n.cis "
            "AND b.code_statut = n.code_statut AND b.date_debut = n.date_debut) ORDER BY 1",
            (new, base),
        )
    return result
