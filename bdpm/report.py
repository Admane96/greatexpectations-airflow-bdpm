"""reports/index.html: a one-page scorecard of the run, readable without any technical knowledge."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from bdpm.sources import REFERENCE_SNAPSHOT, REPORTS_DIR, TEMPLATES_DIR

DIMENSIONS = ("completeness", "validity", "consistency", "uniqueness", "timeliness", "referential integrity")

# Problems in the official documentation itself, found while writing the expectations.
DOCUMENTATION_FINDINGS = [
    'The description says therapeutic fractions are coded "ST"; the compositions file uses "FT".',
    "For the shortages file, the text announces a CIP13 column while the data model diagram shows CIP7.",
    "The description says every file is tab-separated text, but not which encoding: two files are UTF-8, "
    "eight are Windows-1252.",
]


def _load(name: str):
    path = REPORTS_DIR / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def build_report(output: Path | None = None) -> Path:
    output = output or REPORTS_DIR / "index.html"
    gx_results = _load("gx_results.json") or {"results": [], "snapshot": "?", "success": False}
    files = _load("file_profiles.json") or {"profiles": [], "alerts": []}
    comparison = _load("comparison.json")
    results = gx_results["results"]

    by_dimension = defaultdict(list)
    for r in results:
        by_dimension[r["dimension"]].append(r)
    dimensions = [
        {"name": d, "results": by_dimension[d], "passed": sum(r["success"] for r in by_dimension[d])}
        for d in DIMENSIONS
        if by_dimension.get(d)
    ]
    findings = [r for r in results if (r["unexpected_count"] or 0) > 0 and r["finding"]]
    file_findings = []
    for p in files["profiles"]:
        if not p["ends_with_newline"]:
            file_findings.append(f"{p['file']}: the last line has no end-of-line character.")
        if p["rows_with_wrong_field_count"]:
            file_findings.append(
                f"{p['file']}: {p['rows_with_wrong_field_count']} lines do not have the "
                f"{p['expected_fields']} expected fields (lines {', '.join(map(str, p['bad_rows']))})."
            )
    encodings = defaultdict(list)
    for p in files["profiles"]:
        encodings[p["encoding"]].append(p["file"])
    if len(encodings) > 1:
        summary = "; ".join(f"{len(v)} files in {k}" for k, v in encodings.items())
        file_findings.insert(0, f"Mixed encodings: {summary}.")
    endings = {p["line_ending"] for p in files["profiles"]}
    if len(endings) > 1:
        lf = [p["file"] for p in files["profiles"] if p["line_ending"] == "LF"]
        file_findings.insert(1, f"Mixed line endings: {', '.join(lf)} uses LF (Unix), the others CRLF (Windows).")

    alerts = list(files.get("alerts", []))
    alerts = [a for a in alerts if "wrong field count" not in a]  # known, already in the findings
    if comparison:
        alerts += comparison["alerts"]
    alerts += [f"Expectation failed: {r['suite']} – {r['description']}" for r in results if not r["success"]]

    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=select_autoescape(["html"]))
    html = env.get_template("report.html.j2").render(
        generated_at=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        snapshot=gx_results["snapshot"],
        is_reference=gx_results["snapshot"] == REFERENCE_SNAPSHOT,
        total=len(results),
        passed=sum(r["success"] for r in results),
        findings=findings,
        file_findings=file_findings,
        documentation_findings=DOCUMENTATION_FINDINGS,
        files=files["profiles"],
        dimensions=dimensions,
        comparison=comparison,
        alerts=alerts,
        has_data_docs=(REPORTS_DIR / "data-docs" / "index.html").exists(),
    )
    output.parent.mkdir(exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return output
