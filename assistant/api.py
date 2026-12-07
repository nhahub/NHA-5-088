# FlightLens assistant: a small web API with two endpoints
#   POST /predict  -> will this flight arrive 15+ minutes late? (uses the model from ml/)
#   POST /ask      -> answer a question in plain English with a read-only SQL query on PostgreSQL
#
# Run from the top of the repo:
#   uvicorn assistant.api:app --reload
# then open http://localhost:8000/docs to try it in the browser.

import decimal
import json
import os
import re
from pathlib import Path

import lightgbm
import pandas as pd
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ---------------------------------------------------------------
# 1. Settings from .env at the top of the repo (never committed)
# ---------------------------------------------------------------
repo_root = Path(__file__).resolve().parent.parent

settings = {}
env_file = repo_root / ".env"
if env_file.exists():
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            settings[key.strip()] = value.strip()

# A setting that is also an environment variable (as in Docker) wins over .env
for key in ["EXPORTS_DIR", "ML_OUTPUT_DIR", "POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB",
            "READER_PASSWORD", "LLM_API_KEY", "LLM_MODEL"]:
    if key in os.environ:
        settings[key] = os.environ[key]

# ---------------------------------------------------------------
# 2. Load the model, its description and the flights file once, when the API starts
# ---------------------------------------------------------------
ml_dir = Path(settings["ML_OUTPUT_DIR"])
model = lightgbm.Booster(model_file=str(ml_dir / "delay_model.txt"))
meta = json.loads((ml_dir / "model_meta.json").read_text(encoding="utf-8"))
THRESHOLD = meta["threshold"]

# Only the columns we need: the 40 features, the date, and the real result (to compare in the demo)
columns_to_read = meta["features"] + ["full_date", "is_arr_delayed_15", "flight_status"]
flights = pd.read_parquet(Path(settings["EXPORTS_DIR"]) / "flights_v1.parquet", columns=columns_to_read)
flights["full_date"] = flights["full_date"].astype(str)
print(f"model loaded ({len(meta['features'])} features, threshold {THRESHOLD}), {len(flights):,} flights loaded")

app = FastAPI(title="FlightLens assistant",
              description="Predict flight delays and answer questions about US flights (July to December 2025)")

# Let a page opened from a file or another local port (the Ops Center demo) call the API.
# The API only reads data, and it runs on the local computer.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])


@app.get("/health")
def health():
    return {"status": "ok", "flights": len(flights), "features": len(meta["features"]), "threshold": THRESHOLD}


# ---------------------------------------------------------------
# 3. POST /predict
# ---------------------------------------------------------------
class FlightRequest(BaseModel):
    carrier_code: str
    origin_code: str
    dest_code: str
    date: str
    dep_hour: int

    model_config = {"json_schema_extra": {"examples": [
        {"carrier_code": "WN", "origin_code": "ATL", "dest_code": "MCO", "date": "2025-12-20", "dep_hour": 19}]}}


@app.post("/predict")
def predict(request: FlightRequest):
    carrier = request.carrier_code.strip().upper()
    origin = request.origin_code.strip().upper()
    dest = request.dest_code.strip().upper()

    # 3a. Unknown codes -> error 400
    if carrier not in meta["allowed_codes"]["carrier_code"]:
        raise HTTPException(status_code=400, detail=f"unknown carrier code: {carrier}")
    if origin not in meta["allowed_codes"]["origin_code"]:
        raise HTTPException(status_code=400, detail=f"unknown origin airport: {origin}")
    if dest not in meta["allowed_codes"]["dest_code"]:
        raise HTTPException(status_code=400, detail=f"unknown destination airport: {dest}")
    if request.dep_hour < 0 or request.dep_hour > 23:
        raise HTTPException(status_code=400, detail="dep_hour must be between 0 and 23")

    # 3b. The model needs 40 columns; the request has 5.
    #     We find the scheduled flight in flights_v1.parquet and take the other columns from it.
    match = flights[(flights["carrier_code"] == carrier)
                    & (flights["origin_code"] == origin)
                    & (flights["dest_code"] == dest)
                    & (flights["full_date"] == request.date)
                    & (flights["dep_hour"] == request.dep_hour)]
    if len(match) == 0:
        raise HTTPException(status_code=404,
                            detail="no scheduled flight with this carrier, route, date and hour (data covers 2025-07-01 to 2025-12-31)")

    # 3c. Same columns, same order and same types as when the model was trained
    rows = match[meta["features"]].copy()
    for c in meta["features"]:
        if c in meta["categorical_features"]:
            rows[c] = rows[c].astype("category")
        elif c in ["is_weekend", "is_holiday"]:
            rows[c] = rows[c].map({True: 1.0, False: 0.0}).astype("float32")
        else:
            rows[c] = pd.to_numeric(rows[c], errors="coerce").astype("float32")

    # 3d. Ask the model. Several flights can match (same carrier, route and hour): we answer for each one.
    probabilities = model.predict(rows)
    answers = []
    for i in range(len(match)):
        probability = float(probabilities[i])
        if probability >= THRESHOLD:
            prediction = "delayed"
        else:
            prediction = "on time"

        # what really happened (empty when the flight was cancelled or diverted)
        actual = match["is_arr_delayed_15"].iloc[i]
        if pd.isna(actual):
            actual_text = str(match["flight_status"].iloc[i])
        elif actual:
            actual_text = "delayed"
        else:
            actual_text = "on time"

        answers.append({"delay_probability": round(probability, 3), "prediction": prediction, "actual": actual_text})

    return {"carrier_code": carrier, "origin_code": origin, "dest_code": dest, "date": request.date,
            "dep_hour": request.dep_hour, "threshold": THRESHOLD, "flights_found": len(answers), "flights": answers}


