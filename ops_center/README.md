# FlightLens Ops Center

The live demo page of the project. It is one HTML page that runs in the browser, with no server of its own.

| Part | What it shows |
|---|---|
| Start (map replay) | A December 2025 day on the US map, hour by hour: flights, delays and weather per airport |
| Network dashboard | Six months at a glance: KPIs, airports, carriers, delay causes, routes, time, weather and data health, from the Gold views |
| Delay predictions | The model's delay risk for December flights, 2 hours before departure, next to what really happened |
| Model insights | How good the model is (ROC-AUC 0.817 on December) and which features matter most |
| Ask FlightLens | A chat button: a flight prediction or a question in plain English, answered by the assistant API |

## Files

| File | Purpose |
|---|---|
| `FlightLens_Ops_Center.html` | The page |
| `data.js` | Numbers for the page, read from the Gold views in PostgreSQL on 5 Dec 2026 (totals, months, hours, carriers, causes, weather, 351 airports, December days and the model results), plus 775 December flights with the model's risk for the predictions page |
| `plane_united_cut.webp`, `sky_calm.jpg` | Images for the page |
| `Open FlightLens.cmd` | Opens the page in Microsoft Edge as an app window (Windows) |

## Running it

1. Open `FlightLens_Ops_Center.html` in a browser, or double-click `Open FlightLens.cmd` on Windows. Every page works from `data.js` alone.
2. For Ask FlightLens, start the assistant API first (see [`assistant/README.md`](../assistant/README.md)). The page calls it at `http://127.0.0.1:8000` (`/predict` and `/ask`).

The page loads Chart.js, the US map shapes and its fonts from public CDNs, so it needs an internet connection.
