# Warehouse (Gold layer)

Builds the Gold layer from the Silver table, and loads it into PostgreSQL. Written step by step in notebooks, in the same style as the Bronze and Silver notebooks.

## Run order (on your PC)

The Gold notebooks run on your PC in VS Code, like every notebook in the repo (see `../LOCAL_SETUP.md`). They read every folder and password from `.env` at the top of the repo.

1. `../spark/02b_silver_quality.ipynb`: checks every Silver row against the data-quality rules and writes the rows that break a rule to `SILVER_QUARANTINE_DIR`. Run it after the Silver notebook and before Gold.
2. `notebooks/01_dimensions.ipynb`: reads Silver and the lookup files, builds the 5 dimensions (date, time, carrier, airport, route) and saves them to `GOLD_DIR`.
3. `notebooks/02_fact.ipynb`: builds the flights table month by month from Silver. It removes the rows listed in the Silver quarantine, then writes the daily airport summary and the data-health checks to `GOLD_DIR`. Set the month in the `load_month` line (default `2025-07`) and run the notebook once per month, July to December.
4. `notebooks/02b_weather.ipynb`: reads the hourly weather per airport from `WEATHER_DIR` (downloaded by ingestion), links it to the airport, date and hour keys, sets a weather category (Snow, Heavy rain, Rain, Strong wind, Dry) and saves `weather_hourly` to `GOLD_DIR`, for the months in `LOAD_MONTHS`. It stops with a clear message while there is no weather yet; the rest of the Gold layer does not need it.
5. `notebooks/03_load_postgres.ipynb`: loads `GOLD_DIR` into the PostgreSQL database that the dashboard reads, for the months in `LOAD_MONTHS`, including the weather when `weather_hourly` exists. Spark downloads the PostgreSQL driver the first time it runs.
6. `notebooks/04_export_ml.ipynb`: reads 23 columns of `vw_flights` (18 flight columns and 5 weather columns at the departure airport), adds 26 features, and writes `flights_v1.parquet` (49 columns) to `EXPORTS_DIR` for the delay model (3,554,937 rows; 61,276 have no arrival result and are dropped before training). The model predicts 2 hours before the scheduled departure, so every feature is known at that time, except the weather: it is the weather measured in the scheduled hour, used in place of a forecast (a known limit, written in the notebook). The new features are each plane's flights through the day (leg of the day, scheduled minutes since its previous flight landed), how busy the two airports are in that hour, the late share of the route, the airline and the departure airport-hour on the days before the flight, the weather at the destination at the scheduled arrival, and what already happened today before the 2-hour cutoff: the departure delay or cancellation of the plane's previous flight, and the delays of the flights that already left the departure airport. Using each airport's time zone (`lookups/airport_timezones.csv`), it also turns the times into UTC and adds what happened in the 6 hours before the cutoff at the destination airport (arrivals) and across the airline (departures), and the departure delay of the plane two flights back. The scheduled arrival in UTC is the departure plus the scheduled flying time, so flights that cross the date line (Honolulu to Guam) are right. The notebook stops if any feature uses something that happened after the cutoff. The delay model in `ml/` reaches ROC-AUC 0.817 and PR-AUC 0.701 on December with this file (see `ml/README.md`). The notes at the end list the columns the model must not use.

Notebook 02 stops with an error if the Silver quarantine does not exist yet, so step 1 must run first.

## Setup

1. Follow `../LOCAL_SETUP.md` once: Python, Java, the Hadoop helper for Windows, `requirements.txt`, and `.env` at the top of the repo.
2. Set `LOOKUPS_DIR` to the repo's `lookups` folder (`L_UNIQUE_CARRIERS.csv`, `L_AIRPORT.csv`, `airports.csv`, `regions.csv` and `airport_timezones.csv`).
3. PostgreSQL runs in the Docker container `flightlens-pg`. Create it the first time with the `docker run` command in `../LOCAL_SETUP.md`; after that it starts with Docker Desktop. Its user and passwords go in `.env` (`POSTGRES_USER`, `POSTGRES_PASSWORD`, `READER_PASSWORD`).

`.env` holds local settings and passwords. It is never committed.

## Results (July to December 2025)

| Check | Value |
|---|---|
| Silver rows checked | 3,554,943 |
| Quarantined rows (Silver) | 6 (1 in September, 4 in November, 1 in December) |
| Flights in Gold | 3,554,937 |
| Late share of completed flights | 22.7% |
| Failed data-health checks | 0 |

## Logging

Each notebook writes one line per step to the screen and to a log file (`logs/gold_<date>.log` at the top of the repo): when it started, the row counts of each step, the quarantined rows, duplicates, failed data-health checks, and when it finished. If a cell fails, the error is written to the same file before it is shown. Log files stay on your PC and are never committed.

Example:

```
2026-11-22 10:04:12 | INFO | 2025-11: 570550 rows read from Silver
2026-11-22 10:05:40 | INFO | 2025-11: 4 quarantined rows removed (from Silver)
2026-11-22 10:07:02 | INFO | 2025-11: 570546 flights saved to Gold
2026-11-22 10:07:31 | INFO | 2025-11: 0 of 5 data-health checks failed
```

## Tests

Run from this `warehouse` folder:

```
python -m pytest tests
```

- `tests/test_repo_setup.py`: the notebooks have no fixed folders or passwords, `.env.example` has every setting, and no data or `.env` file is committed. These run anywhere.
- `tests/test_gold_postgres.py`: the numbers above, rows per month, every flight matches its dimensions, no duplicates, the data-quality rules hold, and the `powerbi_reader` login can read the views but not the tables. These need PostgreSQL running; they are skipped if it is not.

## Folders

- `notebooks/`: the five Gold notebooks above (`01_dimensions`, `02_fact`, `02b_weather`, `03_load_postgres`, `04_export_ml`).
- `DATA_DICTIONARY.md`: every Gold table and view, with each column's type, meaning and an example.
- `tests/`: the checks described above.
- `sql/`: the schema (`01_create_schema.sql`) and the views (`02_create_views.sql`) used by notebook 03.
- The Power BI report that reads the views is in `../dashboard/`.
