"""Checks that the warehouse code can run on any team member's PC and holds no secrets."""
import csv
import json
import re
import subprocess
from zoneinfo import ZoneInfo

import pytest

from conftest import REPO_DIR, WAREHOUSE_DIR, read_env_file

NOTEBOOKS = sorted((WAREHOUSE_DIR / "notebooks").glob("*.ipynb")) + [REPO_DIR / "spark" / "02b_silver_quality.ipynb"]
REQUIRED_SETTINGS = ["RAW_DIR", "LOOKUPS_DIR", "SILVER_DIR", "SILVER_QUARANTINE_DIR", "GOLD_DIR"]
SETTING_READ = re.compile(r"""(?:settings|os\.environ)(?:\.get\(|\[)["']([A-Z_]+)["']""")
FIXED_PATH = re.compile(r"[A-Za-z]:[/\\](Users|Projects|Downloads)", re.IGNORECASE)


def notebook_code(path):
    nb = json.loads(path.read_text(encoding="utf-8"))
    return "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")


def test_env_example_has_every_setting():
    # every setting the notebooks read (settings["X"], settings.get("X"), os.environ["X"]) must be in .env.example
    used = set(REQUIRED_SETTINGS)
    for path in NOTEBOOKS:
        used |= set(SETTING_READ.findall(notebook_code(path)))
    settings = read_env_file(REPO_DIR / ".env.example")
    assert sorted(k for k in used if k not in settings) == []


def test_env_example_has_no_real_password():
    settings = read_env_file(REPO_DIR / ".env.example")
    for key, value in settings.items():
        if "PASSWORD" in key:
            assert value == "change-me", key


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_has_no_fixed_folder(path):
    assert FIXED_PATH.findall(notebook_code(path)) == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_has_no_password(path):
    code = notebook_code(path).lower()
    assert re.search(r"password\s*=\s*['\"][^'\"]+['\"]", code) is None


def test_airport_time_zones_are_valid():
    # 04_export_ml turns local times into UTC with this file: one row per airport, a real time zone name
    with open(REPO_DIR / "lookups" / "airport_timezones.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    codes = [r["airport_code"] for r in rows]
    assert len(codes) == len(set(codes))
    for r in rows:
        ZoneInfo(r["timezone"])  # raises if the name is not a real time zone


ALLOWED_CSV = ("lookups/", "assistant/test_questions.csv")


def repo_files():
    """Files git tracks; for a copy of the repository without git, every file in the folder."""
    result = subprocess.run(["git", "ls-files"], cwd=REPO_DIR, capture_output=True, text=True)
    if result.returncode == 0:
        return result.stdout.split()
    return [p.relative_to(REPO_DIR).as_posix() for p in REPO_DIR.rglob("*") if p.is_file()]


def test_no_env_or_data_files_tracked():
    files = repo_files()
    blocked = [f for f in files
               if (f.endswith(".csv") and not f.startswith(ALLOWED_CSV))
               or f.endswith((".env", ".parquet")) or "/data/" in f or "_delta_log" in f]
    assert blocked == []
