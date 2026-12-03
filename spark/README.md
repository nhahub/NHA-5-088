# Silver layer (cleaning and data quality)

**Owner:** Mosaab Mohamed Mohamed

Reads the Bronze Delta table, cleans and types every column, and writes the Silver Delta table. A second notebook checks every Silver row against the data-quality rules and copies the rows that break a rule to a quarantine table, so the Gold layer can leave them out.

| File | What it does |
|---|---|
| `02_silver_transformation.ipynb` | Reads Bronze, removes exact duplicate rows, trims and upper-cases the codes, casts dates, times, delays and flags to their types, fills empty delay-cause minutes with 0, and writes Silver to `SILVER_DIR`, partitioned by `year` and `month`. |
| `02b_silver_quality.ipynb` | Reads Silver, applies the data-quality rules below, and writes the rows that break a rule to `SILVER_QUARANTINE_DIR`, partitioned by `year` and `month`. The rows stay in Silver; Gold removes them. |

## Run order

Run after the Bronze notebook (`ingestion/01_bronze_ingestion.ipynb`) and before the Gold notebooks (`warehouse/`):

1. `02_silver_transformation.ipynb`
2. `02b_silver_quality.ipynb`

Both read their folders from `.env` at the top of the repo (see `../LOCAL_SETUP.md`):

| Setting | Used for |
|---|---|
| `BRONZE_DIR` | the Bronze table (input) |
| `SILVER_DIR` | the Silver table |
| `SILVER_QUARANTINE_DIR` | the quarantined rows |
| `SPARK_DRIVER_MEMORY` | Spark driver memory, for example `4g` |

## Times and midnight

BTS writes the scheduled and actual times as `hhmm` numbers, and midnight as `2400`. Silver casts them to integers and keeps `2400` as it is. The Gold layer reads `2400` as midnight at the start of the next day, so the flight gets the right date. Some times arrive as text like `1430.0`, so they are cast through a decimal number first.

## Data-quality rules

A row is quarantined when any of these is true:

| Rule | Why |
|---|---|
| Cancelled, but no cancellation code | a cancelled flight must have a reason |
| Not cancelled, but has a cancellation code | the two columns disagree |
| Cancelled and diverted | a flight cannot be both |
| Negative taxi-out, taxi-in, elapsed time, air time or delay-cause minutes | minutes cannot be negative |
| Scheduled elapsed time of 0 or less | every flight has a planned duration |
| Not cancelled, not diverted, but no arrival result (`ARR_DEL15` empty) | the flight would count as on time while its arrival is unknown |

## Results (July to December 2025)

| Check | Value |
|---|---|
| Bronze rows | 3,554,943 |
| Silver rows | 3,554,943 |
| Quarantined rows | 6 (1 in September, 4 in November, 1 in December) |
| Rows that reach Gold | 3,554,937 |
