"""Load a snapshot into PostgreSQL.

raw.<table>   the values exactly as published (text), one column per field of the official description,
              plus the snapshot name, the line number and the number of fields found on the line.
clean.<table> typed views on top of raw: prices as numbers, dates as dates, text trimmed.
"""

from __future__ import annotations

import io
import os
from pathlib import Path

import psycopg2

from bdpm.fileformat import decode, parse_lines
from bdpm.sources import FILES

DEFAULT_DSN = "postgresql://postgres:postgres@localhost:5432/bdpm"


def dsn() -> str:
    return os.environ.get("BDPM_DSN", DEFAULT_DSN)


def connect():
    return psycopg2.connect(dsn())


def create_raw_tables(cur) -> None:
    cur.execute("CREATE SCHEMA IF NOT EXISTS raw")
    for source in FILES:
        columns = ", ".join(f"{c} TEXT" for c in source.columns)
        cur.execute(
            f"CREATE TABLE IF NOT EXISTS raw.{source.table} ("
            f"snapshot TEXT NOT NULL, line_number INTEGER NOT NULL, field_count INTEGER NOT NULL, {columns})"
        )


def rows_of(path: Path, width: int):
    text, _ = decode(path.read_bytes())
    return parse_lines(text, width)


def load_snapshot(conn, snapshot: str, folder: Path) -> dict[str, int]:
    """Replace the rows of this snapshot in every raw table. Returns the row count per table."""
    counts = {}
    with conn.cursor() as cur:
        create_raw_tables(cur)
        for source in FILES:
            cur.execute(f"DELETE FROM raw.{source.table} WHERE snapshot = %s", (snapshot,))
            buffer = io.StringIO()
            for number, count, fields in rows_of(folder / source.file, len(source.columns)):
                values = [snapshot, str(number), str(count)] + [_copy_value(v) for v in fields]
                buffer.write("\t".join(values) + "\n")
            buffer.seek(0)
            columns = ["snapshot", "line_number", "field_count", *source.columns]
            cur.copy_expert(f"COPY raw.{source.table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT text)", buffer)
            cur.execute(f"SELECT COUNT(*) FROM raw.{source.table} WHERE snapshot = %s", (snapshot,))
            counts[source.table] = cur.fetchone()[0]
        create_clean_views(cur)
    conn.commit()
    return counts


def _copy_value(value: str | None) -> str:
    if value is None:
        return r"\N"
    return value.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


# French prices use a comma for decimals AND for thousands: "1,234,56" means 1234.56.
# Only the LAST comma is the decimal separator.
PRICE = "NULLIF(replace(regexp_replace({col}, ',(?=.*,)', '', 'g'), ',', '.'), '')::NUMERIC(12, 2)"
DATE_FR = "to_date({col}, 'DD/MM/YYYY')"
DATE_ISO = "to_date({col}, 'YYYYMMDD')"


def create_clean_views(cur) -> None:
    cur.execute("CREATE SCHEMA IF NOT EXISTS clean")
    views = {
        "specialites": f"""
            SELECT snapshot, cis, trim(denomination) AS denomination,
                   trim(forme_pharmaceutique) AS forme_pharmaceutique, voies_administration, statut_amm,
                   type_procedure_amm, etat_commercialisation, {DATE_FR.format(col="date_amm")} AS date_amm,
                   statut_bdm, numero_autorisation_europeenne, trim(titulaires) AS titulaires,
                   surveillance_renforcee = 'Oui' AS surveillance_renforcee
            FROM raw.specialites""",
        "presentations": f"""
            SELECT snapshot, cis, cip7, cip13, libelle_presentation, statut_presentation, etat_commercialisation,
                   {DATE_FR.format(col="date_declaration_commercialisation")} AS date_declaration_commercialisation,
                   agrement_collectivites = 'oui' AS agrement_collectivites,
                   NULLIF(replace(taux_remboursement, ' ', ''), '') AS taux_remboursement,
                   {PRICE.format(col="prix_medicament")} AS prix_medicament,
                   {PRICE.format(col="prix_public")} AS prix_public,
                   {PRICE.format(col="honoraires_dispensation")} AS honoraires_dispensation
            FROM raw.presentations""",
        "disponibilite": f"""
            SELECT snapshot, cis, cip13, code_statut::INTEGER AS code_statut, libelle_statut,
                   {DATE_FR.format(col="date_debut")} AS date_debut,
                   {DATE_FR.format(col="date_mise_a_jour")} AS date_mise_a_jour,
                   {DATE_FR.format(col="date_remise_disposition")} AS date_remise_disposition, lien
            FROM raw.disponibilite""",
        "avis_smr": f"""
            SELECT snapshot, cis, code_dossier_has, motif_evaluation, {DATE_ISO.format(col="date_avis")} AS date_avis,
                   valeur_smr, libelle_smr
            FROM raw.avis_smr""",
    }
    for name, query in views.items():
        cur.execute(f"CREATE OR REPLACE VIEW clean.{name} AS {query}")
    cur.execute((Path(__file__).parent / "sql" / "quality_views.sql").read_text(encoding="utf-8"))
    refresh_quality_tables(cur)


def refresh_quality_tables(cur) -> None:
    """Compute the cross-table rules once into tables (Great Expectations then reads them many times)."""
    for view in QUALITY_VIEWS:
        cur.execute(f"DROP TABLE IF EXISTS quality.{view}")
        cur.execute(f"CREATE TABLE quality.{view} AS SELECT * FROM quality_rules.{view}")


QUALITY_VIEWS = ("specialites", "presentations", "compositions", "avis", "groupes_generiques", "disponibilite", "mitm")
