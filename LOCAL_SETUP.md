# Running FlightLens on your PC

Everyone on the team runs the notebooks the same way: on their own PC, in VS Code, with the data in a folder outside the repo. Everything the team shares is in this GitHub repo: no Google Drive, no Google Colab, and no Docker for the notebooks. Docker is used only for PostgreSQL (`flightlens-pg`) and for Airflow (`orchestration/`).

## 1. Install once

| What | Version | Notes |
|---|---|---|
| Python | 3.11 or newer | Tick "Add python.exe to PATH" in the installer |
| Java | 21 or 25 (Eclipse Temurin) | Spark needs it. Set `JAVA_HOME` to the Java folder |
| Hadoop helper for Windows | `winutils.exe` and `hadoop.dll` | Spark needs them to write files on Windows. Copy the repo's `tools/hadoop` folder to `C:\hadoop`, then set `HADOOP_HOME=C:\hadoop` and add `C:\hadoop\bin` to `PATH` |
| VS Code | latest | With the Python and Jupyter extensions |
| Docker Desktop | latest | Only for PostgreSQL and Airflow |
| Git | latest | |

Close and open VS Code again after you set `JAVA_HOME`, `HADOOP_HOME` or `PATH`.

### The Hadoop helper files

Without them Spark stops with `NativeIO$Windows.access0` when it writes a file. Everyone uses the same two files, from `tools/hadoop/bin` in this repo. They work with PySpark 4.2.0 (Hadoop 3.5). After you clone the repo, copy them and check that they are the same files:

```
xcopy /E /I tools\hadoop C:\hadoop
```

Then in PowerShell run `Get-FileHash C:\hadoop\bin\winutils.exe, C:\hadoop\bin\hadoop.dll` and compare with:

| File | SHA256 |
|---|---|
| `winutils.exe` | `496A591EB1E67DF2A620F710D529BA6DDFE1C19149E6647CC4E320BB0EFD8553` |
| `hadoop.dll` | `D7AB36A68518748CEF142BE2DA5069B4C763C2CD764C1D2E6AC48C7200405BE3` |

## 2. Get the repo and the packages

```
git clone https://github.com/nepal-aly/flightlens-team.git
cd flightlens-team
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

In VS Code, open the `flightlens-team` folder and pick `.venv` as the kernel of every notebook (top right of the notebook).

If another Python is installed on the PC (Anaconda, or a newer version), Spark can start its workers with it and stop with `PYTHON_VERSION_MISMATCH`. Set `PYSPARK_PYTHON` once to the repo's Python, then open VS Code again:

```
[Environment]::SetEnvironmentVariable('PYSPARK_PYTHON', "$PWD\.venv\Scripts\python.exe", 'User')
```

## 3. Settings

1. Copy `.env.example` to `.env` in the top folder of the repo.
2. Change the paths if your data is not in `D:/FlightLens-data`, and fill in the passwords.
3. Set `LOOKUPS_DIR` to the `lookups` folder of this repo (it holds the lookup files), for example `D:/Projects/flightlens-team/lookups`.
4. Create the other data folders. They fill up when you run the notebooks: `download_bts.py` downloads the raw files from BTS, and each notebook writes the next layer.

`.env` stays on your PC. It is listed in `.gitignore` and must never be committed.

### PostgreSQL, the first time

The Gold layer is loaded into PostgreSQL 16 in a Docker container named `flightlens-pg`. Create it once, with the same password you put in `POSTGRES_PASSWORD` in `.env` (replace `change-me` below):

```
docker run -d --name flightlens-pg -e POSTGRES_USER=flightlens -e POSTGRES_PASSWORD=change-me -e POSTGRES_DB=flightlens -p 5432:5432 -v flightlens-pgdata:/var/lib/postgresql/data --restart unless-stopped postgres:16
```

The data is kept in the Docker volume `flightlens-pgdata`, so it stays when the container is removed or recreated. After a restart of the PC, start Docker Desktop; the container starts by itself (or run `docker start flightlens-pg`).

The database is empty at first. Notebook `03_load_postgres.ipynb` creates the tables, the views and the read-only login `powerbi_reader` (with `READER_PASSWORD` from `.env`) the first time it runs.

## 4. Run order

| Step | Notebook | Owner |
|---|---|---|
| 1 | `ingestion/download_bts.py` (`python ingestion/download_bts.py 2025-07 2025-12`) | Asmaa |
| 2 | `ingestion/01_bronze_ingestion.ipynb` | Asmaa |
| 3 | `ingestion/download_weather.py` (`python ingestion/download_weather.py`, hourly weather of every airport; about 15 minutes, needs the flight files of step 1) | Asmaa |
| 4 | `ingestion/02_weather_ingestion.ipynb` (writes the weather table to `WEATHER_DIR`) | Asmaa |
| 5 | `spark/02_silver_transformation.ipynb` | Mosaab |
| 6 | `spark/02b_silver_quality.ipynb` | Mosaab |
| 7 | `warehouse/notebooks/01_dimensions.ipynb` | Nepal |
| 8 | `warehouse/notebooks/02_fact.ipynb` (once per month: set `load_month`) | Nepal |
| 9 | `warehouse/notebooks/02b_weather.ipynb` (reads the weather table of step 4) | Nepal |
| 10 | `warehouse/notebooks/03_load_postgres.ipynb` | Nepal |
| 11 | `warehouse/notebooks/04_export_ml.ipynb` (writes `flights_v1.parquet` to `EXPORTS_DIR`) | Nepal |
| 12 | `ml/` notebooks | Omar |
| 13 | `assistant/` (`uvicorn assistant.api:app --reload`, then open `http://localhost:8000/docs`) | Abdelrahman |

