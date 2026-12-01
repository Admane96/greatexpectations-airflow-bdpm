"""The steps of the monthly quality run. Each step is a plain function: the Airflow DAG calls them
one task each, and the command line runs them in a row.

Run without Airflow:  python -m bdpm.run --source reference   (or --source live)
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from bdpm.compare import compare
from bdpm.extract import get_snapshot, reference_snapshot
from bdpm.fileformat import profile_file
from bdpm.load import connect, load_snapshot
from bdpm.report import build_report
from bdpm.sources import FILES, REFERENCE_SNAPSHOT, REPORTS_DIR
from bdpm.validate import DATA_DOCS_DIR, run_validation


def _save(name: str, content) -> Path:
    REPORTS_DIR.mkdir(exist_ok=True)
    path = REPORTS_DIR / name
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return path


def step_extract(source: str) -> dict:
    snapshot, folder = get_snapshot(source)
    return {"snapshot": snapshot, "folder": str(folder)}


def step_check_files(snapshot: str, folder: str) -> dict:
    """Profile the raw files and compare their format with the reference (format drift)."""
    profiles = [profile_file(Path(folder) / f.file, f).as_dict() for f in FILES]
    alerts = []
    if snapshot != REFERENCE_SNAPSHOT:
        reference = {p["file"]: p for p in (profile_file(reference_snapshot() / f.file, f).as_dict() for f in FILES)}
        for profile in profiles:
            ref = reference[profile["file"]]
            for key in ("encoding", "line_ending", "expected_fields"):
                if profile[key] != ref[key]:
                    alerts.append(f"{profile['file']}: {key} changed from {ref[key]} to {profile[key]}")
    for profile in profiles:
        if profile["rows_with_wrong_field_count"]:
            alerts.append(f"{profile['file']}: {profile['rows_with_wrong_field_count']} lines with a wrong field count")
    _save("file_profiles.json", {"snapshot": snapshot, "profiles": profiles, "alerts": alerts})
    return {"files": len(profiles), "alerts": alerts}


def step_load(snapshot: str, folder: str) -> dict:
    with connect() as conn:
        return load_snapshot(conn, snapshot, Path(folder))


def step_validate(snapshot: str) -> dict:
    success, outcomes = run_validation(snapshot)
    _save("gx_results.json", {"snapshot": snapshot, "success": success, "results": [o.as_dict() for o in outcomes]})
    return {"success": success, "expectations": len(outcomes), "failed": sum(not o.success for o in outcomes)}


def step_compare(snapshot: str) -> dict | None:
    """Compare a new version with the reference. Nothing to compare when validating the reference itself."""
    if snapshot == REFERENCE_SNAPSHOT:
        _save("comparison.json", None)
        return None
    with connect() as conn:
        if not _snapshot_loaded(conn, REFERENCE_SNAPSHOT):
            load_snapshot(conn, REFERENCE_SNAPSHOT, reference_snapshot())
        comparison = compare(conn, REFERENCE_SNAPSHOT, snapshot)
    _save("comparison.json", comparison.as_dict())
    return {"alerts": comparison.alerts}


def step_report() -> str:
    target = REPORTS_DIR / "data-docs"
    if DATA_DOCS_DIR.exists():
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(DATA_DOCS_DIR, target)
    return str(build_report())


def _snapshot_loaded(conn, snapshot: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('raw.specialites') IS NOT NULL")
        if not cur.fetchone()[0]:
            return False
        cur.execute("SELECT EXISTS (SELECT 1 FROM raw.specialites WHERE snapshot = %s)", (snapshot,))
        return cur.fetchone()[0]


def main() -> int:
    parser = argparse.ArgumentParser(description="Monthly data quality run of the BDPM")
    parser.add_argument("--source", choices=["reference", "live"], default="reference")
    args = parser.parse_args()
    extracted = step_extract(args.source)
    print("extract:", extracted)
    print("files:", step_check_files(**extracted))
    print("load:", step_load(**extracted))
    validation = step_validate(extracted["snapshot"])
    print("validate:", validation)
    print("compare:", step_compare(extracted["snapshot"]))
    print("report:", step_report())
    return 0 if validation["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
