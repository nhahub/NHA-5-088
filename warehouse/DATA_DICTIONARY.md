# FlightLens Gold layer: data dictionary

Every table and view in the `gold` schema of PostgreSQL, with what one row is, each column, its type, its meaning and an example value taken from the data. Row counts and examples come from the database after the July to December 2025 load. Each example is the first value found for that column, so examples in one table can come from different rows.

## How the tables link

```
                 dim_date (date_key)
                        |
dim_carrier ---- fact_flights ---- dim_airport (origin_airport_key, dest_airport_key)
(carrier_key)           |
                 dim_route (route_key)        dim_time (sched_dep_time_key, sched_arr_time_key)
```

- `fact_flights` holds one row per flight and the keys to the five dimensions (a star schema).
- `agg_daily_airport_kpis` is a daily summary per airport, built from the fact.
- `load_audit` holds the data-health checks of each month.
- The seven `vw_` views are the read-only layer. The dashboard reads `vw_flights`, `vw_airport_daily` and `vw_data_health`. The `powerbi_reader` login can read the views only, not the tables.
- Rows that break a data-quality rule are kept out of Gold. They are written to `silver_quarantine` by `spark/02b_silver_quality.ipynb` (6 rows: 1 in September, 4 in November, 1 in December) and are not loaded into PostgreSQL.

## Shared rules

- Times are local to the airport, as reported by BTS.
- Completed flight = not cancelled and not diverted. Percentages of delay and on-time use completed flights; the cancellation percentage uses all scheduled flights.
- A flight is Delayed when it arrives 15 or more minutes late. Status is decided in this order: Cancelled, Diverted, Delayed, On time.
- Delay-cause minutes are reported by BTS only for flights that arrived 15 or more minutes late; for other completed flights they are 0, and for cancelled or diverted flights they are empty.

## Tables

### fact_flights

Fact table. One row per scheduled flight (July to December 2025). Built by notebook 02, loaded by notebook 03. Partitioned by month on `date_key`. Primary key `(flight_key, date_key)`; a flight is unique on `(date_key, carrier_key, flight_number, origin_airport_key, dest_airport_key, sched_departure)`.

Rows: 3,554,937

| Column | Type | Meaning | Example |
|---|---|---|---|
| `flight_key` | integer | Surrogate key of the flight, numbered by the database. | 23732553 |
| `date_key` | integer | Date as a number, yyyymmdd (for example 20250715). Links to `dim_date`. | 20251128 |
| `carrier_key` | integer | Airline key. Links to `dim_carrier`. | 11 |
| `origin_airport_key` | integer | Key of the departure airport. Links to `dim_airport`. | 343 |
| `dest_airport_key` | integer | Key of the arrival airport. Links to `dim_airport`. | 163 |
| `route_key` | integer | Route key. Links to `dim_route`. | 6612 |
| `sched_dep_time_key` | integer | Hour of the scheduled departure, 0 to 23. Links to `dim_time`. | 16 |
| `sched_arr_time_key` | integer | Hour of the scheduled arrival, 0 to 23. Links to `dim_time`. | 17 |
| `flight_number` | integer | Flight number given by the airline. | 5068 |
| `tail_number` | text | Aircraft registration number. Empty for some cancelled flights. | N223JS |
| `sched_departure` | date and time | Scheduled departure date and time, local time at the departure airport. BTS 2400 is read as midnight of the next day. | 2025-11-28 16:26:00 |
| `actual_departure` | date and time | Scheduled departure plus the departure delay. Empty if the flight did not leave. | 2025-11-28 16:51:00 |
| `sched_arrival` | date and time | Scheduled arrival date and time, local time at the arrival airport. The hour is from BTS; the date is the one that puts it closest to the departure plus the scheduled flying time, using each airport's time zone (`lookups/airport_timezones.csv`), so short flights that gain an hour (ATL to BHM) and flights that cross the date line (Honolulu to Guam) get the right day. | 2025-11-28 17:19:00 |
| `actual_arrival` | date and time | Scheduled arrival plus the arrival delay. Empty if the flight did not arrive. | 2025-11-28 17:58:00 |
| `dep_delay_min` | integer | Departure delay in minutes. Negative means it left early. Empty if the flight did not leave. | 25 |
| `arr_delay_min` | integer | Arrival delay in minutes. Negative means it arrived early. Empty for cancelled and diverted flights. | 39 |
| `is_dep_delayed_15` | true/false | True if the flight left 15 or more minutes late. | True |
| `is_arr_delayed_15` | true/false | True if the flight arrived 15 or more minutes late. Empty for cancelled and diverted flights. | True |
| `taxi_out_min` | integer | Minutes from leaving the gate to take-off. | 13 |
| `taxi_in_min` | integer | Minutes from landing to reaching the gate. | 29 |
| `sched_elapsed_min` | integer | Scheduled gate-to-gate time in minutes. | 53 |
| `actual_elapsed_min` | integer | Actual gate-to-gate time in minutes. | 67 |
| `air_time_min` | integer | Minutes in the air. | 25 |
| `is_cancelled` | true/false | True if the flight was cancelled. | False |
| `is_diverted` | true/false | True if the flight landed at a different airport. | False |
| `cancellation_code` | text | Reason code for a cancelled flight: A = Carrier, B = Weather, C = National Air System, D = Security. Empty when not cancelled. | B |
| `flight_status` | text | Cancelled, Diverted, Delayed (arrived 15 or more minutes late) or On time. Checked in that order. | Delayed |
| `carrier_delay_min` | integer | Delay minutes caused by the airline (crew, maintenance, cleaning). | 25 |
| `weather_delay_min` | integer | Delay minutes caused by severe weather. | 0 |
| `nas_delay_min` | integer | Delay minutes caused by the National Air System (air traffic control, airport operations, heavy traffic). | 14 |
| `security_delay_min` | integer | Delay minutes caused by security (evacuation, screening lines). | 0 |
| `late_aircraft_delay_min` | integer | Delay minutes caused by the same aircraft arriving late from its previous flight. | 0 |
| `load_month` | text | Month the row belongs to, yyyy-mm. Used to reload one month without touching the others. | 2025-11 |
| `loaded_at` | date and time (with time zone) | When the row was loaded into the database. | 2026-11-21 23:53:14.843182+00:00 |

