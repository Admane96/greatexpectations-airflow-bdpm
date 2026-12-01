"""Great Expectations suites, written as code (reviewed in Git like any other code).

One suite per table. Every expectation carries:
  - a plain-language description (shown in the Data Docs),
  - meta.dimension: completeness, validity, consistency, uniqueness, timeliness or referential integrity,
  - meta.finding (optional): what the official data actually contains when the rule is broken.

`mostly` is the tolerance: mostly=0.99 means "at least 99 % of the rows must pass".
Rules the source must never break have no `mostly` (100 %). Rules the source already breaks have a
tolerance set just below the observed level, so the validation fails if quality gets worse.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import great_expectations.expectations as gxe

CIS = r"^\d{8}$"
DATE_FR = r"^\d{2}/\d{2}/\d{4}$"
DATE_ISO = r"^\d{8}$"


@dataclass
class Suite:
    name: str
    table: str  # schema.table, filtered on the snapshot
    expectations: list = field(default_factory=list)

    def add(self, expectation, dimension: str, finding: str | None = None):
        expectation.meta = {"dimension": dimension, **({"finding": finding} if finding else {})}
        self.expectations.append(expectation)
        return self


def _e(cls, description: str, **kwargs):
    return cls(description=description, **kwargs)


def build_suites() -> list[Suite]:
    suites = []

    # ------------------------------------------------------------------ medicines
    s = Suite("specialites", "raw.specialites")
    s.add(
        _e(
            gxe.ExpectTableRowCountToBeBetween,
            "Between 10,000 and 25,000 medicines",
            min_value=10_000,
            max_value=25_000,
        ),
        "completeness",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Every line has the 12 fields of the official description",
            column="field_count",
            value_set=[12],
        ),
        "validity",
    )
    s.add(_e(gxe.ExpectColumnValuesToNotBeNull, "CIS code is filled in", column="cis"), "completeness")
    s.add(_e(gxe.ExpectColumnValuesToMatchRegex, "CIS code has 8 digits", column="cis", regex=CIS), "validity")
    s.add(_e(gxe.ExpectColumnValuesToBeUnique, "CIS code is unique", column="cis"), "uniqueness")
    s.add(_e(gxe.ExpectColumnValuesToNotBeNull, "Name is filled in", column="denomination"), "completeness")
    s.add(
        _e(
            gxe.ExpectColumnValuesToMatchRegex,
            "Marketing authorisation date is DD/MM/YYYY",
            column="date_amm",
            regex=DATE_FR,
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Authorisation status is a known status",
            column="statut_amm",
            value_set=[
                "Autorisation active",
                "Autorisation abrogée",
                "Autorisation archivée",
                "Autorisation retirée",
                "Autorisation suspendue",
            ],
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Marketing state is Commercialisée or Non commercialisée",
            column="etat_commercialisation",
            value_set=["Commercialisée", "Non commercialisée"],
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "BDM status is Alerte or Warning disponibilité (when filled in)",
            column="statut_bdm",
            value_set=["Alerte", "Warning disponibilité"],
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Enhanced monitoring (black triangle) is Oui or Non",
            column="surveillance_renforcee",
            value_set=["Oui", "Non"],
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToNotMatchRegex,
            "Holder name has no leading space",
            column="titulaires",
            regex=r"^\s",
            mostly=0.0,
        ),
        "validity",
        'Every one of the 15,845 holder names starts with a space (" PHARMA DEVELOPPEMENT").',
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToNotMatchRegex,
            "Pharmaceutical form has no leading space",
            column="forme_pharmaceutique",
            regex=r"^\s",
            mostly=0.92,
        ),
        "validity",
        "1,124 pharmaceutical forms (7.1 %) start with a space, mostly homeopathic kits.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToNotMatchRegex,
            "Name has no double space",
            column="denomination",
            regex=r"  ",
            mostly=0.998,
        ),
        "validity",
        "18 medicine names contain a double space.",
    )
    suites.append(s)

    s = Suite("specialites_rules", "quality.specialites")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "A European number is given if and only if the procedure is centralised",
            column="eu_number_matches_procedure",
            value_set=[True],
        ),
        "consistency",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Authorisation date is not in the future",
            column="date_amm_not_in_future",
            value_set=[True],
        ),
        "timeliness",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Every medicine has its composition",
            column="has_composition",
            value_set=[True],
            mostly=0.9995,
        ),
        "referential integrity",
        "2 medicines have no composition.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Every medicine has at least one box (presentation)",
            column="has_presentation",
            value_set=[True],
            mostly=0.92,
        ),
        "referential integrity",
        "1,237 medicines (7.8 %) have no presentation in the presentations file.",
    )
    suites.append(s)

    # ------------------------------------------------------------------ presentations (boxes, prices)
    s = Suite("presentations", "raw.presentations")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Every line has the 13 fields of the official description",
            column="field_count",
            value_set=[13],
        ),
        "validity",
    )
    s.add(_e(gxe.ExpectColumnValuesToMatchRegex, "CIS code has 8 digits", column="cis", regex=CIS), "validity")
    s.add(_e(gxe.ExpectColumnValuesToMatchRegex, "CIP7 code has 7 digits", column="cip7", regex=r"^\d{7}$"), "validity")
    s.add(_e(gxe.ExpectColumnValuesToBeUnique, "CIP7 code is unique", column="cip7"), "uniqueness")
    s.add(
        _e(
            gxe.ExpectColumnValuesToMatchRegex,
            "CIP13 is a French medicine barcode (34009 + 8 digits)",
            column="cip13",
            regex=r"^34009\d{8}$",
        ),
        "validity",
    )
    s.add(_e(gxe.ExpectColumnValuesToBeUnique, "CIP13 code is unique", column="cip13"), "uniqueness")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Presentation status is active or repealed",
            column="statut_presentation",
            value_set=["Présentation active", "Présentation abrogée"],
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Approval for hospitals is oui, non or inconnu",
            column="agrement_collectivites",
            value_set=["oui", "non", "inconnu"],
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToMatchRegex,
            "Prices are written with 2 decimals (French format)",
            column="prix_medicament",
            regex=r"^\d{1,3}(,\d{3})*,\d{2}$",
        ),
        "validity",
        '507 prices above 999 € use a comma for thousands AND decimals ("1,234,56"): '
        "only the last comma is the decimal separator.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToMatchRegex,
            "Reimbursement rate is written like 65%",
            column="taux_remboursement",
            regex=r"^\d{2,3}%$",
            mostly=0.80,
        ),
        "validity",
        '2,589 of the 13,648 rates (19 %) are written "65 %" with a space, the others "65%".',
    )
    suites.append(s)

    s = Suite("presentations_rules", "quality.presentations")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "CIP13 has a valid EAN-13 check digit",
            column="cip13_check_digit_valid",
            value_set=[True],
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "CIP13 contains the CIP7 code",
            column="cip13_contains_cip7",
            value_set=[True],
        ),
        "consistency",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "A box has a price if and only if it is reimbursed",
            column="price_if_and_only_if_reimbursed",
            value_set=[True],
        ),
        "consistency",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Public price = medicine price + dispensing fee",
            column="public_price_adds_up",
            value_set=[True],
            mostly=0.9995,
        ),
        "consistency",
        "5 boxes have a public price that is not the medicine price plus the dispensing fee.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Reimbursement rate is 15, 30, 65 or 100 %",
            column="rate_is_an_official_rate",
            value_set=[True],
            mostly=0.9995,
        ),
        "validity",
        "4 boxes are reimbursed at 35 %, which is not one of the national rates.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "The box belongs to a medicine of the medicines file",
            column="medicine_exists",
            value_set=[True],
            mostly=0.9995,
        ),
        "referential integrity",
        "4 boxes point to a CIS code that is not in the medicines file.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Marketing declaration date is not in the future",
            column="declaration_not_in_future",
            value_set=[True],
            mostly=0.9999,
        ),
        "timeliness",
        "1 box has a marketing declaration dated in the future.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "A marketed box does not belong to a medicine marked not marketed",
            column="marketing_status_consistent",
            value_set=[True],
            mostly=0.999,
        ),
        "consistency",
        '18 boxes are declared marketed while their medicine is marked "Non commercialisée".',
    )
    suites.append(s)

    # ------------------------------------------------------------------ compositions
    s = Suite("compositions", "raw.compositions")
    s.add(
        _e(gxe.ExpectColumnValuesToBeInSet, "Every line has the 8 fields", column="field_count", value_set=[8]),
        "validity",
    )
    s.add(_e(gxe.ExpectColumnValuesToMatchRegex, "CIS code has 8 digits", column="cis", regex=CIS), "validity")
    s.add(
        _e(gxe.ExpectColumnValuesToMatchRegex, "Substance code is numeric", column="code_substance", regex=r"^\d+$"),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Component nature is SA (active substance) or FT (therapeutic fraction)",
            column="nature_composant",
            value_set=["SA", "FT"],
        ),
        "validity",
        'The official description says therapeutic fractions are coded "ST"; the data uses "FT" (5,515 rows).',
    )
    s.add(
        _e(gxe.ExpectColumnValuesToNotBeNull, "Dosage is filled in", column="dosage", mostly=0.91),
        "completeness",
        "2,843 compositions (8.8 %) have no dosage.",
    )
    suites.append(s)

    s = Suite("compositions_rules", "quality.compositions")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "The composition belongs to a known medicine",
            column="medicine_exists",
            value_set=[True],
        ),
        "referential integrity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "A substance code always has the same name",
            column="one_name_per_substance_code",
            value_set=[True],
            mostly=0.74,
        ),
        "consistency",
        "8,275 composition rows (26 %) use a substance code that appears under several names.",
    )
    suites.append(s)

    # ------------------------------------------------------------------ HAS opinions
    for avis, values in (
        (
            "avis_smr",
            [
                "Important",
                "Modéré",
                "Faible",
                "Insuffisant",
                "Commentaires",
                "Non précisé",
                "Important conditionnel",
                "Modéré conditionnel",
                "Faible conditionnel",
            ],
        ),
        (
            "avis_asmr",
            ["I", "II", "III", "IV", "V", "Commentaires sans chiffrage de l'ASMR", "V dans l'attente de données"],
        ),
    ):
        value_column = "valeur_smr" if avis == "avis_smr" else "valeur_asmr"
        s = Suite(avis, f"raw.{avis}")
        s.add(
            _e(gxe.ExpectColumnValuesToBeInSet, "Every line has the 6 fields", column="field_count", value_set=[6]),
            "validity",
        )
        s.add(_e(gxe.ExpectColumnValuesToMatchRegex, "CIS code has 8 digits", column="cis", regex=CIS), "validity")
        s.add(
            _e(
                gxe.ExpectColumnValuesToMatchRegex,
                "HAS file code is CT-<number>",
                column="code_dossier_has",
                regex=r"^CT-\d+$",
            ),
            "validity",
        )
        s.add(
            _e(gxe.ExpectColumnValuesToMatchRegex, "Opinion date is YYYYMMDD", column="date_avis", regex=DATE_ISO),
            "validity",
        )
        s.add(
            _e(
                gxe.ExpectColumnValuesToBeInSet, "Opinion value is a known value", column=value_column, value_set=values
            ),
            "validity",
        )
        suites.append(s)

    s = Suite("avis_rules", "quality.avis")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Opinion date is between 2002 and today",
            column="date_in_range",
            value_set=[True],
        ),
        "timeliness",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Every opinion has a link to the full opinion",
            column="has_link_to_opinion",
            value_set=[True],
            mostly=0.85,
        ),
        "referential integrity",
        "3,623 opinions (1,594 SMR + 2,029 ASMR) have no link in the links file.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "The opinion concerns a medicine of the database",
            column="medicine_exists",
            value_set=[True],
            mostly=0.74,
        ),
        "referential integrity",
        "6,488 opinions concern medicines no longer in the database (by design: the database keeps "
        "medicines stopped for less than 2 years, the HAS keeps every opinion since 2002).",
    )
    suites.append(s)

    s = Suite("liens_avis_ct", "raw.liens_avis_ct")
    s.add(
        _e(
            gxe.ExpectColumnValuesToMatchRegex,
            "HAS file code is CT-<number>",
            column="code_dossier_has",
            regex=r"^CT-\d+$",
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToMatchRegex,
            "Link goes to the HAS website (https)",
            column="lien",
            regex=r"^https://www\.has-sante\.fr/",
        ),
        "validity",
    )
    s.add(
        _e(gxe.ExpectColumnValuesToBeUnique, "One link per HAS file", column="code_dossier_has", mostly=0.996),
        "uniqueness",
        "16 HAS files have two different links.",
    )
    suites.append(s)

    # ------------------------------------------------------------------ generics
    s = Suite("groupes_generiques", "raw.groupes_generiques")
    s.add(
        _e(gxe.ExpectColumnValuesToBeInSet, "Every line has the 5 fields", column="field_count", value_set=[5]),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Generic type is 0, 1, 2 or 4 (official list)",
            column="type_generique",
            value_set=["0", "1", "2", "4"],
        ),
        "validity",
    )
    s.add(_e(gxe.ExpectColumnValuesToMatchRegex, "CIS code has 8 digits", column="cis", regex=CIS), "validity")
    suites.append(s)

    s = Suite("groupes_generiques_rules", "quality.groupes_generiques")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeBetween,
            "A generic group has exactly one originator (princeps)",
            column="princeps_count",
            min_value=1,
            max_value=1,
            mostly=0.91,
        ),
        "consistency",
        "11 generic groups have no originator and 130 have several.",
    )
    suites.append(s)

    # ------------------------------------------------------------------ prescription conditions
    s = Suite("conditions_prescription", "raw.conditions_prescription")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Every line has the 2 fields",
            column="field_count",
            value_set=[2],
            mostly=0.9998,
        ),
        "validity",
        "3 empty lines: a condition ends with two carriage returns, which creates a fake extra line.",
    )
    s.add(
        _e(gxe.ExpectColumnValuesToMatchRegex, "CIS code has 8 digits", column="cis", regex=CIS, mostly=0.9998),
        "validity",
        "The 3 fake lines contain only a carriage return instead of a CIS code.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToNotMatchRegex,
            "Condition contains no hidden control character",
            column="condition",
            regex=r"[\r\n\t]",
            mostly=0.9998,
        ),
        "validity",
        "3 conditions end with a hidden carriage return.",
    )
    suites.append(s)

    # ------------------------------------------------------------------ shortages
    s = Suite("disponibilite", "raw.disponibilite")
    s.add(
        _e(gxe.ExpectColumnValuesToBeInSet, "Every line has the 8 fields", column="field_count", value_set=[8]),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Status code is 1 to 4",
            column="code_statut",
            value_set=["1", "2", "3", "4"],
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnPairValuesToBeInSet,
            "Status label matches the status code",
            column_A="code_statut",
            column_B="libelle_statut",
            value_pairs_set=[
                ("1", "Rupture de stock"),
                ("2", "Tension d'approvisionnement"),
                ("3", "Arrêt de commercialisation"),
                ("4", "Remise à disposition"),
            ],
        ),
        "consistency",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToMatchRegex,
            "Link goes to the ANSM website",
            column="lien",
            regex=r"^https://ansm\.sante\.fr/",
        ),
        "validity",
    )
    suites.append(s)

    s = Suite("disponibilite_rules", "quality.disponibilite")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "A back-in-stock date is given if and only if the status is 4",
            column="back_in_stock_date_iff_status_4",
            value_set=[True],
        ),
        "consistency",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "The start of a shortage is not after its last update",
            column="start_not_after_update",
            value_set=[True],
            mostly=0.93,
        ),
        "consistency",
        "47 shortages start after their last update date.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "The shortage concerns a medicine of the database",
            column="medicine_exists",
            value_set=[True],
            mostly=0.96,
        ),
        "referential integrity",
        "26 shortages concern a CIS code that is not in the medicines file.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "The box named in the shortage exists",
            column="presentation_exists",
            value_set=[True],
            mostly=0.998,
        ),
        "referential integrity",
        "1 shortage names a CIP13 that is not in the presentations file.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "The shortage does not start in the future",
            column="start_not_in_future",
            value_set=[True],
            mostly=0.998,
        ),
        "timeliness",
        "1 shortage starts in the future.",
    )
    suites.append(s)

    # ------------------------------------------------------------------ medicines of major therapeutic interest
    s = Suite("mitm", "raw.mitm")
    s.add(
        _e(gxe.ExpectColumnValuesToBeInSet, "Every line has the 7 fields", column="field_count", value_set=[7]),
        "validity",
    )
    s.add(_e(gxe.ExpectColumnValuesToBeUnique, "CIS code is unique", column="cis"), "uniqueness")
    s.add(
        _e(
            gxe.ExpectColumnValuesToMatchRegex,
            "ATC code has the WHO format (e.g. A02BA01)",
            column="code_atc",
            regex=r"^[A-Z]\d{2}([A-Z]([A-Z](\d{2})?)?)?$",
        ),
        "validity",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToMatchRegex,
            "Publication date is DD/MM/YYYY",
            column="date_publication",
            regex=DATE_FR,
        ),
        "validity",
    )
    s.add(
        _e(gxe.ExpectColumnValuesToMatchRegex, "Link uses https", column="lien", regex=r"^https://", mostly=0.0),
        "validity",
        "All 7,855 links use http instead of https.",
    )
    suites.append(s)

    s = Suite("mitm_rules", "quality.mitm")
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "The link points to the medicine's own page",
            column="link_points_to_itself",
            value_set=[True],
        ),
        "consistency",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "The medicine exists in the medicines file",
            column="medicine_exists",
            value_set=[True],
            mostly=0.9995,
        ),
        "referential integrity",
        "1 medicine of major therapeutic interest is not in the medicines file.",
    )
    s.add(
        _e(
            gxe.ExpectColumnValuesToBeInSet,
            "Same name as in the medicines file",
            column="same_name_as_in_base",
            value_set=[True],
            mostly=0.995,
        ),
        "consistency",
        "32 medicines have a different name in the MITM list and in the medicines file.",
    )
    suites.append(s)

    return suites
