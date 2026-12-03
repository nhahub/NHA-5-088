"""Checks that the Silver notebooks run on any team member's PC and hold no secrets or outputs.
No Spark and no data are needed: the notebooks are read as text.
Run from the top of the repo: pytest spark/tests -v
"""
import json
import re
from pathlib import Path

import pytest

SPARK_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SPARK_DIR.parent

NOTEBOOKS = sorted(SPARK_DIR.glob("*.ipynb"))
FIXED_PATH = re.compile(r"[A-Za-z]:[/\\](Users|Projects|Downloads)", re.IGNORECASE)


def code_cells(path):
    nb = json.loads(path.read_text(encoding="utf-8"))
    return [c for c in nb["cells"] if c["cell_type"] == "code"]


def notebook_code(path):
    return "\n".join("".join(c["source"]) for c in code_cells(path))


def env_example_keys():
    return [line.split("=", 1)[0].strip()
            for line in (REPO_DIR / ".env.example").read_text(encoding="utf-8").splitlines()
            if "=" in line and not line.strip().startswith("#")]


def test_both_notebooks_are_here():
    assert [p.name for p in NOTEBOOKS] == ["02_silver_transformation.ipynb", "02b_silver_quality.ipynb"]


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_every_setting_the_notebook_reads_is_in_env_example(path):
    used = set(re.findall(r"settings(?:\.get)?[\[(]\s*[\"']([A-Z_]+)", notebook_code(path)))
    assert used, "the notebook should read its folders from .env"
    assert sorted(used - set(env_example_keys())) == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_has_no_fixed_folder(path):
    assert FIXED_PATH.findall(notebook_code(path)) == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_has_no_password(path):
    assert re.search(r"password\s*=\s*['\"][^'\"]+['\"]", notebook_code(path).lower()) is None


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_does_not_use_colab(path):
    # everyone runs the notebooks locally in VS Code (CONTRIBUTING.md)
    code = notebook_code(path)
    assert "google.colab" not in code and "drive.mount" not in code


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_outputs_are_cleared(path):
    assert [c.get("execution_count") for c in code_cells(path) if c.get("outputs")] == []


def test_silver_writes_where_quality_reads():
    # 02b reads the Silver table that 02 writes, so both must use SILVER_DIR
    transform, quality = (notebook_code(p) for p in NOTEBOOKS)
    assert "SILVER_DIR" in transform and "SILVER_DIR" in quality
    assert "SILVER_QUARANTINE_DIR" in quality
