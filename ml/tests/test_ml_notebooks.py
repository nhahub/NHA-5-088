"""Checks the delay-model notebooks without training anything: no data, LightGBM or MLflow needed.
They also check that the model notebook writes every field the assistant API reads from model_meta.json.
Run from the top of the repo: pytest ml/tests -v
"""
import json
import re
from pathlib import Path

import pytest

ML_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = ML_DIR.parent

NOTEBOOKS = sorted((ML_DIR / "notebooks").glob("*.ipynb"))
MODEL_NOTEBOOK = ML_DIR / "notebooks" / "02_model.ipynb"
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
    assert [p.name for p in NOTEBOOKS] == ["01_data_check.ipynb", "02_model.ipynb"]


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_every_setting_the_notebook_reads_is_in_env_example(path):
    used = set(re.findall(r"settings(?:\.get)?[\[(]\s*[\"']([A-Z_]+)", notebook_code(path)))
    assert used, "the notebook should read its folders from .env"
    assert sorted(used - set(env_example_keys())) == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_has_no_fixed_folder(path):
    assert FIXED_PATH.findall(notebook_code(path)) == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_outputs_are_cleared(path):
    assert [c.get("execution_count") for c in code_cells(path) if c.get("outputs")] == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_keeps_the_leakage_guard(path):
    # both notebooks stop when a column known only after the flight is used as a feature
    assert "forbidden columns in the features" in notebook_code(path)


def test_split_is_by_month_not_random():
    code = notebook_code(MODEL_NOTEBOOK)
    assert "train_test_split" not in code
    assert "2025-12" in code  # December is the test month


def test_model_notebook_writes_what_the_api_reads():
    api = (REPO_DIR / "assistant" / "api.py").read_text(encoding="utf-8")
    api_reads = set(re.findall(r"meta\[[\"'](\w+)[\"']\]", api))
    assert api_reads, "assistant/api.py should read fields from model_meta.json"
    code = notebook_code(MODEL_NOTEBOOK)
    assert "model_meta.json" in code and "delay_model.txt" in code
    assert sorted(k for k in api_reads if f'"{k}":' not in code) == []
