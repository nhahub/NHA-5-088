"""Shared setup for the Gold tests.

The database tests read the user and passwords from .env at the top of the repo,
the same file every notebook uses. If the database is not running, those tests are skipped.
"""
from pathlib import Path

import pytest

WAREHOUSE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = WAREHOUSE_DIR.parent
POSTGRES_ENV = REPO_DIR / ".env"


def read_env_file(path):
    settings = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            settings[key.strip()] = value.strip()
    return settings


def _connect(user_key, password_key):
    psycopg2 = pytest.importorskip("psycopg2")
    if not POSTGRES_ENV.exists():
        pytest.skip(f"{POSTGRES_ENV} not found")
    env = read_env_file(POSTGRES_ENV)
    user = env[user_key] if user_key in env else user_key
    try:
        return psycopg2.connect(host=env.get("POSTGRES_HOST", "localhost"), port=env.get("POSTGRES_PORT", "5432"),
                                dbname=env.get("POSTGRES_DB", "flightlens"),
                                user=user, password=env[password_key], connect_timeout=5)
    except psycopg2.OperationalError as exc:
        pytest.skip(f"PostgreSQL is not reachable (start Docker and flightlens-pg): {exc}")


@pytest.fixture(scope="session")
def db():
    conn = _connect("POSTGRES_USER", "POSTGRES_PASSWORD")
    conn.autocommit = True
    yield conn
    conn.close()


@pytest.fixture(scope="session")
def reader_db():
    conn = _connect("powerbi_reader", "READER_PASSWORD")
    conn.autocommit = True
    yield conn
    conn.close()


def scalar(conn, sql, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()[0]
