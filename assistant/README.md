# assistant/ - FlightLens assistant API

Owner: Abdelrahman Mahmoud Mohamed.

A small web API (FastAPI) on top of the project. It covers processes 8.0 and 9.0 of the data flow diagram (`docs/04_analysis_design/FlightLens_DFD_Level1.svg`):

| Endpoint | What it does | Needs |
|---|---|---|
| `POST /predict` | Will this flight arrive 15 or more minutes late? Uses the model from `ml/` | `delay_model.txt` and `model_meta.json` in `ML_OUTPUT_DIR`, `flights_v1.parquet` in `EXPORTS_DIR` |
| `POST /ask` | Answers a question in plain English: a language model writes one SQL query, the API checks it and runs it read-only on PostgreSQL | PostgreSQL running (Docker container `flightlens-pg`), `READER_PASSWORD` and `LLM_API_KEY` in `.env` |
| `GET /health` | Is the API up, how many flights and features it loaded | |

## How to run

1. Install the packages of the repo: `pip install -r requirements.txt`
2. Run `ml/notebooks/02_model.ipynb` once (it writes the model to `ML_OUTPUT_DIR`), or copy `delay_model.txt` and `model_meta.json` there.
3. For `/ask` only: get a free key from Google AI Studio (`aistudio.google.com` > Get API key) and put it in `.env` as `LLM_API_KEY=...`. The key stays in `.env` and is never committed. `LLM_MODEL` sets the model name (default `gemini-flash-lite-latest`: it always points to the current fast model and answers in about a second).
4. From the top of the repo:

```
uvicorn assistant.api:app --reload
```

5. Open `http://localhost:8000/docs`. Every endpoint has a **Try it out** button with an example already filled in.

Loading takes about 10 seconds (the model and 3.5 million flights) and uses about 1.5 GB of RAM.

## POST /predict

The request has the 5 things a planner knows: carrier, origin airport, destination airport, date and scheduled departure hour.

```json
{"carrier_code": "WN", "origin_code": "ATL", "dest_code": "MCO", "date": "2025-12-20", "dep_hour": 19}
```

```json
{"carrier_code": "WN", "origin_code": "ATL", "dest_code": "MCO", "date": "2025-12-20", "dep_hour": 19,
 "threshold": 0.192, "flights_found": 1,
 "flights": [{"delay_probability": 0.716, "prediction": "delayed", "actual": "delayed"}]}
```

How it works:

1. The codes are checked against `allowed_codes` in `model_meta.json`. An unknown code, or an hour outside 0-23, gives **error 400**. Codes can be lower case.
2. The model needs 40 columns, not 5 (for example the delay of the plane's previous flight, the delays at the airport today before the cutoff, the weather). The API finds the scheduled flight in `flights_v1.parquet` and takes the other columns from it. A flight that is not in the data (outside July to December 2025) gives **error 404**.
3. The columns are given to the model in the order of `features` in `model_meta.json`, with the codes as categories, as in `ml/notebooks/02_model.ipynb`.
4. `prediction` is `delayed` when the probability is `threshold` (0.192) or more. The threshold comes from `model_meta.json` (chosen on November for 70% recall).
5. `actual` is what really happened, to compare in the demo (`Cancelled` or `Diverted` when there is no arrival).

If several flights of the same carrier fly the same route in the same hour, each one gets an answer.

**Limit:** the API replays 2025 flights. A live version would need today's data (previous flight of the plane, airport delays, weather forecast) instead of `flights_v1.parquet`.

## POST /ask

```json
{"question": "Which carrier had the highest delay percentage in December 2025?"}
```

The answer has the question, the SQL that was run, the column names and up to 200 rows.

Safety, in three layers:

1. The language model only sees the `gold.vw_*` views and their columns (read from the database each time).
2. The SQL must be a single `SELECT` (or `WITH ... SELECT`). Anything with `;` in the middle or a word such as `insert`, `update`, `delete`, `drop`, `alter`, `create`, `grant`, `truncate` is refused with **error 400**, before it reaches the database.
3. The query runs as `powerbi_reader` in a read-only session with a 15-second limit. That login can read the views and nothing else, so even a query on a table is refused by PostgreSQL.

Errors: no `LLM_API_KEY` or PostgreSQL not running gives **error 503**; a problem with the language model service gives **error 502**, and no answer within 60 seconds gives **error 504**.

## Tests

```
pytest assistant/tests -v
```

`assistant/tests/test_api.py` checks `/health`, a known flight, lower-case codes, errors 400 and 404, and that the API prepares the columns like the model notebook (ROC-AUC on a December sample above 0.79). The `/ask` tests fake the language model and need PostgreSQL: they check that a SELECT runs, that `DROP`, two statements and `WITH ... DELETE` are refused, and that a table cannot be read. Tests are skipped on a computer without the model files, the parquet file or the database (as in CI).
