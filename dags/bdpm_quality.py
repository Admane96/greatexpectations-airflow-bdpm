"""Monthly data quality run of the Base de données publique des médicaments.

The database is updated once a month: the DAG runs on the 25th, downloads the new version,
checks the files, loads them into PostgreSQL, validates them with Great Expectations,
compares them with the reference version and publishes the report.

Run one pass without the scheduler:
    airflow dags test bdpm_quality                         # reference snapshot (repository)
    airflow dags test bdpm_quality -c '{"source": "live"}' # official website
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.exceptions import AirflowFailException
from airflow.sdk import Param, dag, get_current_context, task

from bdpm import run

DEFAULT_ARGS = {
    "owner": "qa",
    "retries": 2,  # the official website can be slow: two more tries before failing
    "retry_delay": timedelta(minutes=5),
}


@dag(
    dag_id="bdpm_quality",
    description="Monthly data quality checks of the French public medicines database (BDPM)",
    schedule="0 6 25 * *",
    start_date=datetime(2026, 11, 1),
    catchup=False,
    default_args=DEFAULT_ARGS,
    params={"source": Param("live", enum=["reference", "live"], description="Which version to check")},
    tags=["data-quality", "great-expectations", "bdpm"],
)
def bdpm_quality():
    @task
    def extract() -> dict:
        return run.step_extract(get_current_context()["params"]["source"])

    @task
    def check_files(extracted: dict) -> dict:
        return run.step_check_files(**extracted)

    @task
    def load(extracted: dict, file_check: dict) -> dict:
        return run.step_load(**extracted)

    @task
    def validate(extracted: dict, loaded: dict) -> dict:
        return run.step_validate(extracted["snapshot"])

    @task
    def compare(extracted: dict, loaded: dict) -> dict | None:
        return run.step_compare(extracted["snapshot"])

    @task(trigger_rule="all_done")
    def report(validation: dict, comparison: dict | None) -> str:
        return run.step_report()

    @task
    def quality_gate(validation: dict, file_check: dict, comparison: dict | None) -> None:
        """Fail the run (and alert) when an expectation fails or something abnormal changed."""
        problems = []
        if not validation["success"]:
            problems.append(f"{validation['failed']} expectations failed")
        problems += [a for a in file_check["alerts"] if "wrong field count" not in a]
        if comparison:
            problems += comparison["alerts"]
        if problems:
            raise AirflowFailException("Data quality gate failed: " + "; ".join(problems))

    extracted = extract()
    file_check = check_files(extracted)
    loaded = load(extracted, file_check)
    validation = validate(extracted, loaded)
    comparison = compare(extracted, loaded)
    report(validation, comparison) >> quality_gate(validation, file_check, comparison)


bdpm_quality()