### dim_date

One row per calendar day of 2025 and 2026. Joined to the fact on `date_key`.

Rows: 730

| Column | Type | Meaning | Example |
|---|---|---|---|
| `date_key` | integer | Date as a number, yyyymmdd (for example 20250715). Links to `dim_date`. | 20250101 |
| `full_date` | date | Calendar date. | 2025-01-01 |
| `year` | integer | Year. | 2025 |
| `quarter` | integer | Quarter of the year, 1 to 4. | 1 |
| `month` | integer | Month number, 1 to 12. | 1 |
| `day_of_month` | integer | Day of the month, 1 to 31. | 1 |
| `day_of_week` | integer | Day of the week: 1 = Sunday, 2 = Monday ... 7 = Saturday. | 4 |
| `month_name` | text | Month name, for example July. | January |
| `day_name` | text | Day name, for example Monday. | Wednesday |
| `year_month` | text | Year and month, yyyy-mm. | 2025-01 |
| `is_weekend` | true/false | True on Saturday and Sunday. | False |
| `is_holiday` | true/false | True on a US federal holiday. | True |
| `holiday_name` | text | Name of the US federal holiday. Empty on other days. | New Year's Day |

### dim_time

One row per hour of the day (0 to 23). Joined to the fact twice: on `sched_dep_time_key` and on `sched_arr_time_key`.

Rows: 24

| Column | Type | Meaning | Example |
|---|---|---|---|
| `time_key` | integer | Hour of the day, 0 to 23. | 18 |
| `hour_label` | text | Hour as text, hh:00. | 18:00 |
| `bts_time_block` | text | BTS departure time block. Hours 0 to 5 are one block (0001-0559); the others are one hour each, for example 1400-1459. | 1800-1859 |
| `day_part` | text | Night (0 to 5), Morning (6 to 11), Afternoon (12 to 17) or Evening (18 to 23). | Evening |

### dim_carrier

One row per airline name (Slowly Changing Dimension Type 2). Joined to the fact on `carrier_key`.

When BTS gives an airline a new name, notebook 01 closes the current row (`valid_to` = the day before the run, `is_current` = false) and adds a new row with a new key, valid from the day of the run. Existing keys never change, so flights keep the name that was valid on their date. Notebook 02 links each flight to the row whose `valid_from` to `valid_to` holds the flight date.

Rows: 14 (14 airlines, no name change yet)

| Column | Type | Meaning | Example |
|---|---|---|---|
| `carrier_key` | integer | Key of this airline name. Links to `fact_flights`. | 1 |
| `carrier_code` | text | Airline code from BTS, for example AA. The same code appears once per name the airline had. | AA |
| `carrier_name` | text | Airline name, from the BTS carriers lookup. | American Airlines Inc. |
| `valid_from` | date | First day this name applies. 2025-01-01 for the first name of each airline. | 2025-01-01 |
| `valid_to` | date | Last day this name applies. 9999-12-31 while it is the current name. | 9999-12-31 |
| `is_current` | true/false | True for the name the airline has today. Exactly one row per airline is current. | True |

