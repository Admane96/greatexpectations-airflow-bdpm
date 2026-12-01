"""Run the Great Expectations suites on one snapshot and build the Data Docs.

The GX project is rebuilt from code at every run (build/gx), so the expectations in Git are the
single source of truth; nothing is edited by hand in a GX folder.
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import great_expectations as gx
from great_expectations.data_context.types.base import ProgressBarsConfig

from bdpm.expectations import build_suites
from bdpm.load import dsn
from bdpm.sources import ROOT

GX_DIR = ROOT / "build" / "gx"
DATA_DOCS_DIR = GX_DIR / "gx" / "uncommitted" / "data_docs" / "local_site"

os.environ.setdefault("GX_ANALYTICS_ENABLED", "false")
logging.getLogger("great_expectations").setLevel(logging.ERROR)


@dataclass
class ExpectationOutcome:
    suite: str
    expectation: str
    description: str
    column: str | None
    dimension: str
    finding: str | None
    success: bool
    element_count: int | None
    unexpected_count: int | None
    unexpected_percent: float | None
    mostly: float | None
    observed_value: object = None
    partial_unexpected: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _sqlalchemy_url() -> str:
    url = dsn()
    return url.replace("postgresql://", "postgresql+psycopg2://", 1) if url.startswith("postgresql://") else url


def run_validation(snapshot: str, fresh: bool = True) -> tuple[bool, list[ExpectationOutcome]]:
    """Validate every suite on the rows of `snapshot`. Returns (all passed, outcomes)."""
    if fresh and GX_DIR.exists():
        shutil.rmtree(GX_DIR)
    GX_DIR.mkdir(parents=True, exist_ok=True)
    context = gx.get_context(mode="file", project_root_dir=str(GX_DIR))
    context.variables.progress_bars = ProgressBarsConfig(globally=False)
    context.variables.save()
    source = context.data_sources.add_or_update_postgres("bdpm", connection_string=_sqlalchemy_url())

    definitions = []
    for suite_spec in build_suites():
        asset = source.add_query_asset(
            name=f"{suite_spec.name} [{snapshot}]",
            query=f"SELECT * FROM {suite_spec.table} WHERE snapshot = '{snapshot}'",
        )
        batch = asset.add_batch_definition_whole_table("whole snapshot")
        suite = context.suites.add_or_update(gx.ExpectationSuite(name=suite_spec.name))
        for expectation in suite_spec.expectations:
            suite.add_expectation(expectation)  # build_suites() creates new objects at every call
        definitions.append(
            context.validation_definitions.add_or_update(
                gx.ValidationDefinition(data=batch, suite=suite, name=f"{suite_spec.name} [{snapshot}]")
            )
        )

    checkpoint = context.checkpoints.add_or_update(
        gx.Checkpoint(
            name=f"bdpm [{snapshot}]",
            validation_definitions=definitions,
            actions=[gx.checkpoint.UpdateDataDocsAction(name="update data docs")],
            result_format={"result_format": "SUMMARY", "partial_unexpected_count": 5},
        )
    )
    result = checkpoint.run()

    outcomes = []
    for validation in result.run_results.values():
        suite_name = validation.suite_name
        for item in validation.results:
            config = item.expectation_config
            kwargs = config.kwargs
            res = item.result or {}
            outcomes.append(
                ExpectationOutcome(
                    suite=suite_name,
                    expectation=config.type,
                    description=config.description or config.type,
                    column=kwargs.get("column") or kwargs.get("column_A"),
                    dimension=(config.meta or {}).get("dimension", "validity"),
                    finding=(config.meta or {}).get("finding"),
                    success=bool(item.success),
                    element_count=res.get("element_count"),
                    unexpected_count=res.get("unexpected_count"),
                    unexpected_percent=res.get("unexpected_percent"),
                    mostly=kwargs.get("mostly"),
                    observed_value=res.get("observed_value"),
                    partial_unexpected=[str(v) for v in (res.get("partial_unexpected_list") or [])][:5],
                )
            )
    return bool(result.success), outcomes


def data_docs_index() -> Path:
    return DATA_DOCS_DIR / "index.html"
