"""The Airflow DAG: it loads without error and its structure is the intended one."""

from pathlib import Path

import pytest

DAGS_FOLDER = Path(__file__).resolve().parent.parent / "dags"


@pytest.fixture(scope="module")
def dag():
    from airflow.dag_processing.dagbag import DagBag

    bag = DagBag(dag_folder=str(DAGS_FOLDER))
    assert bag.import_errors == {}, bag.import_errors
    return bag.get_dag("bdpm_quality")


def test_dag_is_found(dag):
    assert dag is not None


def test_dag_runs_monthly_after_the_official_update(dag):
    assert dag.schedule == "0 6 25 * *"  # the 25th: the database is updated around the 20th
    assert dag.catchup is False


def test_dag_has_the_expected_tasks(dag):
    assert set(dag.task_ids) == {"extract", "check_files", "load", "validate", "compare", "report", "quality_gate"}


@pytest.mark.parametrize(
    ("task", "upstream"),
    [
        ("check_files", {"extract"}),
        ("load", {"extract", "check_files"}),
        ("validate", {"extract", "load"}),
        ("compare", {"extract", "load"}),
        ("report", {"validate", "compare"}),
        ("quality_gate", {"validate", "check_files", "compare", "report"}),
    ],
)
def test_task_dependencies(dag, task, upstream):
    assert dag.get_task(task).upstream_task_ids == upstream


def test_report_is_built_even_when_a_check_fails(dag):
    """The report is what people read when something is wrong: it must not be skipped."""
    assert dag.get_task("report").trigger_rule == "all_done"


def test_tasks_retry_before_failing(dag):
    assert all(task.retries == 2 for task in dag.tasks)


def test_source_parameter_accepts_only_reference_or_live(dag):
    assert dag.params.get_param("source").schema["enum"] == ["reference", "live"]