### dim_airport

One row per airport used in the data. Joined to the fact twice: on `origin_airport_key` and on `dest_airport_key`.

Rows: 351

| Column | Type | Meaning | Example |
|---|---|---|---|
| `airport_key` | integer | Airport key. Links to `dim_airport`. | 1 |
| `airport_code` | text | Three-letter airport code, for example JFK. | ABE |
| `airport_name` | text | Airport name, from the BTS airports lookup. | Lehigh Valley International |
| `city` | text | City the airport serves. | Allentown/Bethlehem/Easton |
| `state_code` | text | Two-letter state or territory code, for example NY. | PA |
| `state_name` | text | State or territory name. | Pennsylvania |
| `latitude` | decimal | Airport latitude in degrees, from the airports.csv lookup. | 40.651773 |
| `longitude` | decimal | Airport longitude in degrees, from the airports.csv lookup. | -75.442797 |

### dim_route

One row per origin and destination pair. Joined to the fact on `route_key`.

Rows: 6,695

| Column | Type | Meaning | Example |
|---|---|---|---|
| `route_key` | integer | Route key. Links to `dim_route`. | 1 |
| `origin_airport_key` | integer | Departure airport of the route. Links to `dim_airport`. | 1 |
| `dest_airport_key` | integer | Arrival airport of the route. Links to `dim_airport`. | 43 |
| `route_code` | text | Route as ORIGIN-DEST, for example JFK-LAX. | ABE-BNA |
| `distance_miles` | integer | Route distance in miles, from BTS. | 684 |
| `distance_group` | text | Distance band: Under 500, 500-999, 1000-1499, 1500-1999, 2000 and over. | 500-999 |
| `distance_group_order` | integer | Sort order of the distance band, 1 (shortest) to 5 (longest). | 2 |

### agg_daily_airport_kpis

One row per airport per day. Summary built by notebook 02 from the fact. Departure columns count the flights leaving the airport; arrival columns count the flights scheduled to land there. Delay-cause minutes are on the departure side.

Rows: 61,766

| Column | Type | Meaning | Example |
|---|---|---|---|
| `date_key` | integer | Date as a number, yyyymmdd (for example 20250715). Links to `dim_date`. | 20250901 |
| `airport_key` | integer | Airport key. Links to `dim_airport`. | 6 |
| `departures` | integer | Flights scheduled to leave the airport that day, including cancelled ones. | 15 |
| `departures_delayed_15` | integer | Departures that left 15 or more minutes late. | 2 |
| `cancelled` | integer | Departures that were cancelled. | 0 |
| `diverted` | integer | Departures that were diverted. | 0 |
| `avg_dep_delay_min` | decimal | Average departure delay in minutes of the flights that left. | -4.07 |
| `arrivals` | integer | Flights scheduled to land at the airport that day, including cancelled ones. | 15 |
| `arrivals_delayed_15` | integer | Arrivals that landed 15 or more minutes late. | 2 |
| `avg_arr_delay_min` | decimal | Average arrival delay in minutes of completed flights (not cancelled, not diverted). | -11.67 |
| `carrier_delay_min` | integer | Total airline delay minutes of the departures that day. | 0 |
| `weather_delay_min` | integer | Total weather delay minutes of the departures that day. | 0 |
| `nas_delay_min` | integer | Total National Air System delay minutes of the departures that day. | 86 |
| `security_delay_min` | integer | Total security delay minutes of the departures that day. | 0 |
| `late_aircraft_delay_min` | integer | Total late-aircraft delay minutes of the departures that day. | 27 |
| `load_month` | text | Month the row belongs to, yyyy-mm. Used to reload one month without touching the others. | 2025-09 |

### weather_hourly

Table. One row per airport per hour, local time of the airport (the same clock as the flight times). Built by `02b_weather` from the hourly weather that ingestion downloads from Open-Meteo. A flight links to it by its departure airport, date and scheduled departure hour.

Rows: 1,550,016

