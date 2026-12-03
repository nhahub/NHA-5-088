# Lookup files

Reference tables the Gold notebooks join to the flights. They are small and do not change, so they live in the repo. Set `LOOKUPS_DIR` in `.env` to this folder.

| File | Source | Used for |
|---|---|---|
| `L_UNIQUE_CARRIERS.csv` | BTS lookup table (airline codes) | Airline names in `dim_carrier` |
| `L_AIRPORT.csv` | BTS lookup table (airport codes) | Airport names and cities in `dim_airport` |
| `airports.csv` | OurAirports (public domain) | Airport latitude and longitude in `dim_airport` |
| `regions.csv` | OurAirports (public domain) | US state names in `dim_airport` |
| `airport_timezones.csv` | Open-Meteo time zone of each airport's coordinates (the `timezone` column of the weather download), one row per airport in the flights (351) | Turning local flight times into UTC in `04_export_ml`, so times at different airports can be compared |

`L_UNIQUE_CARRIERS.csv` and `L_AIRPORT.csv` are read as `iso-8859-1`, as BTS publishes them.
