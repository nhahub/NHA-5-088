# FlightLens: US Flight Performance Data Platform

FlightLens is an end-to-end data platform built on six months of US domestic flights. It takes the raw files published by the Bureau of Transportation Statistics (BTS), cleans and tests them, and turns them into a data warehouse, a Power BI dashboard and a delay-prediction model. The goal is to help airline and airport managers see where, when and why flights are delayed or cancelled.

Capstone project for the **Digital Egypt Pioneers Initiative (DEPI), Round 5**, track **AI & Data Science – Microsoft Data Engineer**.

![FlightLens infographic](docs/07_final_presentation/FlightLens_Infographic.png)

---

## Project Information

| | |
|---|---|
| Training provider | Skills Dynamix |
| Group | Group 3 · ALX5_AIS5_S6 |
| Instructor | Ahmed Essam Azab |
| Team | Asmaa Adel Ali, Mosaab Mohamed Mohamed, Nepal Adel Ali, Omar Emad Hamdy, Abdelrahman Mahmoud Mohamed |

---

## Project Documents

| Phase | Documents |
|---|---|
| 1. Project Planning & Management | [Project Proposal](docs/01_project_planning/FlightLens_Project_Proposal.pdf) |
| 2. Literature Review | [Literature Review](docs/02_literature_review/FlightLens_Literature_Review.pdf) |
| 3. Requirements Gathering | [Requirements Specification](docs/03_requirements/FlightLens_Requirements_Specification.pdf) |
| 4. System Analysis & Design | [System Analysis & Design](docs/04_analysis_design/FlightLens_System_Analysis_Design.pdf), [Data Flow Diagram](docs/04_analysis_design/FlightLens_DFD_Level1.svg), [Activity Diagram](docs/04_analysis_design/FlightLens_Activity_Diagram.svg) |
| 5. Implementation | The source code in this repository (see [Repository Structure](#repository-structure)) |
| 6. Testing | [Test Plan](docs/06_testing/FlightLens_Test_Plan.pdf) |
| 7. Final Presentation | [Presentation](docs/07_final_presentation/FlightLens_Presentation.pdf), [Infographic](docs/07_final_presentation/FlightLens_Infographic.png), [Demo video](docs/07_final_presentation/FlightLens_Demo.mp4) |

Technical documentation:

| Document | Content |
|---|---|
| [LOCAL_SETUP.md](LOCAL_SETUP.md) | How to set up the project and the order to run it |
| [warehouse/DATA_DICTIONARY.md](warehouse/DATA_DICTIONARY.md) | Every Gold table, view and model column |
| [dashboard/USER_MANUAL.md](dashboard/USER_MANUAL.md) | How to use the Power BI report |
| README in each folder | What the folder does and how to run it |

---

## Data

| | |
|---|---|
| Source | BTS Airline On-Time Performance (US Department of Transportation) and hourly weather per airport from Open-Meteo |
| Coverage | US domestic flights, July to December 2025 |
| Volume | 3,554,943 flights |
| Licence | US government public data, free to use |

---

## Architecture

| Layer | What it does | Tools |
|---|---|---|
| Ingestion | Monthly BTS download, Bronze load and hourly weather | Python, Apache Airflow |
| Processing | Bronze, Silver and Gold layers with a data-quality quarantine in Silver | PySpark, Delta Lake |
| Warehouse | Star schema: `fact_flights`, 5 dimensions and 7 read-only views | PostgreSQL |
| Dashboard | 8 report pages for managers | Power BI |
| Delay model | Predicts a late arrival 2 hours before departure | LightGBM, MLflow |
| Assistant | `/predict` for the model and `/ask` for plain-English questions answered with read-only SQL | FastAPI |
| Automation | Containers, checks on every pull request and 129 automated tests | Docker, GitHub Actions, pytest |

---

## Results

| | |
|---|---|
| Flights delayed 15+ minutes | 22.7% (cancelled: 1.4%) |
| Worst and best month | July 28.9% delayed, September 16.6% |
| Delayed when it snows at departure | 63.9%, vs 21.3% in dry weather |
| Delay model on the December test set | ROC-AUC 0.817, catches 78.5% of late flights 2 hours before departure |

---

## Dashboard

| Page | What it shows |
|---|---|
| Overview | Flights, on-time %, cancellation %, average delay, monthly trend, worst airports, delay causes and carriers |
| Airports | Airports on the map, the 10 worst airports, daily delay % and cancellations by reason |
| Carriers | On-time and cancellation % per carrier, monthly trend and a scorecard |
| Delay causes | Delay minutes by cause, month, carrier and airport |
| Routes and distance | The 20 worst routes, delay % by distance and destinations from an origin |
| Time patterns | Delay % by month, weekday and hour |
| Weather | Delay and cancellation % by the weather at the departure airport |
| Data health | Last load, rows loaded, quality checks and quarantined rows |

Every page has the same filters for date range, carrier, airport and state. More details are in [dashboard/README.md](dashboard/README.md).

---

## Repository Structure

| Folder | Content | Owner |
|---|---|---|
| [`ingestion/`](ingestion/) | BTS download, Bronze notebook, hourly weather per airport and the Airflow DAGs (`ingestion/dags/`) | Asmaa Adel Ali |
| [`spark/`](spark/) | Silver notebooks: cleaning, data-quality quarantine and Delta Lake | Mosaab Mohamed Mohamed |
| [`warehouse/`](warehouse/) | Gold notebooks (dimensions with airline-name history, fact table, weather, PostgreSQL load and the export for the model), SQL scripts and tests | Nepal Adel Ali |
| [`dashboard/`](dashboard/) | Power BI project (8 pages) and theme | Nepal Adel Ali |
| [`lookups/`](lookups/) | The lookup files used by the Gold layer (airlines, airports, coordinates, states and airport time zones) | Nepal Adel Ali |
| [`ml/`](ml/) | Delay model notebooks: data check, baselines, LightGBM and MLflow | Omar Emad Hamdy |
| [`assistant/`](assistant/) | FastAPI web API with `/predict` and `/ask` | Abdelrahman Mahmoud Mohamed |
| [`ops_center/`](ops_center/) | FlightLens Ops Center, the live demo page: map replay of a December day, network dashboard, delay predictions and Ask FlightLens | Nepal Adel Ali |
| [`orchestration/`](orchestration/) | Airflow in Docker; it runs the DAGs from `ingestion/dags/` | Abdelrahman Mahmoud Mohamed |
| [`.github/`](.github/) | GitHub Actions checks on every pull request | Abdelrahman Mahmoud Mohamed |
| [`tools/hadoop/`](tools/hadoop/) | `winutils.exe` and `hadoop.dll` so Spark can write files on Windows | Nepal Adel Ali |
| [`docs/`](docs/) | Project documents for every DEPI phase | All members |
| [`tests/`](tests/) | Where the tests of each part are | All members |
| [`data/`](data/) | Where the data lives (outside the repository) | All members |

---

## Getting Started

Every team member runs the notebooks in VS Code on their own PC, with one `.env` file at the top of the repository for all folders and passwords. The monthly download, the Bronze load and the hourly weather also run in Airflow, and Silver and Gold run from their notebooks.

| File | Purpose |
|---|---|
| [`LOCAL_SETUP.md`](LOCAL_SETUP.md) | One-time setup and run order (start here) |
| [`.env.example`](.env.example) | Every setting the code needs (copy it to `.env`) |
| [`requirements.txt`](requirements.txt) | Python packages for the whole repository |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Branches, pull requests and folder owners |

Data files (CSV, Parquet and Delta tables) and `.env` are never committed. The data is rebuilt on each PC by running the pipeline, starting from the public BTS download.
