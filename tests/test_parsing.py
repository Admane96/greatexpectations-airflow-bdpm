"""The typed (clean) layer: French prices, dates and barcodes are converted correctly."""

import pytest


@pytest.mark.parametrize(
    ("text", "expected"),
    [("24,34", "24.34"), ("1,02", "1.02"), ("1,234,56", "1234.56"), ("66,596,25", "66596.25"), ("0,00", "0.00")],
)
def test_french_price_is_converted_to_a_number(scalar, text, expected):
    """Only the LAST comma is the decimal separator: "1,234,56" is 1234.56, not an error or 1.23."""
    sql = "SELECT NULLIF(replace(regexp_replace(%s, ',(?=.*,)', '', 'g'), ',', '.'), '')::NUMERIC(12, 2)::TEXT"
    assert scalar(sql, text) == expected


def test_every_published_price_is_converted(scalar):
    """No price is lost by the conversion: every price written in the file is a number in the clean view."""
    lost = scalar(
        "SELECT COUNT(*) FROM raw.presentations r JOIN clean.presentations c USING (snapshot, cip13) "
        "WHERE r.snapshot = '2026-11' AND r.prix_medicament IS NOT NULL AND c.prix_medicament IS NULL"
    )
    assert lost == 0


def test_most_expensive_box_is_read_with_its_thousands(scalar):
    assert str(scalar("SELECT MAX(prix_medicament) FROM clean.presentations WHERE snapshot = '2026-11'")) == "66596.25"


def test_reimbursement_rates_are_harmonised_in_the_clean_view(scalar):
    """'65 %' and '65%' are the same rate: after cleaning, only one spelling remains."""
    rates = scalar(
        "SELECT string_agg(DISTINCT taux_remboursement, ',' ORDER BY taux_remboursement) "
        "FROM clean.presentations WHERE snapshot = '2026-11'"
    )
    assert rates == "100%,15%,30%,35%,65%"


@pytest.mark.parametrize(
    ("code", "valid"),
    [("3400949497294", True), ("3400949497295", False), ("340094949729", False), ("34009494972AB", False)],
    ids=["real CIP13", "wrong check digit", "12 digits", "letters"],
)
def test_ean13_check_digit_function(scalar, code, valid):
    assert scalar("SELECT quality.ean13_is_valid(%s)", code) is valid


def test_dates_are_converted(scalar):
    assert str(scalar("SELECT MIN(date_amm) FROM clean.specialites WHERE snapshot = '2026-11'")) > "1900-01-01"
    assert scalar("SELECT COUNT(*) FROM clean.avis_smr WHERE snapshot = '2026-11' AND date_avis IS NULL") == 0