Steps 3 and 4 (weather) and steps 5 to 8 (flights) do not depend on each other. Step 9 needs both.

The Open-Meteo weather service allows a limited number of requests per day. If `download_weather.py` keeps printing "too many requests", stop it and run it again the next day; airports that already have a file are skipped.

## 5. The first cells of every notebook

Every notebook starts with the same two cells, so the paths and Spark are set the same way everywhere.

Cell 1: read the settings from `.env` at the top of the repo.

```python
import os
from pathlib import Path

# Go up from the notebook folder until we find .env.example: that folder is the top of the repo
repo_root = Path.cwd().resolve()
while not (repo_root / ".env.example").exists():
    if repo_root.parent == repo_root:
        raise FileNotFoundError(".env.example not found in this folder or any folder above it")
    repo_root = repo_root.parent

# Read every NAME=value line of .env (at the top of the repo, never committed) into a dictionary
settings = {}
env_file = repo_root / ".env"
if env_file.exists():
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            settings[key.strip()] = value.strip()

# A setting that is also an environment variable (as in Docker and Airflow) wins over .env
for line in (repo_root / ".env.example").read_text(encoding="utf-8").splitlines():
    key = line.split("=", 1)[0].strip()
    if "=" in line and not line.strip().startswith("#") and key in os.environ:
        settings[key] = os.environ[key]

bronze_dir = settings["BRONZE_DIR"]
silver_dir = settings["SILVER_DIR"]
print("Repo:", repo_root)
print("Bronze:", bronze_dir)
print("Silver:", silver_dir)
```

Each notebook then takes only the folders it needs from `settings`, as in the last lines above.

On your PC there are no such environment variables, so everything comes from `.env`. In Airflow (Docker) the same notebooks get the container paths from environment variables set in `orchestration/docker-compose.yml`, so nothing in the notebooks changes between the two.

Cell 2: start Spark with Delta Lake.

```python
from delta import configure_spark_with_delta_pip
from pyspark.sql import SparkSession

builder = (
    SparkSession.builder
    .appName("FlightLens")
    .master("local[*]")
    .config("spark.driver.memory", settings["SPARK_DRIVER_MEMORY"])
    .config("spark.sql.session.timeZone", "UTC")
    .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
    .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
)
spark = configure_spark_with_delta_pip(builder).getOrCreate()
print("Spark", spark.version)
```

Do not use `google.colab`, `drive.mount` or `!pip install` in the notebooks. The packages come from `requirements.txt`.

## 6. The monthly ingestion in Airflow

Airflow runs the DAG `flightlens_ingestion` (in `ingestion/dags/`) inside Docker, with the same `.env` as your PC. Every month it waits for BTS to publish the month, downloads it (`download_bts.py`), loads it into Bronze (`01_bronze_ingestion.ipynb`), then downloads the hourly weather of that month (`download_weather.py`) and loads it into the weather table (`02_weather_ingestion.ipynb`). Details are in `ingestion/README.md`.

Airflow does not run Silver or Gold. After a new month reaches Bronze and the weather table, run the steps of section 4 from step 5 on (Silver, Silver quality, then Gold 01 to 04) on your PC.

1. In `.env`, set `DATA_DIR` to the folder that holds your data folders (for example `D:/FlightLens-data`).
2. Start `flightlens-pg` (section 3) and Docker Desktop.
3. From the `orchestration` folder: `docker compose --env-file ../.env up -d --build` (the first build takes several minutes).
4. Open http://localhost:8080.

Container setup: `orchestration/README.md`.

## 7. Before every commit

1. Clear the outputs of every notebook you changed (in VS Code: `...` above the notebook, then "Clear All Outputs"), and save.
2. Check that no `.env`, data, CSV, parquet or log file is in `git status`.
3. Work on your own branch, open a pull request, and leave the merge to Nepal. Do not push to `main`.
4. Change only the files in your own folder (see CONTRIBUTING). If you need a change in another folder, ask its owner.
