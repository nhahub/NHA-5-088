"""
FlightLens - monthly DAG (BTS, Bronze and weather)
Asmaa Adel Ali

wait_for_bts -> download_bts -> load_bronze -> download_weather -> load_weather

Runs on the 1st of every month at 2am UTC and loads the month that just ended (the 1 Aug run loads July).
BTS publishes about 3 months late, so the sensor checks once a day for up to 120 days.
The download and load steps retry 3 times, then an alert goes to run/alerts.log (and an email if it's set up).

Older months with backfill:
    airflow backfill create --dag-id flightlens_ingestion --from-date 2025-07-01 --to-date 2025-12-31
Rerunning a month is safe: each step skips what's already there or replaces only its own month.
"""

import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.sensors.python import PythonSensor
from airflow.sdk import DAG
from airflow.timetables.interval import CronDataIntervalTimetable

REPO_DIR = os.environ.get("FLIGHTLENS_REPO_DIR", "/opt/flightlens/repo")
RUN_DIR = os.environ.get("FLIGHTLENS_RUN_DIR", "/opt/flightlens/run")

log = logging.getLogger(__name__)

# same URL as ingestion/download_bts.py
BTS_URL = ("https://transtats.bts.gov/PREZIP/"
           "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{y}_{m}.zip")

# the month this run loads = start of the data interval
MONTH = "{{ data_interval_start.strftime('%Y-%m') }}"
YEAR_NUM = "{{ data_interval_start.year }}"
MONTH_NUM = "{{ data_interval_start.month }}"


def bts_file_published(month):
    """Sensor check: True if the month's file is on BTS, False if it's not out yet."""
    import requests

    y, m = month.split("-")
    url = BTS_URL.format(y=int(y), m=int(m))
    try:
        # stream=True: just checking, not downloading the file
        with requests.get(url, stream=True, timeout=60) as r:
            log.info("BTS %s -> HTTP %s", month, r.status_code)
            return r.status_code == 200
    except requests.RequestException as e:
        # site not answering: wait and ask again tomorrow
        log.warning("BTS not reachable for %s: %s", month, e)
        return False


def alert_on_failure(context):
    """Runs when a task fails after its last retry."""
    ti = context["ti"]
    start = context.get("data_interval_start")
    month = start.strftime("%Y-%m") if start else "?"
    message = (f"FlightLens ingestion FAILED: task {ti.task_id}, month {month}, "
               f"run {ti.run_id}, after {ti.try_number} tries")
    log.error(message)

    # a line in the alerts file so it's still there after the log is closed
    try:
        alerts = Path(RUN_DIR) / "alerts.log"
        alerts.parent.mkdir(parents=True, exist_ok=True)
        with open(alerts, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC  {message}\n")
    except OSError as e:
        log.error("could not write alerts.log: %s", e)

    # email, if it's set up in .env (ALERT_EMAIL, SMTP_EMAIL and SMTP_APP_PASSWORD)
    to = os.environ.get("ALERT_EMAIL", "").strip()
    if not to:
        return
    try:
        from airflow.providers.smtp.notifications.smtp import SmtpNotifier

        SmtpNotifier(to=to, subject=message, html_content=f"<p>{message}</p>").notify(context)
    except Exception as e:  # a failed email shouldn't stop the alert
        log.error("could not send the alert email: %s", e)


default_args = {
    "owner": "asmaa",
    "retries": 3,
    "retry_delay": timedelta(minutes=5),
    "on_failure_callback": alert_on_failure,
}

with DAG(
    dag_id="flightlens_ingestion",
    description="Monthly BTS download and Bronze layer, then the hourly weather for that month",
    # 1st of every month at 2am UTC; the interval is a whole month, so each run loads the month that just ended
    schedule=CronDataIntervalTimetable("0 2 1 * *", timezone="UTC"),
    start_date=pendulum.datetime(2025, 7, 1, 2, tz="UTC"),
    # older months only through backfill, not automatically
    catchup=False,
    # one month at a time: Spark takes most of the RAM
    max_active_runs=1,
    default_args=default_args,
    tags=["flightlens", "ingestion"],
) as dag:

    # reschedule so it doesn't hold a worker while waiting; no retries
    wait_for_bts = PythonSensor(
        task_id="wait_for_bts",
        python_callable=bts_file_published,
        op_kwargs={"month": MONTH},
        mode="reschedule",
        poke_interval=timedelta(days=1),
        timeout=timedelta(days=120),
        retries=0,
    )

    download_bts = BashOperator(
        task_id="download_bts",
        bash_command=f"python {REPO_DIR}/ingestion/download_bts.py {MONTH} {MONTH}",
    )

    # papermill passes the month to the notebook, and grep fails the task if the check didn't pass
    load_bronze = BashOperator(
        task_id="load_bronze",
        bash_command=(
            "set -euo pipefail\n"
            f'OUT="{RUN_DIR}/bronze/bronze_{MONTH}_try{{{{ ti.try_number }}}}.ipynb"\n'
            'mkdir -p "$(dirname "$OUT")"\n'
            f"papermill {REPO_DIR}/ingestion/01_bronze_ingestion.ipynb \"$OUT\" "
            f"--cwd {REPO_DIR}/ingestion "
            f"-y 'MONTHS: [[{YEAR_NUM}, {MONTH_NUM}]]'\n"
            'grep -q "ALL CHECKS PASSED" "$OUT"\n'
            'echo "Bronze checks passed: $OUT"\n'
        ),
    )

    # after Bronze because the airports come from that month's flight file
    download_weather = BashOperator(
        task_id="download_weather",
        bash_command=f"python {REPO_DIR}/ingestion/download_weather.py {MONTH} {MONTH}",
    )

    load_weather = BashOperator(
        task_id="load_weather",
        bash_command=(
            "set -euo pipefail\n"
            f'OUT="{RUN_DIR}/weather/weather_{MONTH}_try{{{{ ti.try_number }}}}.ipynb"\n'
            'mkdir -p "$(dirname "$OUT")"\n'
            f"papermill {REPO_DIR}/ingestion/02_weather_ingestion.ipynb \"$OUT\" "
            f"--cwd {REPO_DIR}/ingestion\n"
            'grep -q "ALL CHECKS PASSED" "$OUT"\n'
            'echo "Weather checks passed: $OUT"\n'
        ),
    )

    wait_for_bts >> download_bts >> load_bronze >> download_weather >> load_weather
