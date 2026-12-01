"""Test setup: run the real SQL pipeline on the synthetic fixture, in its own database.

The tests never touch the project database (POSTGRES_DB in .env, normally `ais`).
They create a separate database, ais_test, inside the same Docker container, run the
same numbered SQL files as the Makefile in the same order, and drop nothing else.

Requires the database container to be running: `make up`.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "tests"))

import dbutil  # noqa: E402
import make_fixture  # noqa: E402

TEST_DB = "ais_test"
GAP_A, GAP_B, TRIP_GAP, MAX_KN = 10, 30, 30, 60     # the Makefile defaults


class Database:
    """Runs psql inside the container against one database."""

    def __init__(self, user: str, dbname: str) -> None:
        self.base = ["docker", "compose", "exec", "-T", "db", "psql", "-X", "-q",
                     "-v", "ON_ERROR_STOP=1", "-U", user, "-d", dbname]

    def psql(self, args: list[str], stdin: Path | None = None) -> str:
        handle = stdin.open("rb") if stdin else None
        try:
            proc = subprocess.run([*self.base, *args], cwd=REPO_ROOT, stdin=handle,
                                  capture_output=True)
        finally:
            if handle:
                handle.close()
        if proc.returncode != 0:
            raise RuntimeError(f"psql failed ({' '.join(args)}):\n{proc.stderr.decode('utf-8', 'replace')}")
        return proc.stdout.decode("utf-8")

    def file(self, name: str, variables: dict[str, object] | None = None,
             stdin: Path | None = None) -> str:
        """Run sql/<name> (the folder is mounted at /sql in the container)."""
        args: list[str] = []
        for key, value in (variables or {}).items():
            args += ["-v", f"{key}={value}"]
        return self.psql([*args, "-f", f"/sql/{name}"], stdin=stdin)

    def scalar(self, sql: str) -> str:
        return self.psql(["-A", "-t", "-c", sql]).strip()

    def rows(self, sql: str) -> list[list[str]]:
        out = self.psql(["-A", "-t", "-F", "|", "-c", sql]).strip()
        return [line.split("|") for line in out.splitlines()] if out else []


@pytest.fixture(scope="session")
def db() -> Database:
    """A fresh ais_test database with the whole pipeline run on the fixture file."""
    env = dbutil.read_env()
    user = env.get("POSTGRES_USER", "ais")
    admin = Database(user, "postgres")
    try:
        admin.psql(["-c", f"DROP DATABASE IF EXISTS {TEST_DB}"])
    except (RuntimeError, OSError) as exc:
        pytest.exit(f"Cannot reach the database container. Run `make up` first.\n{exc}", returncode=2)
    admin.psql(["-c", f"CREATE DATABASE {TEST_DB}"])

    test = Database(user, TEST_DB)
    test.file("00_extensions.sql")
    test.file("10_staging.sql", stdin=make_fixture.FIXTURE)
    # make clean
    test.file("20_clean_typed.sql")
    test.file("21_rule_exact_duplicates.sql")
    test.file("22_rule_non_vessel.sql")
    test.file("23_rule_invalid_mmsi.sql")
    test.file("24_rule_outside_area.sql")
    test.file("25_rule_same_ship_same_second.sql")
    test.file("26_rule_position_jumps.sql", {"max_kn": MAX_KN})
    # make trips
    test.file("30_mobilitydb_check.sql")
    test.file("31_trips.sql", {"gap": GAP_A})
    test.file("31_trips.sql", {"gap": GAP_B})
    # make star
    test.file("40_star_schema.sql")
    test.file("41_star_etl.sql", {"trip_gap": TRIP_GAP})

    yield test
    # Set KEEP_TEST_DB=1 to keep ais_test afterwards and look at it with psql.
    if not os.environ.get("KEEP_TEST_DB"):
        admin.psql(["-c", f"DROP DATABASE IF EXISTS {TEST_DB}"])
