"""Tests of download_bts.py with small files made in the test, no BTS site."""
import importlib.util
import sys
import zipfile
from pathlib import Path

import pandas as pd
import pytest

INGESTION_DIR = Path(__file__).resolve().parents[1]


def load_script(name):
    # download_bts.py and download_weather.py are scripts in ingestion/, not a package.
    # They are loaded by path, so these tests need no conftest.py (warehouse/tests has its own).
    spec = importlib.util.spec_from_file_location(name, INGESTION_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bts = load_script("download_bts")


def make_zip(path, columns, rows=2):
    # a ZIP like the BTS one: one CSV inside, with every column as text
    data = {c: [f"{c}_{i}" for i in range(rows)] for c in columns}
    if "CRSDepTime" in data:
        data["CRSDepTime"] = ["0530"] * rows
    csv = pd.DataFrame(data).to_csv(index=False)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("On_Time_Reporting.csv", csv)
    return path


def test_32_columns_with_unique_names():
    assert len(bts.COLUMNS) == 32
    assert len(set(bts.COLUMNS.values())) == 32


def test_months_cross_the_year():
    assert list(bts.months("2025-11", "2026-02")) == [(2025, 11), (2025, 12), (2026, 1), (2026, 2)]
    assert list(bts.months("2026-01", "2026-01")) == [(2026, 1)]


def test_to_csv_keeps_the_32_columns_in_order_as_text(tmp_path):
    zp = make_zip(tmp_path / "bts.zip", list(bts.COLUMNS) + ["DivAirportLandings"])
    out = tmp_path / "flights_2025_12.csv"

    assert bts.to_csv(zp, out) == 2
    df = pd.read_csv(out, dtype=str)
    assert list(df.columns) == list(bts.COLUMNS.values())  # extra BTS column dropped, names changed
    assert (df["CRS_DEP_TIME"] == "0530").all()              # the leading zero stays
    assert not out.with_suffix(".part").exists()


def test_to_csv_refuses_a_file_with_a_missing_column(tmp_path):
    zp = make_zip(tmp_path / "bts.zip", [c for c in bts.COLUMNS if c != "ArrDelay"])
    out = tmp_path / "flights_2025_12.csv"

    with pytest.raises(ValueError, match="ArrDelay"):
        bts.to_csv(zp, out)
    assert not out.exists()


class FakeResponse:
    def __init__(self, status):
        self.status_code = status


def test_month_not_published_yet_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(bts.requests, "get", lambda *a, **k: FakeResponse(404))
    assert bts.download(2026, 10, tmp_path) is None
    assert list(tmp_path.iterdir()) == []


def test_site_down_tries_3_times_then_gives_up(tmp_path, monkeypatch):
    calls = []

    def fail(*a, **k):
        calls.append(1)
        raise bts.requests.ConnectionError("site down")

    monkeypatch.setattr(bts.requests, "get", fail)
    monkeypatch.setattr(bts.time, "sleep", lambda s: None)
    assert bts.download(2025, 12, tmp_path) is None
    assert len(calls) == bts.RETRIES
    assert list(tmp_path.iterdir()) == []


def test_rerun_skips_a_month_that_is_already_there(tmp_path, monkeypatch):
    monkeypatch.setenv("RAW_DIR", str(tmp_path))
    (tmp_path / "flights_2025_12.csv").write_text("FL_DATE\n", encoding="utf-8")

    def must_not_download(*a, **k):
        raise AssertionError("downloaded a month that already has a file")

    monkeypatch.setattr(bts, "download", must_not_download)
    assert bts.main("2025-12", "2025-12") == 0


def test_a_failed_month_is_counted(tmp_path, monkeypatch):
    # the script exits with 1 when this is not 0, so Airflow retries
    monkeypatch.setenv("RAW_DIR", str(tmp_path))
    monkeypatch.setattr(bts, "download", lambda y, m, zip_dir: None)
    assert bts.main("2026-09", "2026-10") == 2
