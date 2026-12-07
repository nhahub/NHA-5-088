# Dashboard

Power BI report connected to the PostgreSQL Gold views. It answers business questions Q1–Q6 and shows the health of every data load.

**Owner:** Nepal Adel Ali (Analytics Engineer)

---

## Pages

| Page | Shows | Questions |
|---|---|---|
| Overview | Flights, on-time %, cancellation %, average delay, monthly trend, worst airports, delay causes, carriers | Q3 (Q1, Q2, Q4) |
| Airports | Airports by location, 10 worst airports, daily delay %, cancellations by reason | Q1 |
| Carriers | On-time and cancellation % per carrier, monthly trend, scorecard | Q4 |
| Delay causes | Delay minutes by cause, month, carrier and airport | Q2 |
| Routes and distance | 20 worst routes (min. 100 flights), delay % by distance, distance vs delay, destinations from an origin | Q5, Q6 |
| Time patterns | Delay % by month, weekday and hour, hour × weekday heatmap | Q3 |
| Weather | Delay % and cancellation % by weather at the departure airport, airports with the most departures in bad weather, monthly delay % in dry vs bad weather | Q2 |
| Data health | Last load, rows loaded, quality checks, quarantined rows | Trust in the data |

Every page has the same frame: page navigation on the left, filters for date range, carrier, airport and state (synced across pages), four KPI cards and four charts (FR-08). The Data health page filters by load month.

---

## Project Architecture

* `FlightLens_Dashboard.pbip` — open this file in Power BI Desktop
* `FlightLens_Dashboard.SemanticModel/` — the data model in TMDL: tables, relationship and measures
* `FlightLens_Dashboard.Report/` — the eight report pages
* `flightlens_theme.json` — colors and fonts: dark navy palette like the Ops Center (background `#0D1626`, blue `#5FA8D3`, amber `#D9A54F`, rose `#D46F7E`, text `#E3E9F2`), Segoe UI

The report is saved as a Power BI Project (PBIP), so every page and measure is a text file that Git can compare.

---

## Data Model

| Table | Source | Rows |
|---|---|---|
| Flights | `gold.vw_flights` (23 columns, plus `weather_order` to sort the weather categories) | 3,554,937 |
| Airports | `gold.vw_airport_daily`, one row per airport | 351 |
| DataHealth | `gold.vw_data_health` | 30 |

Relationship: `Airports[airport_code]` 1 → * `Flights[origin_code]`, so the airport and state filters select departures from those airports.

### Main measures

| Measure | Definition |
|---|---|
| Total Flights | all scheduled flights |
| Completed Flights | On time + Delayed (not cancelled, not diverted) |
| On Time % | on-time flights / completed flights |
| Delay % | flights 15+ minutes late / completed flights |
| Cancellation % | cancelled flights / all flights |
| Avg Arrival Delay (min) | average arrival delay of completed flights |
| Carrier / Weather / NAS / Security / Late Aircraft Delay (min) | delay minutes by cause (BTS fills them only for flights 15+ minutes late) |
| Bad Weather Flights | flights that left in snow, heavy rain, rain or strong wind (weather at the departure airport in the hour of the scheduled departure) |
| Delay % Dry / Delay % Bad Weather | Delay % of the flights that left in dry weather / in bad weather |

These are the same definitions as the PostgreSQL views, so the dashboard and the assistant give the same numbers.

---

## Checked Results

With no filters the report shows the same numbers as PostgreSQL:

| | Value |
|---|---|
| Flights | 3,554,937 |
| On-time % | 77.3% |
| Delay % | 22.7% |
| Cancellation % | 1.4% |
| Avg arrival delay | 9.1 min |

---

## How To Open

1. Load the warehouse first (see [`warehouse/README.md`](../warehouse/README.md)) and make sure Docker Desktop and the `flightlens-pg` container are running.
2. Open `FlightLens_Dashboard.pbip` in Power BI Desktop.
3. Click **Refresh**. On the first refresh choose **Database**, user `powerbi_reader`, and the reader password from your `.env`. If Power BI asks about encryption, click **OK** (the database runs on your own computer).

---

## Notes

* The airport map is a scatter chart of longitude and latitude, because the Azure Maps visual can be turned off by an organization's Power BI settings.
* The worst-airport lists only rank airports with at least 1,000 completed flights, so very small airports do not fill the list.
