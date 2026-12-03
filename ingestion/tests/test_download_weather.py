"""Tests of download_weather.py with a fake Open-Meteo, no network."""
import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

INGESTION_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = INGESTION_DIR.parent


def load_script(name):
    # download_bts.py and download_weather.py are scripts in ingestion/, not a package.
    # They are loaded by path, so these tests need no conftest.py (warehouse/tests has its own).
    spec = importlib.util.spec_from_file_location(name, INGESTION_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


dw = load_script("download_weather")


def fake_open_meteo(tz="America/New_York", cape_missing=()):
    """Answers like Open-Meteo: the time zone name, hourly data in UTC, and cape from the forecast API.

    Every hourly value is the hour number from the start of the request, so a test can tell
    which UTC hour ended up on which local hour.
    """
    calls = []

    def get_json(params, code, url=dw.API_URL):
        calls.append((url, params))
        if params.get("timezone") == "auto":
            return {"timezone": tz}
        times = pd.date_range(params["start_date"], pd.Timestamp(params["end_date"]) + pd.Timedelta(hours=23),
                              freq="h").strftime("%Y-%m-%dT%H:%M").tolist()
        if url == dw.FORECAST_URL:
            kept = [t for t in times if t not in cape_missing]
            return {"hourly": {"time": kept, "cape": [float(times.index(t)) for t in kept]}}
        return {"hourly": {"time": times, **{v: list(range(len(times))) for v in dw.HOURLY}}}

    get_json.calls = calls
    return get_json


@pytest.fixture
def open_meteo(monkeypatch):
    fake = fake_open_meteo()
    monkeypatch.setattr(dw, "get_json", fake)
    return fake


def test_summer_hours_use_daylight_saving_time(open_meteo):
    df = dw.download("JFK", 40.64, -73.78, "2025-07-01", "2025-07-01")
    assert len(df) == 24
    # midnight in New York on 1 July is 04:00 UTC (UTC-4), not 05:00 as timezone=auto would give
    assert df.loc[0, "time"] == "2025-07-01T00:00"
    assert df.loc[0, "time_utc"] == "2025-07-01T04:00"
    assert df.loc[0, "timezone"] == "America/New_York"


def test_winter_hours_are_utc_minus_5(open_meteo):
    df = dw.download("JFK", 40.64, -73.78, "2026-01-01", "2026-01-01")
    assert df.loc[0, "time"] == "2026-01-01T00:00"
    assert df.loc[0, "time_utc"] == "2026-01-01T05:00"


def test_clocks_back_day_has_01_00_twice(open_meteo):
    # 2 November 2025: the notebook keeps the first 01:00, so every airport gets 24 rows
    df = dw.download("JFK", 40.64, -73.78, "2025-11-02", "2025-11-02")
    assert len(df) == 25
    assert (df["time"] == "2025-11-02T01:00").sum() == 2


def test_cape_is_joined_by_the_utc_hour(open_meteo):
    df = dw.download("JFK", 40.64, -73.78, "2025-07-01", "2025-07-01")
    # the ERA5 values and cape come from the same UTC hour on every row
    assert (df["cape"] == df["temperature_2m"].astype(float)).all()
    assert [u for u, _ in open_meteo.calls].count(dw.FORECAST_URL) == 1


def test_an_hour_with_no_cape_stays_empty(monkeypatch):
    monkeypatch.setattr(dw, "get_json", fake_open_meteo(cape_missing={"2025-07-01T04:00"}))
    df = dw.download("JFK", 40.64, -73.78, "2025-07-01", "2025-07-01")
    assert len(df) == 24
    assert pd.isna(df.loc[0, "cape"])
    assert df["cape"].notna().sum() == 23


def test_a_failed_request_returns_none(monkeypatch):
    def no_data(params, code, url=dw.API_URL):
        return {"timezone": "America/New_York"} if params.get("timezone") == "auto" else None

    monkeypatch.setattr(dw, "get_json", no_data)
    assert dw.download("JFK", 40.64, -73.78, "2025-07-01", "2025-07-01") is None


class FakeResponse:
    status_code = 429


def test_too_many_requests_tries_3_times_then_gives_up(monkeypatch):
    calls = []
    monkeypatch.setattr(dw.requests, "get", lambda *a, **k: calls.append(1) or FakeResponse())
    monkeypatch.setattr(dw.time, "sleep", lambda s: None)
    assert dw.get_json({}, "JFK") is None
    assert len(calls) == dw.RETRIES


def test_whole_months_become_first_and_last_day():
    assert dw.full_dates("2026-01", "2026-01") == ("2026-01-01", "2026-01-31")
    assert dw.full_dates("2028-02", "2028-02") == ("2028-02-01", "2028-02-29")
    assert dw.full_dates("2025-07-01", "2025-12-31") == ("2025-07-01", "2025-12-31")


def test_month_file_name(tmp_path):
    assert dw.month_file(tmp_path, "JFK", pd.Period("2025-07", freq="M")).name == "weather_JFK_2025_07.csv"


def test_pbi_is_found_by_its_icao_code():
    # airports.csv lists Palm Beach as DJT, BTS still says PBI
    coords = dw.coordinates(REPO_DIR / "lookups", ["JFK", "PBI"])
    assert "JFK" in coords and "PBI" in coords
    lat, lon = coords["PBI"]
    assert 26 < lat < 27 and -81 < lon < -80


def write_flights(raw_dir, origin, dest):
    pd.DataFrame({"ORIGIN": [origin], "DEST": [dest]}).to_csv(raw_dir / "flights_2025_07.csv", index=False)


def test_downloads_only_the_missing_months(tmp_path, monkeypatch, open_meteo):
    monkeypatch.setenv("RAW_DIR", str(tmp_path))
    monkeypatch.setenv("LOOKUPS_DIR", str(REPO_DIR / "lookups"))
    monkeypatch.setattr(dw.time, "sleep", lambda s: None)
    write_flights(tmp_path, "JFK", "PBI")
    weather = tmp_path / "weather"
    weather.mkdir()
    (weather / "weather_JFK_2025_07.csv").write_text("already here\n", encoding="utf-8")

    assert dw.main("2025-07-01", "2025-08-31") == 0

    files = sorted(p.name for p in weather.glob("*.csv"))
    assert files == ["weather_JFK_2025_07.csv", "weather_JFK_2025_08.csv",
                     "weather_PBI_2025_07.csv", "weather_PBI_2025_08.csv"]
    assert (weather / "weather_JFK_2025_07.csv").read_text(encoding="utf-8") == "already here\n"
    # JFK: one request for August only, PBI: one request for both months (plus a day on each side in UTC)
    data_requests = [p for u, p in open_meteo.calls if u == dw.API_URL and p.get("timezone") == "GMT"]
    assert [(p["start_date"], p["end_date"]) for p in data_requests] == [
        ("2025-07-31", "2025-09-01"), ("2025-06-30", "2025-09-01")]
    aug = pd.read_csv(weather / "weather_PBI_2025_08.csv")
    assert len(aug) == 31 * 24
    assert aug["time"].str[:7].eq("2025-08").all()


def test_rerun_downloads_nothing(tmp_path, monkeypatch, open_meteo):
    monkeypatch.setenv("RAW_DIR", str(tmp_path))
    monkeypatch.setenv("LOOKUPS_DIR", str(REPO_DIR / "lookups"))
    monkeypatch.setattr(dw.time, "sleep", lambda s: None)
    write_flights(tmp_path, "JFK", "JFK")

    assert dw.main("2025-07-01", "2025-07-31") == 0
    n_calls = len(open_meteo.calls)
    assert dw.main("2025-07-01", "2025-07-31") == 0
    assert len(open_meteo.calls) == n_calls


def test_a_failed_airport_is_counted_and_writes_no_file(tmp_path, monkeypatch):
    # the script exits with 1 when this is not 0, so Airflow retries
    monkeypatch.setenv("RAW_DIR", str(tmp_path))
    monkeypatch.setenv("LOOKUPS_DIR", str(REPO_DIR / "lookups"))
    monkeypatch.setattr(dw, "download", lambda *a: None)
    write_flights(tmp_path, "JFK", "JFK")

    assert dw.main("2025-07-01", "2025-07-31") == 1
    assert list((tmp_path / "weather").glob("*.csv")) == []


def test_stops_when_there_are_no_flight_files(tmp_path, monkeypatch):
    monkeypatch.setenv("RAW_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        dw.main("2025-07-01", "2025-07-31")
