# Data

The data is never committed. Each team member keeps it in a folder outside the repo, set by `DATA_DIR` and the other folder settings in `.env` (see [.env.example](../.env.example)).

```text
<DATA_DIR>/
├── raw/                monthly BTS files (flights_2025_07.csv ... flights_2025_12.csv) and hourly weather files
├── bronze/             Bronze Delta table
├── weather/            hourly weather Delta table
├── silver/             Silver Delta table
├── silver_quarantine/  rows that broke a data-quality rule
├── gold/               Gold Delta tables
└── exports/            flights_v1.parquet for the delay model
```

Everything is rebuilt from the public download by following the run order in [LOCAL_SETUP.md](../LOCAL_SETUP.md).

Source: [BTS Airline On-Time Performance](https://www.transtats.bts.gov/DL_SelectFields.aspx?gnoyr_VQ=FGJ), US government public data, and [Open-Meteo](https://open-meteo.com/) for the weather.
