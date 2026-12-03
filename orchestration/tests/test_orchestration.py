"""Checks for the orchestration setup. Run with: pytest orchestration/tests"""
import json
import re
from pathlib import Path

import pytest

ORCHESTRATION_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = ORCHESTRATION_DIR.parent
DAGS_DIR = REPO_DIR / "ingestion" / "dags"
NOTEBOOKS = sorted(p for folder in ["ingestion", "spark", "warehouse/notebooks"]
                   for p in (REPO_DIR / folder).glob("*.ipynb"))


def env_example_keys():
    text = (REPO_DIR / ".env.example").read_text(encoding="utf-8")
    return [line.split("=", 1)[0].strip() for line in text.splitlines()
            if "=" in line and not line.strip().startswith("#")]


def test_dags_load_without_errors():
    """Every DAG in ingestion/dags must import. Skipped while the folder has no DAG."""
    if not list(DAGS_DIR.glob("*.py")):
        pytest.skip("no DAG in ingestion/dags yet")
    pytest.importorskip("airflow")
    from airflow.dag_processing.dagbag import DagBag

    bag = DagBag(dag_folder=str(DAGS_DIR))
    assert bag.import_errors == {}
    assert bag.dags, "no DAG found"


def test_compose_sets_every_data_folder_for_the_container():
    """Each *_DIR setting of .env must get a container path in docker-compose.yml."""
    compose = (ORCHESTRATION_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    folders = [key for key in env_example_keys() if key.endswith("_DIR") and key != "DATA_DIR"]
    assert folders
    missing = [key for key in folders if not re.search(rf"^\s+{key}: /(data|opt/flightlens)/", compose, re.M)]
    assert missing == []


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_reads_settings_the_same_way(path):
    """Every notebook reads .env and lets environment variables (Docker, Airflow) win."""
    nb = json.loads(path.read_text(encoding="utf-8"))
    code = "\n".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")
    assert '(repo_root / ".env.example")' in code
    assert "key in os.environ" in code
    assert "google.colab" not in code and "/content/drive" not in code
