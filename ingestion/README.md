# Ingestion (BTS download, Bronze layer, hourly weather and the monthly DAG)

**Owner:** Asmaa Adel Ali (Data Ingestion Engineer)

| File | What it does |
|---|---|
| `download_bts.py` | Downloads one BTS file per month, keeps the original ZIP in `bts_original/` and saves the 32 project columns as `flights_YYYY_MM.csv` in the raw folder (FR-01). |
| `01_bronze_ingestion.ipynb` | Loads the raw CSV files into the Bronze Delta table, partitioned by `year` and `month`, with `source_file` and `load_time` on every row (FR-02). Re-running a month replaces only that month (NFR-03). |
| `download_weather.py` | Downloads the hourly weather of every airport in the flights from the Open-Meteo Historical Weather API (free, no account) and saves one CSV per airport per month in `<RAW_DIR>/weather/` (e.g. `weather_JFK_2025_07.csv`). |
| `02_weather_ingestion.ipynb` | Loads the weather files into the weather Delta table in `WEATHER_DIR`, partitioned by `year` and `month`, and checks 24 rows per airport per day. Read by `warehouse/notebooks/02b_weather.ipynb`. |
| `dags/flightlens_ingestion.py` | Airflow DAG: every month it waits for BTS to publish the file, downloads it, loads that month into Bronze, then downloads and loads the weather of that month (FR-01, UC-01). |

Both run on a local PC. The monthly schedule runs in Airflow (`orchestration/` sets up the container; the DAGs are in `dags/`).

## Run order

1. `python ingestion/download_bts.py` (July to December 2025), or `python ingestion/download_bts.py 2026-01 2026-01` for one month. Months that already have a file are skipped.
2. Open `ingestion/01_bronze_ingestion.ipynb` in VS Code and run all cells. The last check prints `ALL CHECKS PASSED`.

The check compares only the months loaded in that run (`MONTHS`): known months against the numbers in the notebook (3,554,943 rows for July to December 2025), new months against the row count of their raw file. When Airflow loads one month, only that month is checked.

## Hourly weather

1. `python ingestion/download_weather.py` (1 July to 31 December 2025), or a period: `python ingestion/download_weather.py 2025-07-01 2025-12-31`, or whole months: `python ingestion/download_weather.py 2026-01 2026-01`. About 15 minutes for 351 airports (Open-Meteo limits the requests per minute).
2. Open `ingestion/02_weather_ingestion.ipynb` and run all cells. The last check prints `ALL CHECKS PASSED`.

**Files:** one CSV per airport per month (local month of the airport), e.g. `weather_JFK_2025_07.csv`, in `<RAW_DIR>/weather`. For each airport the script downloads only the months that have no file yet, in one request, and splits it by month. So a new month downloads only that month, and a re-run skips what is already there. Files from before this change (`weather_JFK.csv`, the whole period in one file) are not read by the notebook; delete them and run the script again.

**Open-Meteo daily limit:** the free API allows 10,000 calls a day. Each airport takes 3 requests (time zone, ERA5, `cape`), so one month for 351 airports is about 1,050 requests (a request longer than two weeks counts as a little more than one call), well under the limit. The whole period in one run is the same number of requests, because each airport's missing months are downloaded in one request.

**Airports:** every `ORIGIN` and `DEST` in the `flights_YYYY_MM.csv` files (351). Coordinates come from `lookups/airports.csv` by `iata_code`. When an airport is not found there by its BTS code, it is looked up by its US ICAO code `K` + code (Palm Beach is `PBI` in BTS but `DJT` in `airports.csv`; it is found as `KPBI`).

**Local time:** Open-Meteo with `timezone=auto` gives the airport's time zone (for example `America/New_York`) but applies one fixed UTC offset to the whole year, without daylight saving time (for New York it returns -5 in July, when the clock is -4). So `download_weather.py` asks for the time zone with `timezone=auto`, downloads the hours in UTC, and converts every hour to the airport's local time with daylight saving time, like the flight times. On 2 November 2025 the clocks went back, so 01:00 appears twice; the notebook keeps the first one, so every airport has exactly 24 rows per day.

**Two Open-Meteo APIs:** every column comes from the Historical Weather API (ERA5 reanalysis), except `cape_jkg`, which comes from the Historical Forecast API. ERA5 in Open-Meteo has no `cape`: it returns null for every hour. `cape` is kept because the historical `weather_code` has no thunderstorm codes, and thunderstorms are a major cause of delays. Both are requested in UTC with the same hours and joined hour by hour, then converted to local time together. An hour with no `cape` value stays null.

| Column | Type | From Open-Meteo |
|---|---|---|
| `airport_code` | text, 3 letters | airport code, e.g. JFK |
| `weather_time` | timestamp, airport local time | `time`, converted to local time |
| `temperature_c` | double | `temperature_2m` |
| `precipitation_mm` | double | `precipitation` |
| `snowfall_cm` | double | `snowfall` |
| `wind_speed_kmh` | double | `wind_speed_10m` |
| `wind_gust_kmh` | double | `wind_gusts_10m` |
| `cloud_cover_pct` | integer | `cloud_cover` |
| `weather_code` | integer | `weather_code` (WMO code) |
| `cape_jkg` | double | `cape` (J/kg) from the Historical Forecast API: how likely thunderstorms are; null when the hour has no value |
| `dew_point_c` | double | `dew_point_2m`: close to the temperature means fog is likely |
| `year`, `month` | integers | partitions |

