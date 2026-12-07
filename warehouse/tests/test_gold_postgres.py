"""Checks on the Gold tables and views loaded in PostgreSQL by notebook 03."""
import csv

import pytest
from conftest import REPO_DIR, scalar

# skip these tests (do not fail) when psycopg2 is not installed
psycopg2 = pytest.importorskip("psycopg2")

EXPECTED_PER_MONTH = {
    "2025-07": 631_428,
    "2025-08": 602_378,
    "2025-09": 562_438,
    "2025-10": 605_844,
    "2025-11": 570_546,
    "2025-12": 582_303,
}
EXPECTED_TOTAL = 3_554_937
EXPECTED_QUARANTINED = 6
VIEWS = ["vw_flights", "vw_carrier_monthly", "vw_route_performance",
         "vw_delay_causes", "vw_airport_daily", "vw_data_health", "vw_weather_delay"]
DIMENSION_ROWS = {"dim_date": 730, "dim_time": 24,
                  "dim_airport": 351, "dim_route": 6695}
EXPECTED_AIRLINES = 14


def test_total_flights(db):
    assert scalar(db, "select count(*) from gold.fact_flights") == EXPECTED_TOTAL


def test_flights_per_month(db):
    with db.cursor() as cur:
        cur.execute("select load_month, count(*) from gold.fact_flights group by 1 order by 1")
        assert dict(cur.fetchall()) == EXPECTED_PER_MONTH


@pytest.mark.parametrize("table, rows", DIMENSION_ROWS.items())
def test_dimension_row_counts(db, table, rows):
    assert scalar(db, f"select count(*) from gold.{table}") == rows


def test_quarantined_rows_recorded(db):
    total = scalar(db, "select sum(check_value) from gold.load_audit where check_name = 'rows_quarantined'")
    assert total == EXPECTED_QUARANTINED


def test_gold_equals_silver_minus_quarantine(db):
    rows_in_file = scalar(db, "select sum(check_value) from gold.load_audit where check_name = 'rows_in_file'")
    quarantined = scalar(db, "select sum(check_value) from gold.load_audit where check_name = 'rows_quarantined'")
    assert scalar(db, "select count(*) from gold.fact_flights") == rows_in_file - quarantined


def test_no_failed_data_health_checks(db):
    assert scalar(db, "select count(*) from gold.vw_data_health where not passed") == 0


def test_no_duplicate_flights(db):
    duplicates = scalar(db, """
        select count(*) from (
            select 1 from gold.fact_flights
            group by date_key, carrier_key, flight_number, origin_airport_key, dest_airport_key, sched_departure
            having count(*) > 1) d""")
    assert duplicates == 0


@pytest.mark.parametrize("key, dim, dim_key", [
    ("date_key", "dim_date", "date_key"),
    ("carrier_key", "dim_carrier", "carrier_key"),
    ("origin_airport_key", "dim_airport", "airport_key"),
    ("dest_airport_key", "dim_airport", "airport_key"),
    ("route_key", "dim_route", "route_key"),
    ("sched_dep_time_key", "dim_time", "time_key"),
])
def test_every_flight_matches_a_dimension(db, key, dim, dim_key):
    missing = scalar(db, f"""
        select count(*) from gold.fact_flights f
        left join gold.{dim} d on f.{key} = d.{dim_key}
        where d.{dim_key} is null""")
    assert missing == 0


# Weather (optional until ingestion has downloaded it)

def test_weather_does_not_change_the_flight_count(db):
    # vw_flights joins the weather with a LEFT JOIN on its primary key, so it must keep one row per flight
    assert scalar(db, "select count(*) from gold.vw_flights") == scalar(db, "select count(*) from gold.fact_flights")