| Column | Type | Meaning | Example |
|---|---|---|---|
| `airport_key` | integer | Airport key. Links to `dim_airport`. | 87 |
| `date_key` | integer | Date as yyyymmdd. Links to `dim_date`. | 20250715 |
| `hour` | integer | Hour of the day, 0 to 23. Links to `dim_time`. | 18 |
| `temperature_c` | decimal | Air temperature, °C. | 24.5 |
| `precipitation_mm` | decimal | Rain and snow water in the hour, mm. | 1.2 |
| `snowfall_cm` | decimal | Snowfall in the hour, cm. | 0.0 |
| `wind_speed_kmh` | decimal | Average wind speed, km/h. | 14.8 |
| `wind_gust_kmh` | decimal | Strongest gust in the hour, km/h. | 31.0 |
| `cloud_cover_pct` | integer | Cloud cover, %. | 75 |
| `weather_code` | integer | WMO weather code from the source. | 61 |
| `weather_category` | text | The first that applies: Snow (any snowfall), Heavy rain (2.5 mm or more), Rain (more than 0.1 mm), Strong wind (gusts of 50 km/h or more), else Dry. | Rain |
| `category_order` | integer | 1 (Snow) to 5 (Dry), for sorting. | 3 |
| `load_month` | text | Month the row belongs to, yyyy-mm. | 2025-07 |

### load_audit

One row per data-health check per month (5 checks a month). Written by notebook 02, shown on the Data health page of the dashboard.

Rows: 30

| Column | Type | Meaning | Example |
|---|---|---|---|
| `load_month` | text | Month the row belongs to, yyyy-mm. Used to reload one month without touching the others. | 2025-07 |
| `check_name` | text | Check: rows_in_file, rows_in_gold, rows_quarantined, duplicate_flights or departures_in_daily_kpis. | rows_in_gold |
| `check_value` | integer | Value found by the check. | 631428 |
| `expected_value` | integer | Value the check must equal. Empty means the value is recorded only. | 631428 |
| `passed` | true/false | True if there is no expected value or the value equals it. | True |
| `checked_at` | date and time (with time zone) | When the check ran. | 2026-11-20 07:09:25.791923+00:00 |

## Views

### vw_flights

View. One row per flight, with every dimension already joined. Fact joined to all five dimensions. Used by the dashboard and for the export given to the ML work.

Rows: 3,554,937

