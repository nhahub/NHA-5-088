"""
FlightLens - weather download from Open-Meteo
Asmaa Adel Ali

Downloads the hourly weather for every airport in the flight files and saves one file per airport per month
in <RAW_DIR>/weather (e.g. weather_JFK_2025_07.csv).
Months that already have a file are skipped, so a rerun doesn't download them again.

Good to know:
- timezone=auto in Open-Meteo ignores daylight saving time (gives -5 in July instead of -4),
  so we only take the time zone name from it, ask for the data in UTC and convert it ourselves.
- ERA5 has no cape (it returns null), so only cape comes from the Historical Forecast API.
- The free limit is 10,000 requests a day; one month for all airports is about 1,050.

Run:
    python ingestion/download_weather.py                         # July - December 2025
    python ingestion/download_weather.py 2025-07-01 2025-12-31
    python ingestion/download_weather.py 2026-01 2026-01         # one month, like the DAG
"""

import os
import sys
import time
from pathlib import Path

import pandas as pd
import requests

API_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
# dew_point_2m is there for fog: weather_code in historical data never shows fog or thunderstorms
HOURLY = ["temperature_2m", "precipitation", "snowfall", "wind_speed_10m",
          "wind_gusts_10m", "cloud_cover", "weather_code", "dew_point_2m"]
RETRIES = 3
PAUSE_SECONDS = 1.5  # Open-Meteo allows a limited number of requests per minute

REPO_DIR = Path(__file__).resolve().parent.parent


def settings() -> dict:
    # settings from the .env at the repo root; environment variables (Docker, Airflow) win
    values = {}
    env_path = REPO_DIR / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    for key in ("RAW_DIR", "LOOKUPS_DIR"):
        if os.environ.get(key):
            values[key] = os.environ[key]
    return values


def flight_airports(raw_dir: Path) -> list:
    # every airport that shows up as origin or destination in the flight files
    codes = set()
    for csv in sorted(raw_dir.glob("flights_*.csv")):
        df = pd.read_csv(csv, usecols=["ORIGIN", "DEST"], dtype=str)
        codes |= set(df["ORIGIN"].dropna()) | set(df["DEST"].dropna())
    return sorted(codes)


def coordinates(lookups_dir: Path, codes: list) -> dict:
    # coordinates from airports.csv by iata_code. If a code is listed twice, take the one with scheduled service
    df = pd.read_csv(lookups_dir / "airports.csv",
                     usecols=["ident", "iata_code", "latitude_deg", "longitude_deg", "scheduled_service"],
                     dtype={"ident": str, "iata_code": str})
    by_iata = (df.dropna(subset=["iata_code"])
                 .sort_values("scheduled_service", ascending=False)  # yes before no
                 .drop_duplicates("iata_code"))
    coords = {r.iata_code: (r.latitude_deg, r.longitude_deg) for r in by_iata.itertuples()}

    # if the airport changed its code in airports.csv (PBI is now DJT), look it up by the US ICAO code: K + code
    by_ident = {r.ident: (r.latitude_deg, r.longitude_deg) for r in df.itertuples()}
    for code in codes:
        if code not in coords and ("K" + code) in by_ident:
            coords[code] = by_ident["K" + code]
            print(f"{code}: found in airports.csv as K{code}")
    return coords


def get_json(params: dict, code: str, url: str = API_URL):
    for attempt in range(1, RETRIES + 1):
        try:
            r = requests.get(url, params=params, timeout=120)
            if r.status_code == 429:  # too many requests: wait a minute and try again
                print(f"  {code}: too many requests, waiting 60s")
                time.sleep(60)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            print(f"  {code}: attempt {attempt} of {RETRIES} failed: {e}")
            if attempt < RETRIES:
                time.sleep(10 * attempt)
    return None


def cape_utc(code: str, utc_range: dict):
    data = get_json({**utc_range, "hourly": "cape"}, code, FORECAST_URL)
    if not data or "hourly" not in data:
        return None
    return pd.DataFrame(data["hourly"])[["time", "cape"]]