def test_weather_categories_follow_the_rules(db):
    if scalar(db, "select count(*) from gold.weather_hourly") == 0:
        pytest.skip("no weather loaded yet")
    wrong = scalar(db, """
        select count(*) from gold.weather_hourly
        where weather_category <> case
            when snowfall_cm > 0 then 'Snow'
            when precipitation_mm >= 2.5 then 'Heavy rain'
            when precipitation_mm > 0.1 then 'Rain'
            when wind_gust_kmh >= 50 then 'Strong wind'
            else 'Dry' end""")
    assert wrong == 0


def test_every_airport_has_a_time_zone(db):
    # a new airport in a new month would stop 04_export_ml: catch it here first
    with open(REPO_DIR / "lookups" / "airport_timezones.csv", encoding="utf-8") as f:
        known = {r["airport_code"] for r in csv.DictReader(f)}
    with db.cursor() as cur:
        cur.execute("select airport_code from gold.dim_airport")
        missing = sorted(r[0] for r in cur.fetchall() if r[0] not in known)
    assert missing == []


# dim_carrier keeps the history of airline names (SCD Type 2)

def test_one_current_row_per_airline(db):
    assert scalar(db, "select count(*) from gold.dim_carrier where is_current") == EXPECTED_AIRLINES
    assert scalar(db, "select count(distinct carrier_code) from gold.dim_carrier") == EXPECTED_AIRLINES


def test_airline_versions_do_not_overlap(db):
    overlaps = scalar(db, """
        select count(*) from gold.dim_carrier a
        join gold.dim_carrier b on a.carrier_code = b.carrier_code and a.carrier_key < b.carrier_key
        where a.valid_from <= b.valid_to and b.valid_from <= a.valid_to""")
    assert overlaps == 0


def test_every_flight_uses_the_airline_version_valid_on_its_date(db):
    wrong = scalar(db, """
        select count(*) from gold.fact_flights f
        join gold.dim_carrier c on c.carrier_key = f.carrier_key
        join gold.dim_date d on d.date_key = f.date_key
        where d.full_date not between c.valid_from and c.valid_to""")
    assert wrong == 0


def test_flight_status_values(db):
    with db.cursor() as cur:
        cur.execute("select distinct flight_status from gold.fact_flights")
        assert {r[0] for r in cur.fetchall()} <= {"On time", "Delayed", "Cancelled", "Diverted"}


def test_cancelled_flights_have_a_reason(db):
    broken = scalar(db, """select count(*) from gold.fact_flights
                           where is_cancelled <> (cancellation_code is not null)""")
    assert broken == 0


def test_no_flight_is_cancelled_and_diverted(db):
    assert scalar(db, "select count(*) from gold.fact_flights where is_cancelled and is_diverted") == 0


def test_no_negative_delay_causes(db):
    broken = scalar(db, """select count(*) from gold.fact_flights
                           where carrier_delay_min < 0 or weather_delay_min < 0 or nas_delay_min < 0
                              or security_delay_min < 0 or late_aircraft_delay_min < 0""")
    assert broken == 0


def test_late_share_of_completed_flights(db):
    late = scalar(db, """select round(100.0 * count(*) filter (where flight_status = 'Delayed')
                         / count(*) filter (where not is_cancelled and not is_diverted), 1)
                         from gold.fact_flights""")
    assert float(late) == 22.7


def test_daily_kpis_match_fact(db):
    departures = scalar(db, "select sum(departures) from gold.agg_daily_airport_kpis")
    assert departures == EXPECTED_TOTAL


@pytest.mark.parametrize("view", VIEWS)
def test_reader_can_read_views(reader_db, view):
    assert scalar(reader_db, f"select count(*) from (select 1 from gold.{view} limit 1) v") >= 0


def test_reader_cannot_read_tables(reader_db):
    tables = ["fact_flights", "dim_date", "dim_time", "dim_carrier", "dim_airport", "dim_route",
              "agg_daily_airport_kpis", "weather_hourly", "load_audit"]
    for table in tables:
        with pytest.raises(psycopg2.errors.InsufficientPrivilege):
            scalar(reader_db, f"select count(*) from gold.{table}")