| Column | Type | Meaning | Example |
|---|---|---|---|
| `flight_key` | integer | Surrogate key of the flight, numbered by the database. | 21935032 |
| `date_key` | integer | Date as a number, yyyymmdd (for example 20250715). Links to `dim_date`. | 20250723 |
| `full_date` | date | Calendar date. | 2025-07-23 |
| `year_month` | text | Year and month, yyyy-mm. | 2025-07 |
| `month_name` | text | Month name, for example July. | July |
| `day_name` | text | Day name, for example Monday. | Wednesday |
| `day_of_week` | integer | Day of the week: 1 = Sunday, 2 = Monday ... 7 = Saturday. | 4 |
| `is_weekend` | true/false | True on Saturday and Sunday. | False |
| `is_holiday` | true/false | True on a US federal holiday. | False |
| `holiday_name` | text | Name of the US federal holiday. Empty on other days. | Independence Day |
| `carrier_code` | text | Airline code from BTS, for example AA. | MQ |
| `carrier_name` | text | Airline name, from the BTS carriers lookup. | Envoy Air |
| `origin_code` | text | Departure airport code. | SDF |
| `origin_name` | text | Departure airport name. | Louisville Muhammad Ali International |
| `origin_city` | text | Departure city. | Louisville |
| `origin_state` | text | Departure state code. | KY |
| `dest_code` | text | Arrival airport code. | ORD |
| `dest_name` | text | Arrival airport name. | Chicago O'Hare International |
| `dest_city` | text | Arrival city. | Chicago |
| `dest_state` | text | Arrival state code. | IL |
| `route_code` | text | Route as ORIGIN-DEST, for example JFK-LAX. | SDF-ORD |
| `distance_miles` | integer | Route distance in miles, from BTS. | 286 |
| `distance_group` | text | Distance band: Under 500, 500-999, 1000-1499, 1500-1999, 2000 and over. | Under 500 |
| `distance_group_order` | integer | Sort order of the distance band, 1 (shortest) to 5 (longest). | 1 |
| `dep_hour` | integer | Hour of the scheduled departure, 0 to 23. | 18 |
| `dep_time_block` | text | BTS time block of the scheduled departure. | 1800-1859 |
| `dep_day_part` | text | Part of the day of the scheduled departure. | Evening |
| `flight_number` | integer | Flight number given by the airline. | 4220 |
| `tail_number` | text | Aircraft registration number. Empty for some cancelled flights. | N760MQ |
| `sched_departure` | date and time | Scheduled departure date and time, local time at the departure airport. BTS 2400 is read as midnight of the next day. | 2025-07-23 18:50:00 |
| `actual_departure` | date and time | Scheduled departure plus the departure delay. Empty if the flight did not leave. | 2025-07-23 18:44:00 |
| `sched_arrival` | date and time | Scheduled arrival date and time, local time at the arrival airport. The hour is from BTS; the date is the one that puts it closest to the departure plus the scheduled flying time, using each airport's time zone (`lookups/airport_timezones.csv`), so short flights that gain an hour (ATL to BHM) and flights that cross the date line (Honolulu to Guam) get the right day. | 2025-07-23 19:25:00 |
| `actual_arrival` | date and time | Scheduled arrival plus the arrival delay. Empty if the flight did not arrive. | 2025-07-23 19:18:00 |
| `dep_delay_min` | integer | Departure delay in minutes. Negative means it left early. Empty if the flight did not leave. | -6 |
| `arr_delay_min` | integer | Arrival delay in minutes. Negative means it arrived early. Empty for cancelled and diverted flights. | -7 |
| `is_dep_delayed_15` | true/false | True if the flight left 15 or more minutes late. | False |
| `is_arr_delayed_15` | true/false | True if the flight arrived 15 or more minutes late. Empty for cancelled and diverted flights. | False |
| `taxi_out_min` | integer | Minutes from leaving the gate to take-off. | 27 |
| `taxi_in_min` | integer | Minutes from landing to reaching the gate. | 13 |
| `sched_elapsed_min` | integer | Scheduled gate-to-gate time in minutes. | 95 |
| `actual_elapsed_min` | integer | Actual gate-to-gate time in minutes. | 94 |
| `air_time_min` | integer | Minutes in the air. | 54 |
| `is_cancelled` | true/false | True if the flight was cancelled. | False |
| `is_diverted` | true/false | True if the flight landed at a different airport. | False |
| `cancellation_code` | text | Reason code for a cancelled flight: A = Carrier, B = Weather, C = National Air System, D = Security. Empty when not cancelled. | B |
| `cancellation_reason` | text | The cancellation code written as text (Carrier, Weather, National Air System, Security). | Weather |
| `flight_status` | text | Cancelled, Diverted, Delayed (arrived 15 or more minutes late) or On time. Checked in that order. | On time |
| `carrier_delay_min` | integer | Delay minutes caused by the airline (crew, maintenance, cleaning). | 0 |
| `weather_delay_min` | integer | Delay minutes caused by severe weather. | 0 |
| `nas_delay_min` | integer | Delay minutes caused by the National Air System (air traffic control, airport operations, heavy traffic). | 0 |
| `security_delay_min` | integer | Delay minutes caused by security (evacuation, screening lines). | 0 |
| `late_aircraft_delay_min` | integer | Delay minutes caused by the same aircraft arriving late from its previous flight. | 0 |
| `dep_weather_category` | text | Weather at the departure airport in the hour of the scheduled departure: Snow, Heavy rain, Rain, Strong wind or Dry. Empty until the weather is loaded. | Rain |
| `dep_temperature_c` | decimal | Temperature at the departure airport in that hour, °C. | 24.5 |
| `dep_precipitation_mm` | decimal | Rain and snow water in that hour, mm. | 1.2 |
| `dep_snowfall_cm` | decimal | Snowfall in that hour, cm. | 0.0 |
| `dep_wind_gust_kmh` | decimal | Strongest wind gust in that hour, km/h. | 31.0 |

### vw_weather_delay

View. One row per month, departure airport and weather category. Only flights whose departure hour has weather. A ready summary for quick questions. The dashboard's weather page calculates the same from `vw_flights`.

| Column | Type | Meaning | Example |
|---|---|---|---|
| `year_month` | text | Year and month, yyyy-mm. | 2025-07 |
| `origin_code` | text | Departure airport code. | ORD |
| `origin_state` | text | Departure state code. | IL |
| `weather_category` | text | Snow, Heavy rain, Rain, Strong wind or Dry. | Heavy rain |
| `category_order` | integer | Sort order of the category, 1 (Snow) to 5 (Dry). | 2 |
| `flights` | integer | All scheduled flights in the group. | 120 |
| `completed_flights` | integer | Flights that were not cancelled and not diverted. | 104 |
| `delayed_flights` | integer | Flights that arrived 15 or more minutes late. | 52 |
| `cancelled_flights` | integer | Cancelled flights. | 14 |
| `delay_pct` | decimal | Delayed flights / completed flights × 100, one decimal. | 50.0 |
| `cancellation_pct` | decimal | Cancelled flights / all flights × 100, one decimal. | 11.7 |

