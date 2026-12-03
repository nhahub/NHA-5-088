"""
FlightLens - BTS download
Asmaa Adel Ali

Downloads one file per month from the BTS site, keeps the original ZIP in data/raw/bts_original
and saves the 32 columns we use as data/raw/flights_YYYY_MM.csv

Run:
    python download_bts.py                   # July - December 2025
    python download_bts.py 2026-01 2026-01   # one month
"""

import os
import sys
import time
import zipfile
from pathlib import Path

import pandas as pd
import requests

BASE_URL = ("https://transtats.bts.gov/PREZIP/"
            "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{y}_{m}.zip")

# BTS column name : our name
COLUMNS = {
    "FlightDate": "FL_DATE",
    "Reporting_Airline": "OP_UNIQUE_CARRIER",
    "Flight_Number_Reporting_Airline": "OP_CARRIER_FL_NUM",
    "Tail_Number": "TAIL_NUM",
    "Origin": "ORIGIN",
    "OriginState": "ORIGIN_STATE_ABR",
    "Dest": "DEST",
    "DestState": "DEST_STATE_ABR",
    "CRSDepTime": "CRS_DEP_TIME",
    "DepTime": "DEP_TIME",
    "DepDelay": "DEP_DELAY",
    "DepDel15": "DEP_DEL15",
    "DepTimeBlk": "DEP_TIME_BLK",
    "TaxiOut": "TAXI_OUT",
    "TaxiIn": "TAXI_IN",
    "CRSArrTime": "CRS_ARR_TIME",
    "ArrTime": "ARR_TIME",
    "ArrDelay": "ARR_DELAY",
    "ArrDel15": "ARR_DEL15",
    "ArrTimeBlk": "ARR_TIME_BLK",
    "Cancelled": "CANCELLED",
    "CancellationCode": "CANCELLATION_CODE",
    "Diverted": "DIVERTED",
    "CRSElapsedTime": "CRS_ELAPSED_TIME",
    "ActualElapsedTime": "ACTUAL_ELAPSED_TIME",
    "AirTime": "AIR_TIME",
    "Distance": "DISTANCE",
    "CarrierDelay": "CARRIER_DELAY",
    "WeatherDelay": "WEATHER_DELAY",
    "NASDelay": "NAS_DELAY",
    "SecurityDelay": "SECURITY_DELAY",
    "LateAircraftDelay": "LATE_AIRCRAFT_DELAY",
}

RETRIES = 3


def raw_dir() -> Path:
    # raw folder: RAW_DIR from the environment wins (Docker and Airflow),
    # then RAW_DIR in the .env at the repo root, else data/raw
    if os.environ.get("RAW_DIR"):
        return Path(os.environ["RAW_DIR"])
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("RAW_DIR="):
                return Path(line.split("=", 1)[1].strip())
    return Path("data/raw")


def months(start: str, end: str):
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    while (y, m) <= (ey, em):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def download(y: int, m: int, zip_dir: Path) -> Path | None:
    path = zip_dir / f"bts_{y}_{m:02d}.zip"
    if path.exists() and path.stat().st_size > 0:
        print(f"  zip already downloaded: {path.name}")
        return path

    url = BASE_URL.format(y=y, m=m)
    for attempt in range(1, RETRIES + 1):
        try:
            r = requests.get(url, timeout=300, stream=True)
            if r.status_code == 404:  # month not on the site yet
                print(f"  not published yet: {y}-{m:02d}")
                return None
            r.raise_for_status()

            # write to .part first so a dropped connection never leaves a file that looks complete
            part = path.with_suffix(".part")
            with open(part, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
            part.replace(path)
            return path

        except requests.RequestException as e:
            print(f"  attempt {attempt} of {RETRIES} failed: {e}")
            if attempt < RETRIES:
                time.sleep(10 * attempt)
    return None


def to_csv(zip_path: Path, out: Path) -> int:
    with zipfile.ZipFile(zip_path) as z:
        csv_name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(csv_name) as f:
            # all text so 0530 doesn't become 530, types are done in Silver
            df = pd.read_csv(f, usecols=lambda c: c in COLUMNS,
                             dtype=str, keep_default_na=False)

    missing = sorted(set(COLUMNS) - set(df.columns))
    if missing:
        raise ValueError(f"columns missing in {zip_path.name}: {missing}")

    df = df.rename(columns=COLUMNS)[list(COLUMNS.values())]
    part = out.with_suffix(".part")
    df.to_csv(part, index=False)
    part.replace(out)
    return len(df)


def main(start: str = "2025-07", end: str = "2025-12") -> int:
    out_dir = raw_dir()
    zip_dir = out_dir / "bts_original"
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_dir.mkdir(parents=True, exist_ok=True)
    print(f"raw folder: {out_dir}")

    failed = []
    for y, m in months(start, end):
        print(f"{y}-{m:02d}")
        out = out_dir / f"flights_{y}_{m:02d}.csv"

        # skip months that are already there so a rerun doesn't repeat anything
        if out.exists():
            print(f"  already done: {out.name}")
            continue

        zp = download(y, m, zip_dir)
        if zp is None:
            failed.append(f"{y}-{m:02d}")
            continue

        try:
            rows = to_csv(zp, out)
            print(f"  saved {out.name}: {rows:,} flights")
        except zipfile.BadZipFile:
            # broken file: delete it so it downloads again next time
            print(f"  {zp.name} is damaged; deleted, it will be downloaded again")
            zp.unlink()
            failed.append(f"{y}-{m:02d}")
        except ValueError as e:
            print(f"  {e}")
            failed.append(f"{y}-{m:02d}")

    print("FAILED: " + ", ".join(failed) if failed else "done")
    return len(failed)


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2:
        n_failed = main(args[0], args[1])
    elif not args:
        n_failed = main()
    else:
        print("usage: python download_bts.py [START END]   e.g. 2025-07 2025-12")
        sys.exit(2)
    # exit 1 if any month failed so Airflow retries
    sys.exit(1 if n_failed else 0)