def download(code: str, lat: float, lon: float, start: str, end: str):
    # small request (one day, one variable) just for the time zone name
    meta = get_json({"latitude": lat, "longitude": lon, "start_date": start, "end_date": start,
                     "hourly": "temperature_2m", "timezone": "auto"}, code)
    if not meta or not meta.get("timezone"):
        return None
    tz = meta["timezone"]

    # one extra day on each side so the first and last local days come out complete
    day = pd.Timedelta(days=1)
    utc_range = {"latitude": lat, "longitude": lon,
                 "start_date": (pd.Timestamp(start) - day).strftime("%Y-%m-%d"),
                 "end_date": (pd.Timestamp(end) + day).strftime("%Y-%m-%d"), "timezone": "GMT"}
    data = get_json({**utc_range, "hourly": ",".join(HOURLY)}, code)
    if not data or "hourly" not in data:
        return None
    df = pd.DataFrame(data["hourly"])

    # cape is joined on the UTC hour; hours with no value stay null
    cape = cape_utc(code, utc_range)
    if cape is None:
        return None
    df = df.merge(cape, on="time", how="left")
    utc = pd.to_datetime(df["time"]).dt.tz_localize("UTC")
    local = utc.dt.tz_convert(tz)
    df["time"] = local.dt.strftime("%Y-%m-%dT%H:%M")  # wall-clock time at the airport
    df["time_utc"] = utc.dt.strftime("%Y-%m-%dT%H:%M")
    df.insert(0, "airport_code", code)
    df["timezone"] = tz

    # only the requested days, in local time
    local_day = local.dt.strftime("%Y-%m-%d")
    return df[(local_day >= start) & (local_day <= end)].reset_index(drop=True)


def month_file(out_dir: Path, code: str, month: pd.Period) -> Path:
    return out_dir / f"weather_{code}_{month.year}_{month.month:02d}.csv"


def main(start: str = "2025-07-01", end: str = "2025-12-31") -> int:
    cfg = settings()
    raw_dir = Path(cfg.get("RAW_DIR", "data/raw"))
    lookups_dir = Path(cfg.get("LOOKUPS_DIR", REPO_DIR / "lookups"))
    out_dir = raw_dir / "weather"
    out_dir.mkdir(parents=True, exist_ok=True)

    airports = flight_airports(raw_dir)
    if not airports:
        # no flight files means no airports, so fail instead of printing done
        sys.exit(f"ERROR: no flights_*.csv files in {raw_dir}: download the flights first")
    coords = coordinates(lookups_dir, airports)
    months = list(pd.period_range(start, end, freq="M"))
    print(f"{len(airports)} airports in the flights, {start} to {end} "
          f"({len(months)} months), saving to {out_dir}")

    no_coords = [a for a in airports if a not in coords]
    if no_coords:
        print("no coordinates in airports.csv for: " + ", ".join(no_coords))

    failed = list(no_coords)
    skipped = 0
    for i, code in enumerate(airports, 1):
        if code in no_coords:
            continue
        # skip months that already have a file so a rerun doesn't download them again
        missing = [m for m in months if not month_file(out_dir, code, m).exists()]
        if not missing:
            skipped += 1
            continue
        # one request for all the missing months, then split it by month
        first = max(pd.Timestamp(start), missing[0].start_time).strftime("%Y-%m-%d")
        last = min(pd.Timestamp(end), missing[-1].end_time).strftime("%Y-%m-%d")
        lat, lon = coords[code]
        df = download(code, lat, lon, first, last)
        if df is None:
            failed.append(code)
            continue
        for m in missing:
            part_df = df[df["time"].str[:7] == f"{m.year}-{m.month:02d}"]
            out = month_file(out_dir, code, m)
            part = out.with_suffix(".part")
            part_df.to_csv(part, index=False)
            part.replace(out)
        print(f"{i}/{len(airports)} {code}: {len(df):,} hours, "
              f"months {', '.join(str(m) for m in missing)}")
        time.sleep(PAUSE_SECONDS)

    if skipped:
        print(f"{skipped} airports already had all the months")
    print("FAILED: " + ", ".join(failed) if failed else "done")
    return len(failed)


def full_dates(start: str, end: str):
    # "2026-01" means the first to the last day of that month
    if len(start) == 7:
        start = f"{start}-01"
    if len(end) == 7:
        end = pd.Period(end, freq="M").end_time.strftime("%Y-%m-%d")
    return start, end


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2:
        n_failed = main(*full_dates(args[0], args[1]))
    elif not args:
        n_failed = main()
    else:
        print("usage: python download_weather.py [START END]   e.g. 2025-07-01 2025-12-31 or 2026-01 2026-01")
        sys.exit(2)
    # exit 1 if any airport failed so Airflow retries
    sys.exit(1 if n_failed else 0)
