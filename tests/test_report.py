"""The whole run, end to end, and the report it produces."""

import json

from bdpm import run
from bdpm.sources import REPORTS_DIR


def test_full_run_on_the_reference_produces_the_report(conn):
    extracted = run.step_extract("reference")
    files = run.step_check_files(**extracted)
    loaded = run.step_load(**extracted)
    validation = run.step_validate(extracted["snapshot"])
    comparison = run.step_compare(extracted["snapshot"])
    report = run.step_report()

    assert files["files"] == 10
    assert loaded["specialites"] == 15_845
    assert validation == {"success": True, "expectations": 83, "failed": 0}
    assert comparison is None  # nothing to compare when checking the reference itself
    html = (REPORTS_DIR / "index.html").read_text(encoding="utf-8")
    assert report.endswith("index.html")
    assert "83 / 83" in html
    assert "No alert" in html
    assert "1,237 medicines (7.8 %) have no presentation" in html
    assert (REPORTS_DIR / "data-docs" / "index.html").exists()


def test_results_are_saved_as_json(conn):
    results = json.loads((REPORTS_DIR / "gx_results.json").read_text(encoding="utf-8"))
    assert results["snapshot"] == "2026-11"
    assert {"suite", "description", "dimension", "unexpected_count", "mostly"} <= results["results"][0].keys()
