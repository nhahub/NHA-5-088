# Tests for the assistant API.
# They need the model files (ML_OUTPUT_DIR) and flights_v1.parquet (EXPORTS_DIR) from .env,
# so they are skipped on a computer (or in CI) that does not have them.
# The /ask tests do not call the language model: its answer is faked.
# Run from the top of the repo: pytest assistant/tests -v

import sys
from pathlib import Path

import pytest

repo_root = Path(__file__).resolve().parents[2]
settings = {}
if (repo_root / ".env").exists():
    for line in (repo_root / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            settings[key.strip()] = value.strip()

model_file = Path(settings.get("ML_OUTPUT_DIR", "missing")) / "delay_model.txt"
parquet_file = Path(settings.get("EXPORTS_DIR", "missing")) / "flights_v1.parquet"
if not model_file.exists() or not parquet_file.exists():
    pytest.skip("model or flights_v1.parquet not found on this computer", allow_module_level=True)

# the API packages must be installed (pip install -r requirements.txt)
pytest.importorskip("fastapi")
pytest.importorskip("lightgbm")

sys.path.insert(0, str(repo_root))  # so that "import assistant.api" works

from fastapi.testclient import TestClient  # noqa: E402

import assistant.api as api  # noqa: E402

client = TestClient(api.app)
EXAMPLE = {"carrier_code": "WN", "origin_code": "ATL", "dest_code": "MCO", "date": "2025-12-20", "dep_hour": 19}


def test_health():
    answer = client.get("/health").json()
    assert answer["status"] == "ok"
    assert answer["features"] == 40
    assert answer["flights"] == 3_554_937


def test_predict_known_flight():
    response = client.post("/predict", json=EXAMPLE)
    assert response.status_code == 200
    flight = response.json()["flights"][0]
    assert 0 <= flight["delay_probability"] <= 1
    assert flight["prediction"] in ("delayed", "on time")


def test_codes_are_not_case_sensitive():
    lower = dict(EXAMPLE, carrier_code="wn", origin_code="atl", dest_code="mco")
    assert client.post("/predict", json=lower).json() == client.post("/predict", json=EXAMPLE).json()


def test_unknown_code_is_error_400():
    assert client.post("/predict", json=dict(EXAMPLE, carrier_code="XX")).status_code == 400
    assert client.post("/predict", json=dict(EXAMPLE, origin_code="ZZZ")).status_code == 400
    assert client.post("/predict", json=dict(EXAMPLE, dep_hour=25)).status_code == 400


def test_flight_not_in_data_is_error_404():
    assert client.post("/predict", json=dict(EXAMPLE, date="2026-12-20")).status_code == 404


def test_same_answer_as_the_model_notebook():
    # the API prepares the columns the same way as ml/notebooks/02_model.ipynb:
    # on a December sample, ROC-AUC must be close to the 0.817 of the saved model
    import pandas as pd
    from sklearn.metrics import roc_auc_score

    december = api.flights[api.flights["full_date"] >= "2025-12-01"].dropna(subset=["is_arr_delayed_15"])
    sample = december.sample(20_000, random_state=1)
    rows = sample[api.meta["features"]].copy()
    for c in api.meta["features"]:
        if c in api.meta["categorical_features"]:
            rows[c] = rows[c].astype("category")
        elif c in ["is_weekend", "is_holiday"]:
            rows[c] = rows[c].map({True: 1.0, False: 0.0}).astype("float32")
        else:
            rows[c] = pd.to_numeric(rows[c], errors="coerce").astype("float32")
    auc = roc_auc_score(sample["is_arr_delayed_15"].astype(int), api.model.predict(rows))
    assert auc > 0.79


# ---------- /ask: needs PostgreSQL running; the language model is faked ----------

def database_is_up():
    try:
        import psycopg2
        psycopg2.connect(host=settings.get("POSTGRES_HOST", "localhost"), port=settings.get("POSTGRES_PORT", "5432"),
                         dbname=settings.get("POSTGRES_DB", "flightlens"), user="powerbi_reader",
                         password=settings.get("READER_PASSWORD", ""), connect_timeout=3).close()
        return True
    except Exception:
        return False


class FakeAnswer:
    def __init__(self, sql):
        self.status_code = 200
        self.sql = sql

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self.sql}]}}]}


@pytest.mark.skipif(not database_is_up(), reason="PostgreSQL is not running")
def test_ask_runs_a_select(monkeypatch):
    monkeypatch.setitem(api.settings, "LLM_API_KEY", "fake")
    monkeypatch.setattr(api.requests, "post", lambda *a, **k: FakeAnswer(
        "```sql\nSELECT count(*) AS flights FROM gold.vw_flights;\n```"))
    answer = client.post("/ask", json={"question": "How many flights are there?"}).json()
    assert answer["sql"] == "SELECT count(*) AS flights FROM gold.vw_flights"
    assert answer["rows"][0]["flights"] == 3_554_937


@pytest.mark.skipif(not database_is_up(), reason="PostgreSQL is not running")
@pytest.mark.parametrize("bad_sql", ["DROP VIEW gold.vw_flights",
                                     "SELECT 1; DELETE FROM gold.fact_flights",
                                     "WITH x AS (DELETE FROM gold.fact_flights RETURNING *) SELECT * FROM x"])
def test_ask_refuses_anything_but_one_select(monkeypatch, bad_sql):
    monkeypatch.setitem(api.settings, "LLM_API_KEY", "fake")
    monkeypatch.setattr(api.requests, "post", lambda *a, **k: FakeAnswer(bad_sql))
    assert client.post("/ask", json={"question": "anything"}).status_code == 400


@pytest.mark.skipif(not database_is_up(), reason="PostgreSQL is not running")
def test_reader_cannot_read_tables(monkeypatch):
    # even a SELECT on a table (not a view) fails, because powerbi_reader can read the views only
    monkeypatch.setitem(api.settings, "LLM_API_KEY", "fake")
    monkeypatch.setattr(api.requests, "post", lambda *a, **k: FakeAnswer("SELECT * FROM gold.fact_flights LIMIT 1"))
    assert client.post("/ask", json={"question": "anything"}).status_code == 400