Result for July to December 2025: 351 airports × 184 days × 24 hours = 1,550,016 rows, no duplicate hours.

## The Airflow DAG (`flightlens_ingestion`)

| Task | What it does |
|---|---|
| `wait_for_bts` | Sensor: asks BTS once a day whether the month's file is published (BTS publishes about three months after the month ends). While it waits it does not hold a worker slot (`mode="reschedule"`). After 120 days without the file it fails and sends the alert. |
| `download_bts` | `python ingestion/download_bts.py YYYY-MM YYYY-MM` |
| `load_bronze` | Runs the Bronze notebook with papermill for that month only (`MONTHS` is the notebook's `parameters` cell), then checks that the output says `ALL CHECKS PASSED` |
| `download_weather` | `python ingestion/download_weather.py YYYY-MM YYYY-MM`: the weather of that month only, first to last day, one file per airport |
| `load_weather` | Runs `02_weather_ingestion.ipynb` with papermill, then checks that the output says `ALL CHECKS PASSED`. The notebook reads all the weather files and replaces only the months in them (`replaceWhere`) |

- **Schedule:** the 1st of every month at 02:00 UTC. Each run loads the month that just ended (the run of 1 August loads July).
- **Retries:** `download_bts`, `load_bronze`, `download_weather` and `load_weather` are retried 3 times, 5 minutes apart. A retry of `download_weather` skips the airports already downloaded.
- **Alert:** after the last failed try the failure is logged, written to `alerts.log` in the run folder, and emailed to `ALERT_EMAIL` when the email settings in `.env` are set.
- **Backfill** of July to December 2025, from the Airflow UI (Trigger > Backfill, 2025-07-01 to 2025-12-31) or:
  ```
  airflow backfill create --dag-id flightlens_ingestion --from-date 2025-07-01 --to-date 2025-12-31
  ```
  These months are already published, so the sensor passes at once. Re-running a month is safe: the download skips an existing file, Bronze replaces only that month, and the weather download skips the airports that already have that month.
- One month runs at a time (`max_active_runs=1`), because Spark uses most of the memory.

Tested in the `orchestration/` container: the backfill loaded all six months (each with `ALL CHECKS PASSED`), and the scheduled run for October 2026 waits in `wait_for_bts` (BTS returns 404 until the file is published).

## Tests

`ingestion/tests` checks the download scripts with small files and a fake BTS site and Open-Meteo, so it needs no network and no Spark. It runs on every pull request (GitHub Actions) and on your PC:

```
pytest ingestion/tests -v
```

| File | What it checks |
|---|---|
| `test_download_bts.py` | the 32 columns in order and as text (`0530` stays `0530`), a file with a missing column is refused, a month not published yet (404), 3 tries when the site is down, a re-run skips months that are there |
| `test_download_weather.py` | local time with daylight saving time (UTC-4 in July, UTC-5 in January, 01:00 twice on 2 November), `cape` joined by the UTC hour and null when missing, 3 tries on "too many requests", PBI found as KPBI, only the missing months are downloaded, a re-run downloads nothing |
| `test_notebooks.py` | the notebooks have no fixed folders, no passwords and no outputs, and print the line the DAG checks |

## Settings

All files read their settings from `.env` in the repository root (copy it from `.env.example`). This part uses:

| Setting | Used by | Meaning |
|---|---|---|
| `RAW_DIR` | all | folder with the `flights_YYYY_MM.csv` files; the weather files go in its `weather` subfolder |
| `BRONZE_DIR` | Bronze notebook | where the Bronze table is written |
| `SPARK_DRIVER_MEMORY` | notebooks | Spark driver memory, e.g. `4g` |
| `WEATHER_DIR` | weather notebook | where the weather Delta table is written |
| `LOOKUPS_DIR` | `download_weather.py` | the repo's `lookups` folder (airport coordinates) |

A setting that is also an environment variable wins over `.env` (this is how the Airflow container sets its own paths). The notebook finds the repository root by going up from its folder until it finds `.env.example`, so it runs from any folder, including from Airflow. `.env` is never committed.

## Local setup

Follow `LOCAL_SETUP.md` in the repository root: Python packages from `requirements.txt`, Java 21, and on Windows the team's Hadoop `winutils` files. Then open the notebook in VS Code and run all cells. For Airflow, see `orchestration/README.md`.

## Working with Git

Each change goes on its own branch and reaches `main` through a pull request, which is merged by the repository owner:

```
git checkout main
git pull
git checkout -b feature/<short-name>
# edit, clear the notebook outputs, then
git add <files>
git commit -m "Short summary of the change"
git push -u origin feature/<short-name>
```

Then open the pull request on GitHub. Data files (`.csv`, `.parquet`, `.zip`, Delta folders) and `.env` are never committed: `.gitignore` blocks them.