### vw_carrier_monthly

View. One row per airline per month. Counts and percentages per airline.

Rows: 84

| Column | Type | Meaning | Example |
|---|---|---|---|
| `carrier_code` | text | Airline code from BTS, for example AA. | AA |
| `carrier_name` | text | Airline name, from the BTS carriers lookup. | American Airlines Inc. |
| `year_month` | text | Year and month, yyyy-mm. | 2025-07 |
| `flights` | integer | All scheduled flights in the group. | 87852 |
| `completed_flights` | integer | Flights that were not cancelled and not diverted. | 84378 |
| `on_time_flights` | integer | Flights with status On time. | 54862 |
| `delayed_flights` | integer | Flights with status Delayed (arrived 15 or more minutes late). | 29516 |
| `cancelled_flights` | integer | Cancelled flights. | 2959 |
| `diverted_flights` | integer | Diverted flights. | 515 |
| `on_time_pct` | decimal | On-time flights / completed flights x 100, one decimal. | 65.0 |
| `cancellation_pct` | decimal | Cancelled flights / all scheduled flights x 100, one decimal. | 3.4 |
| `avg_arr_delay_min` | decimal | Average arrival delay in minutes of completed flights of the airline. | 27.0 |

### vw_route_performance

View. One row per route, airline and month. Counts and percentages per route.

Rows: 58,995

| Column | Type | Meaning | Example |
|---|---|---|---|
| `route_code` | text | Route as ORIGIN-DEST, for example JFK-LAX. | ABE-BNA |
| `origin_code` | text | Departure airport code. | ABE |
| `origin_city` | text | Departure city. | Allentown/Bethlehem/Easton |
| `origin_state` | text | Departure state code. | PA |
| `dest_code` | text | Arrival airport code. | BNA |
| `dest_city` | text | Arrival city. | Nashville |
| `dest_state` | text | Arrival state code. | TN |
| `distance_miles` | integer | Route distance in miles, from BTS. | 684 |
| `distance_group` | text | Distance band: Under 500, 500-999, 1000-1499, 1500-1999, 2000 and over. | 500-999 |
| `distance_group_order` | integer | Sort order of the distance band, 1 (shortest) to 5 (longest). | 2 |
| `carrier_code` | text | Airline code from BTS, for example AA. | G4 |
| `carrier_name` | text | Airline name, from the BTS carriers lookup. | Allegiant Air |
| `year_month` | text | Year and month, yyyy-mm. | 2025-07 |
| `flights` | integer | All scheduled flights in the group. | 9 |
| `completed_flights` | integer | Flights that were not cancelled and not diverted. | 9 |
| `delayed_flights` | integer | Flights with status Delayed (arrived 15 or more minutes late). | 1 |
| `cancelled_flights` | integer | Cancelled flights. | 0 |
| `delay_pct` | decimal | Delayed flights / completed flights x 100, one decimal. | 11.1 |
| `avg_arr_delay_min` | decimal | Average arrival delay in minutes of completed flights on the route. | 26.9 |

### vw_delay_causes

View. One row per day, airline, origin airport and delay cause. Only flights with status Delayed. BTS records cause minutes only for flights that arrived 15 or more minutes late.

Rows: 733,250

| Column | Type | Meaning | Example |
|---|---|---|---|
| `full_date` | date | Calendar date. | 2025-07-01 |
| `year_month` | text | Year and month, yyyy-mm. | 2025-07 |
| `carrier_code` | text | Airline code from BTS, for example AA. | AA |
| `carrier_name` | text | Airline name, from the BTS carriers lookup. | American Airlines Inc. |
| `origin_code` | text | Departure airport code. | ABQ |
| `origin_city` | text | Departure city. | Albuquerque |
| `origin_state` | text | Departure state code. | NM |
| `cause` | text | Delay cause: Carrier, Weather, National Air System, Security or Late aircraft. | Carrier |
| `delay_minutes` | integer | Total delay minutes of this cause. | 342 |
| `flights_with_cause` | integer | Delayed flights that have minutes for this cause. | 2 |

### vw_airport_daily

View. One row per airport per day. `agg_daily_airport_kpis` with the date and airport names joined.

Rows: 61,766

