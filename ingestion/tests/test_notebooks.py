"""Checks that the ingestion notebooks run on any team member's PC and hold no secrets or outputs."""
import json
import re
from pathlib import Path

import pytest

INGESTION_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = INGESTION_DIR.parent

NOTEBOOKS = sorted(INGESTION_DIR.glob("*.ipynb"))
REQUIRED_SETTINGS = ["RAW_DIR", "BRONZE_DIR", "WEATHER_DIR", "LOOKUPS_DIR", "SPARK_DRIVER_MEMORY"]
FIXED_PATH = re.compile(r"[A-Za-z]:[/\\](Users|Projects|Downloads)", re.IGNORECASE)


def code_cells(path):
    nb = json.loads(path.read_text(encoding="utf-8"))
    return [c for c in nb["cells"] if c["cell_type"] == "code"]


def notebook_code(path):
    return "\n".join("".join(c["source"]) for c in code_cells(path))


def test_both_notebooks_are_here():
    assert [p.name for p in NOTEBOOKS] == ["01_bronze_ingestion.ipynb", "02_weather_ingestion.ipynb"]


def test_env_example_has_every_setting():
    keys = [line.split("=", 1)[0].strip()
            for line in (REPO_DIR / ".env.example").read_text(encoding="utf-8").splitlines()
            if "=" in line and not line.strip().startswith("#")]
    assert [k for k in REQUIRED_SETTINGS if k not in keys] == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_has_no_fixed_folder(path):
    assert FIXED_PATH.findall(notebook_code(path)) == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_has_no_password(path):
    assert re.search(r"password\s*=\s*['\"][^'\"]+['\"]", notebook_code(path).lower()) is None


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_outputs_are_cleared(path):
    assert [c.get("execution_count") for c in code_cells(path) if c.get("outputs")] == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_prints_the_line_airflow_looks_for(path):
    # the DAG marks the task failed when the executed notebook does not say this
    assert "ALL CHECKS PASSED" in notebook_code(path)