# ---------------------------------------------------------------
# 4. POST /ask  (text-to-SQL, read-only)
# ---------------------------------------------------------------
class QuestionRequest(BaseModel):
    question: str

    model_config = {"json_schema_extra": {"examples": [
        {"question": "Which carrier had the highest delay percentage in December 2025?"}]}}


# Only one SELECT is allowed. These words are refused anywhere in the query.
BLOCKED_WORDS = ["insert", "update", "delete", "drop", "alter", "create", "grant", "revoke", "truncate",
                 "copy", "call", "do", "execute", "vacuum", "comment", "set", "reset", "lock"]
MAX_ROWS = 200


@app.post("/ask")
def ask(request: QuestionRequest):
    if not settings.get("LLM_API_KEY"):
        raise HTTPException(status_code=503, detail="LLM_API_KEY is not set in .env")

    # psycopg2 is imported here so that /predict works even on a computer without it
    import psycopg2

    # 4a. Connect with the read-only login: it can read the gold views and nothing else
    try:
        connection = psycopg2.connect(host=settings.get("POSTGRES_HOST", "localhost"),
                                      port=settings.get("POSTGRES_PORT", "5432"),
                                      dbname=settings.get("POSTGRES_DB", "flightlens"),
                                      user="powerbi_reader",
                                      password=settings.get("READER_PASSWORD", ""),
                                      connect_timeout=5)
    except psycopg2.OperationalError:
        raise HTTPException(status_code=503, detail="PostgreSQL is not reachable: start Docker Desktop (container flightlens-pg)")
    connection.set_session(readonly=True, autocommit=True)
    cursor = connection.cursor()
    cursor.execute("SET statement_timeout = 15000")

    # 4b. The views and their columns, read from the database so they are always up to date
    cursor.execute("""
        SELECT table_name, string_agg(column_name || ' ' || data_type, ', ' ORDER BY ordinal_position)
        FROM information_schema.columns
        WHERE table_schema = 'gold' AND table_name LIKE 'vw_%'
        GROUP BY table_name ORDER BY table_name""")
    schema_text = ""
    for table_name, column_list in cursor.fetchall():
        schema_text = schema_text + f"gold.{table_name}({column_list})\n"

    # 4c. Ask the language model for one PostgreSQL SELECT query
    prompt = ("You write PostgreSQL queries for a database of US domestic flights from July to December 2025.\n"
              "Use only these views (schema gold):\n" + schema_text +
              "Percentages in the views are already 0-100; use a percentage column when the view has one.\n"
              "Use the same definitions as the dashboard: delay % = flights that arrived 15 or more minutes late "
              "/ completed flights (not cancelled and not diverted) * 100; cancellation % = cancelled flights "
              "/ all scheduled flights * 100. Round percentages to 1 decimal.\n"
              f"Return only one SELECT query, no explanation, no markdown, at most {MAX_ROWS} rows.\n"
              "Question: " + request.question)
    llm_model = settings.get("LLM_MODEL") or "gemini-flash-lite-latest"
    try:
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{llm_model}:generateContent",
            headers={"x-goog-api-key": settings["LLM_API_KEY"], "Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0}},
            timeout=60)
    except requests.RequestException:
        connection.close()
        raise HTTPException(status_code=504, detail="the language model did not answer in time, try again")
    if response.status_code != 200:
        connection.close()
        raise HTTPException(status_code=502, detail=f"language model error {response.status_code}")
    # the answer can be empty, for example when the language model refuses the question
    try:
        sql = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (ValueError, KeyError, IndexError):
        connection.close()
        raise HTTPException(status_code=502, detail="the language model gave no SQL for this question, try asking it in another way")

    # 4d. Clean the answer and check it is a single read-only SELECT
    sql = sql.replace("```sql", "").replace("```", "").strip().rstrip(";").strip()
    # one line, easier to read in the answer
    sql = " ".join(sql.split())
    words = re.findall(r"[a-z_]+", sql.lower())
    if not (sql.lower().startswith("select") or sql.lower().startswith("with")):
        connection.close()
        raise HTTPException(status_code=400, detail={"error": "only SELECT queries are allowed", "sql": sql})
    if ";" in sql or any(word in BLOCKED_WORDS for word in words):
        connection.close()
        raise HTTPException(status_code=400, detail={"error": "the query was refused (not a single SELECT)", "sql": sql})

    # 4e. Run it and return the rows
    try:
        cursor.execute(sql)
        column_names = [d[0] for d in cursor.description]
        result_rows = cursor.fetchmany(MAX_ROWS)
    except psycopg2.Error as error:
        connection.close()
        raise HTTPException(status_code=400, detail={"error": str(error).strip(), "sql": sql})
    connection.close()

    # numbers from PostgreSQL NUMERIC columns come back as Decimal: send them as plain numbers
    rows_out = []
    for row in result_rows:
        row_out = {}
        for i, value in enumerate(row):
            if isinstance(value, decimal.Decimal):
                if value == value.to_integral_value():
                    value = int(value)
                else:
                    value = float(value)
            elif not isinstance(value, (int, float, str, type(None))):
                value = str(value)
            row_out[column_names[i]] = value
        rows_out.append(row_out)
    return {"question": request.question, "sql": sql, "columns": column_names, "rows": rows_out}