| Column | Type | Meaning | Example |
|---|---|---|---|
| `full_date` | date | Calendar date. | 2025-09-01 |
| `year_month` | text | Year and month, yyyy-mm. | 2025-09 |
| `day_name` | text | Day name, for example Monday. | Monday |
| `airport_code` | text | Three-letter airport code, for example JFK. | ACK |
| `airport_name` | text | Airport name, from the BTS airports lookup. | Nantucket Memorial |
| `city` | text | City the airport serves. | Nantucket |
| `state_code` | text | Two-letter state or territory code, for example NY. | MA |
| `state_name` | text | State or territory name. | Massachusetts |
| `latitude` | decimal | Airport latitude in degrees, from the airports.csv lookup. | 41.253101 |
| `longitude` | decimal | Airport longitude in degrees, from the airports.csv lookup. | -70.060204 |
| `departures` | integer | Flights scheduled to leave the airport that day, including cancelled ones. | 15 |
| `departures_delayed_15` | integer | Departures that left 15 or more minutes late. | 2 |
| `cancelled` | integer | Departures that were cancelled. | 0 |
| `diverted` | integer | Departures that were diverted. | 0 |
| `avg_dep_delay_min` | decimal | Average departure delay in minutes of the flights that left. | -4.07 |
| `arrivals` | integer | Flights scheduled to land at the airport that day, including cancelled ones. | 15 |
| `arrivals_delayed_15` | integer | Arrivals that landed 15 or more minutes late. | 2 |
| `avg_arr_delay_min` | decimal | Average arrival delay in minutes of completed flights (not cancelled, not diverted). | -11.67 |
| `carrier_delay_min` | integer | Total airline delay minutes of the departures that day. | 0 |
| `weather_delay_min` | integer | Total weather delay minutes of the departures that day. | 0 |
| `nas_delay_min` | integer | Total National Air System delay minutes of the departures that day. | 86 |
| `security_delay_min` | integer | Total security delay minutes of the departures that day. | 0 |
| `late_aircraft_delay_min` | integer | Total late-aircraft delay minutes of the departures that day. | 27 |

### vw_data_health

View. Same rows as `load_audit`. Read by the Data health page of the dashboard.

Rows: 30

| Column | Type | Meaning | Example |
|---|---|---|---|
| `load_month` | text | Month the row belongs to, yyyy-mm. Used to reload one month without touching the others. | 2025-07 |
| `check_name` | text | Check: rows_in_file, rows_in_gold, rows_quarantined, duplicate_flights or departures_in_daily_kpis. | rows_in_gold |
| `check_value` | integer | Value found by the check. | 631428 |
| `expected_value` | integer | Value the check must equal. Empty means the value is recorded only. | 631428 |
| `passed` | true/false | True if there is no expected value or the value equals it. | True |
| `checked_at` | date and time (with time zone) | When the check ran. | 2026-11-20 07:09:25.791923+00:00 |

## Export for the delay model

### flights_v1.parquet

File, written by `04_export_ml` to `EXPORTS_DIR` (never committed). One row per flight, from `vw_flights` plus features made in the notebook. The model predicts **2 hours before the scheduled departure** (the cutoff), so every feature is known at that time: it comes from the schedule, from the days before the flight, or from what happened that day before the cutoff. The notebook stops if a feature uses anything after the cutoff.

Rows: 3,554,937 (61,276 have no arrival result: cancelled or diverted). Columns: 49.

Do not use as features: `flight_status`, `is_arr_delayed_15` (the target), `is_dep_delayed_15`, `is_cancelled`, `is_diverted` (they give the answer away), `year_month` (the test months are never seen in training) and `day_name` (the same as `day_of_week`). Split by date: train July to October, validate November, test December.

Example row: Southwest (WN) from ATL to MCO, 2025-07-15, scheduled at 10:00 (a real row of the file).

