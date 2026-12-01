"""Shared fixtures: a PostgreSQL database with the reference snapshot loaded, and its validation results."""

from __future__ import annotations

import pytest

from bdpm.extract import reference_snapshot
from bdpm.load import connect, load_snapshot, refresh_quality_tables
from bdpm.sources import FILES, REFERENCE_SNAPSHOT
from bdpm.validate import run_validation


@pytest.fixture(scope="session")
def conn():
    try:
        connection = connect()
    except Exception as error:  # noqa: BLE001 - any connection problem: clear message instead of 100 errors
        pytest.exit(f"PostgreSQL is not reachable ({error}). Start it (docker compose up -d) first.", returncode=4)
    load_snapshot(connection, REFERENCE_SNAPSHOT, reference_snapshot())
    # Autocommit: a test that only reads must not keep a transaction open, or it would block
    # the next step that recreates the views (CREATE OR REPLACE VIEW waits for every reader).
    connection.autocommit = True
    yield connection
    connection.close()


@pytest.fixture(scope="session")
def reference_validation(conn):
    """The reference snapshot is validated once; every expectation test reads this result."""
    success, outcomes = run_validation(REFERENCE_SNAPSHOT)
    return success, {(o.suite, o.description): o for o in outcomes}


@pytest.fixture(scope="session")
def scalar(conn):
    def run(sql: str, *params):
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()[0]

    return run


def copy_snapshot(conn, source: str, target: str) -> None:
    """Copy every raw row of a snapshot under another name (to damage it or simulate next month)."""
    with conn.cursor() as cur:
        for f in FILES:
            cur.execute(f"DELETE FROM raw.{f.table} WHERE snapshot = %s", (target,))
            columns = ", ".join(("line_number", "field_count", *f.columns))
            cur.execute(
                f"INSERT INTO raw.{f.table} (snapshot, {columns}) SELECT %s, {columns} FROM raw.{f.table} "
                "WHERE snapshot = %s",
                (target, source),
            )
    conn.commit()


def drop_snapshot(conn, snapshot: str) -> None:
    with conn.cursor() as cur:
        for f in FILES:
            cur.execute(f"DELETE FROM raw.{f.table} WHERE snapshot = %s", (snapshot,))
        refresh_quality_tables(cur)
    conn.commit()
