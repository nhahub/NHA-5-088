# FlightLens - Orchestration

Runs the FlightLens pipeline in Apache Airflow, inside Docker, and checks every pull request with GitHub Actions.

Owner: Abdelrahman Mahmoud Mohamed. The DAGs themselves are part of ingestion (owner: Asmaa Adel Ali) and live in `../ingestion/dags/`.

## How it fits the rest of the repo

Airflow runs the **same notebooks** you run on your PC, with the **same `.env`** and the **same database** (`flightlens-pg`). Nothing is copied or rewritten:

- Every notebook reads its settings from `.env` at the top of the repo, and a setting that is also an environment variable wins (see `LOCAL_SETUP.md`, section 5).
- On your PC there are no such variables, so `.env` decides.
- In the container, `docker-compose.yml` sets only what must differ: the data folders (container paths) and the database host. Everything else (passwords, months, Spark memory) comes from `.env`.

| Setting | On your PC (`.env`) | In the Airflow container |
|---|---|---|
| `RAW_DIR`, `BRONZE_DIR`, `SILVER_DIR`, `SILVER_QUARANTINE_DIR`, `GOLD_DIR`, `EXPORTS_DIR`, `ML_OUTPUT_DIR` | `D:/FlightLens-data/...` | `/data/...` (your `DATA_DIR` folder, mounted) |
| `LOOKUPS_DIR` | `D:/Projects/flightlens-team/lookups` | `/opt/flightlens/repo/lookups` |
| `POSTGRES_HOST` | `localhost` | `host.docker.internal` (the same `flightlens-pg` on your PC) |
| Passwords, `LOAD_MONTHS`, `SPARK_DRIVER_MEMORY` | `.env` | `.env` |

## What is here

| File | Purpose |
|---|---|
| `docker-compose.yml` | The Airflow container: reads `../.env`, mounts the repo and `DATA_DIR`, sets the container paths |
| `Dockerfile` | Airflow 3.4 with Java, PySpark 4.2, Delta Lake 4.4, papermill, and the Delta and PostgreSQL JDBC jars |
| `entrypoint.sh` | Creates the `airflow` database in `flightlens-pg` the first time, then starts Airflow |
| `../ingestion/dags/` | Airflow DAGs (Airflow reads this folder; owner: Asmaa) |
| `tests/` | Checks that every DAG imports, that every notebook reads settings the same way, and that every data folder has a container path |
| `../.github/workflows/ci.yml` | GitHub Actions checks on every pull request |

## Run it

1. Finish `LOCAL_SETUP.md` first (`.env`, `flightlens-pg`).
2. In `.env`, set `DATA_DIR` to the folder that holds your data folders (for example `D:/FlightLens-data`).
3. Start Docker Desktop and `flightlens-pg`, then from this folder:

   ```
   docker compose --env-file ../.env up -d --build
   ```

   The first build takes several minutes. `--env-file ../.env` is needed because the data folder to mount comes from `DATA_DIR`.

4. Open http://localhost:8080. DAGs placed in `ingestion/dags/` show up within a minute.

Stop: `docker compose --env-file ../.env down`.

## Writing a DAG

Inside the container:

| Need | Where |
|---|---|
| The repo (DAGs and notebooks) | `/opt/flightlens/repo` |
| Data folders | `/data/raw`, `/data/bronze`, ... (same names as on your PC) |
| A folder for executed notebooks | `/opt/flightlens/run` (Docker volume `runs`) |
| Settings | Environment variables with the `.env` names, for example `os.environ["RAW_DIR"]` |
| Email on failure | Connection `smtp_default`, created from `SMTP_EMAIL` and `SMTP_APP_PASSWORD` in `.env` when they are set; send to `ALERT_EMAIL` |

A notebook runs from its own folder, for example with papermill:

```
papermill /opt/flightlens/repo/ingestion/01_bronze_ingestion.ipynb /opt/flightlens/run/01_bronze_ingestion.ipynb --cwd /opt/flightlens/repo/ingestion
```

Notes:

- The month is set inside two notebooks (`MONTHS` in Bronze, `load_month` in `02_fact`); `03_load_postgres` and `04_export_ml` read `LOAD_MONTHS`. A DAG needs a way to pass the month, for example papermill parameters.
- The Silver notebook rebuilds Silver from every month in Bronze.
- Spark uses most of the memory, so run one notebook at a time.

## Tests

```
pytest orchestration/tests -v
```

The DAG import test runs only when `ingestion/dags/` has a DAG and Airflow is installed.

## GitHub Actions

`.github/workflows/ci.yml` runs on every pull request and every push to `main`:

| Job | Checks |
|---|---|
| Repo rules and lint | No `.env` or data files committed (the shared `lookups/` CSV files are allowed), lint of the orchestration code, `warehouse/tests` (database tests are skipped in CI) |
| Airflow DAGs load | Installs Airflow 3.4 and runs `orchestration/tests` |
| Docker image builds | Validates `docker-compose.yml` with `.env.example` and builds the image |

## Notes

- Passwords live only in `.env`, which is never committed.
- The Airflow UI has no login (`SIMPLE_AUTH_MANAGER_ALL_ADMINS`). This is for local use only.
- Airflow keeps its own tables in a separate `airflow` database on `flightlens-pg`; the FlightLens tables stay in `flightlens`.
- The repo is mounted read-write, so the notebooks write their logs to `logs/` at the top of the repo, as on your PC (log files are never committed).