| Column | Type | Meaning | Example |
|---|---|---|---|
| `full_date` | date | Flight date (local). | 2025-07-15 |
| `year_month` | text | Month, yyyy-mm. Not a feature. | 2025-07 |
| `day_name` | text | Weekday name. Not a feature. | Tuesday |
| `day_of_week` | integer | 1 = Sunday, 2 = Monday ... 7 = Saturday. | 3 |
| `is_weekend` | true/false | Saturday or Sunday. | False |
| `is_holiday` | true/false | US federal holiday. | False |
| `carrier_code` | text | Airline code. | WN |
| `origin_code` | text | Departure airport. | ATL |
| `dest_code` | text | Arrival airport. | MCO |
| `distance_miles` | integer | Route distance. | 404 |
| `distance_group` | text | Distance band. | Under 500 |
| `dep_hour` | integer | Scheduled departure hour, local. | 10 |
| `sched_elapsed_min` | integer | Scheduled flying time, minutes. | 95 |
| `flight_status` | text | On time, Delayed, Cancelled or Diverted. Not a feature. | On time |
| `is_arr_delayed_15` | true/false | **Target**: arrived 15 or more minutes late. Empty when cancelled or diverted. | False |
| `is_dep_delayed_15` | true/false | Left 15 or more minutes late. Not a feature. | True |
| `is_cancelled` | true/false | Cancelled. Not a feature. | False |
| `is_diverted` | true/false | Diverted. Not a feature. | False |
| `dep_weather_category` | text | Weather at the departure airport in the scheduled departure hour (see `weather_hourly`). | Dry |
| `dep_temperature_c` | decimal | Temperature then, °C. | 30.4 |
| `dep_precipitation_mm` | decimal | Rain and snow water in that hour, mm. | 0.0 |
| `dep_snowfall_cm` | decimal | Snowfall in that hour, cm. | 0.0 |
| `dep_wind_gust_kmh` | decimal | Strongest gust in that hour, km/h. | 19.8 |
| `arr_hour` | integer | Scheduled arrival hour, local. | 12 |
| `tail_leg_of_day` | decimal | Order of this flight among the plane's flights that day (1 = first). Empty without a tail number. | 3 |
| `tail_prev_turn_min` | decimal | Scheduled minutes between the landing of the plane's previous flight and this departure. Empty if the previous flight did not land at this airport. | 40 |
| `origin_hour_departures` | integer | Flights scheduled to leave the departure airport in the same hour. | 45 |
| `dest_hour_arrivals` | integer | Flights scheduled to land at the arrival airport in the same hour. | 18 |
| `route_delay_rate_before` | decimal | Late share of the route on the days before the flight (empty below 30 flights). | 0.426 |
| `carrier_delay_rate_before` | decimal | Late share of the airline on the days before the flight. | 0.32 |
| `origin_hour_delay_rate_before` | decimal | Late share of the departure airport in that hour on the days before the flight. | 0.16 |
| `arr_weather_category` | text | Weather at the arrival airport in the scheduled arrival hour. | Rain |
| `arr_temperature_c` | decimal | Temperature then, °C. | 25.0 |
| `arr_precipitation_mm` | decimal | Rain and snow water in that hour, mm. | 1.8 |
| `arr_snowfall_cm` | decimal | Snowfall in that hour, cm. | 0.0 |
| `arr_wind_gust_kmh` | decimal | Strongest gust in that hour, km/h. | 23.4 |
| `prev_leg_dep_delay_min` | decimal | Departure delay of the plane's previous flight today, if it left before the cutoff. | -2 |
| `prev_leg_delay_minus_turn` | decimal | That delay minus `tail_prev_turn_min`. Above 0: the plane will likely arrive after our departure time. | -42 |
| `prev_leg_cancelled` | decimal | 1 if the plane's previous flight was cancelled (known only if it was due before the cutoff), else 0. | 0 |
| `origin_today_late_share` | decimal | Share of the flights that already left the departure airport today, before the cutoff, that left 15 or more minutes late (empty below 5 flights). | 0.15 |
| `origin_today_avg_dep_delay` | decimal | Their average departure delay, minutes. | 2.7 |
| `origin_today_departed` | integer | How many left the departure airport today before the cutoff. | 107 |
| `dest_arrivals_6h_flights` | decimal | Flights that landed at the arrival airport in the 6 hours before the cutoff (in UTC). | 41 |
| `dest_arrivals_6h_late_share` | decimal | Share of them that landed 15 or more minutes late (empty below 5 flights). | 0.439 |
| `dest_arrivals_6h_avg_delay` | decimal | Their average arrival delay, minutes. | 47.2 |
| `carrier_departures_6h_flights` | decimal | Flights of the same airline, from any airport, that left in the 6 hours before the cutoff. | 524 |
| `carrier_departures_6h_late_share` | decimal | Share of them that left 15 or more minutes late. | 0.139 |
| `carrier_departures_6h_avg_delay` | decimal | Their average departure delay, minutes. | 10.4 |
| `prev2_leg_dep_delay_min` | decimal | Departure delay of the plane two flights back, if it left before the cutoff. | -5 |

Times are local to each airport in the flight data. For the "6 hours before the cutoff" features they are turned into UTC with `lookups/airport_timezones.csv`; the scheduled arrival in UTC is the departure plus `sched_elapsed_min`, so flights that cross the date line (Honolulu to Guam) are right.
