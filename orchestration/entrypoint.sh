#!/usr/bin/env bash
# Starts Airflow. Settings come from the .env at the top of the repo (see docker-compose.yml).
set -euo pipefail

: "${POSTGRES_USER:?POSTGRES_USER is missing from .env}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is missing from .env}"
export POSTGRES_DB="${POSTGRES_DB:-flightlens}"

# Airflow keeps its own tables in a database named "airflow" on the same PostgreSQL (flightlens-pg).
# It is created the first time.
python - <<'PY'
import os
import psycopg2

conn = psycopg2.connect(host=os.environ["POSTGRES_HOST"], port=os.environ["POSTGRES_PORT"],
                        dbname=os.environ["POSTGRES_DB"], user=os.environ["POSTGRES_USER"],
                        password=os.environ["POSTGRES_PASSWORD"], connect_timeout=10)
conn.autocommit = True
with conn.cursor() as cur:
    cur.execute("select 1 from pg_database where datname = 'airflow'")
    if cur.fetchone() is None:
        cur.execute("create database airflow")
        print("Created the airflow database")
conn.close()
PY

ENCODED_PASSWORD="$(python -c 'import os, urllib.parse; print(urllib.parse.quote(os.environ["POSTGRES_PASSWORD"], safe=""))')"
export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN="postgresql+psycopg2://${POSTGRES_USER}:${ENCODED_PASSWORD}@${POSTGRES_HOST}:${POSTGRES_PORT}/airflow"

# Gmail account that sends failure emails from the DAGs (optional)
if [ -n "${SMTP_EMAIL:-}" ] && [ -n "${SMTP_APP_PASSWORD:-}" ] && [ "${SMTP_APP_PASSWORD}" != "change-me" ]; then
  export AIRFLOW_CONN_SMTP_DEFAULT="$(python - <<'PY'
import os
from urllib.parse import quote
user = quote(os.environ["SMTP_EMAIL"], safe="")
password = quote(os.environ["SMTP_APP_PASSWORD"], safe="")
print(f"smtp://{user}:{password}@smtp.gmail.com:465?from_email={user}")
PY
)"
fi

exec airflow standalone
