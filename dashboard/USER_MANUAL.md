# FlightLens Dashboard: User Manual

This guide is for anyone who opens the FlightLens report to look at US flight delays from July to December 2025. It explains how to open the report, how to use the filters, and what each of the eight pages shows.

## 1. Before you start

You need:

- Power BI Desktop (free, Windows).
- The FlightLens database running on your PC: Docker Desktop open, and the container `flightlens-pg` started (`docker start flightlens-pg`).
- The read-only login `powerbi_reader` and its password (ask the Analytics Engineer).

## 2. Open the report

1. Open `FlightLens_Dashboard.pbip` from the `dashboard` folder.
2. Click **Refresh** on the Home ribbon (or **Refresh now** in the yellow bar if it appears).
3. The first time only, Power BI asks how to sign in to the database: choose **Database**, enter the user `powerbi_reader` and its password, and click **Connect**. If it asks about encryption, click **OK** (the database is on your own PC).
4. Wait until the cards show numbers. With no filters, the Overview page shows 3,554,937 flights and 77.3% on time.

If the cards show "No flights" or "(Blank)", the report has no data yet: check that Docker and `flightlens-pg` are running, then click Refresh again.

## 3. The screen

Every page has the same layout:

| Area | Where | What it does |
|---|---|---|
| Page menu | Left side | Click a name to open that page. The tabs at the bottom do the same. |
| Filters | Top row | Date range, Carrier, Airport, State. |
| Cards | Under the filters | Four headline numbers for the current filters. |
| Charts | Main area | Four charts that answer the page's questions. |

Each chart title ends with the business question it answers, for example (Q1).

| Question | Topic | Page |
|---|---|---|
| Q1 | Which airports have the most delays and cancellations? | Airports |
| Q2 | What causes the delays? | Delay causes |
| Q3 | When do delays happen (month, weekday, hour)? | Time patterns |
| Q4 | Which airlines are most and least on time? | Carriers |
| Q5 | Which routes are the most delayed? | Routes and distance |
| Q6 | Does the flight distance change the delay? | Routes and distance |

## 4. Using the filters

- **Date range:** drag the two ends of the slider, or type the dates in the boxes.
- **Carrier, Airport, State:** open the list and tick one or more values. Hold Ctrl to pick several.
- **Airport and State filter departures.** Choosing JFK shows flights that left from JFK.
- **The filters are shared across pages.** A carrier you pick on Overview stays picked on every page, except Data health.
- **To clear a filter:** hover over it and click the eraser icon at its top right.
- **Click inside a chart** (a bar, a slice) to filter the other charts on the page by it. Click the same item again to undo.
- **Hover** over any bar, point or cell to see its exact numbers.
- **Focus mode:** hover over a chart and click the expand icon to see it full screen. Click "Back to report" to return.
- **Export:** hover over a chart, click "...", then **Export data** to save its numbers as a file.

## 5. Words used in the report

| Word | Meaning |
|---|---|
| Completed flight | A flight that was not cancelled and not diverted. |
| Delayed | Arrived 15 or more minutes after the scheduled time. |
| On time % | On-time flights / completed flights. |
| Delay % | Delayed flights / completed flights. On time % + Delay % = 100%. |
| Cancellation % | Cancelled flights / all scheduled flights. |
| Avg arrival delay | Average minutes late at arrival for completed flights. Early arrivals count as negative minutes, so the average can be small. |
| Delayed departures % | Flights that left 15 or more minutes late / flights that were not cancelled. |
| Delay causes | Carrier (the airline), Weather, NAS (air traffic control and airport operations), Security, Late aircraft (the plane arrived late from its previous flight). Only reported for flights that arrived 15 or more minutes late. |

## 6. The pages

### Overview

The whole picture in one page.

- **Cards:** Flights, On time %, Cancellation %, Avg arrival delay (min).
- **Monthly flights and delay % (Q3):** bars are flights per month, the line is the delay %. July had the highest delay %.
- **10 worst airports by on-time % (Q1):** only airports with at least 1,000 completed flights, so very small airports do not fill the list.
- **Share of delay minutes by cause (Q2):** how the delay minutes split across the five causes.
- **On-time % by carrier (Q4):** every airline, best at the bottom of the list.

With no filters: 3,554,937 flights, 77.3% on time, 1.4% cancelled, 9.1 minutes average arrival delay.

### Airports (Q1)

Where delays and cancellations happen.

- **Cards:** Flights, Delayed departures %, Cancelled flights, Avg departure delay (min).
- **US airports by location:** each dot is an airport placed by its longitude and latitude. A bigger dot means more departures; green means more on time, amber means less.
- **10 worst airports by on-time %:** table with city, flights, on-time % and cancellations.
- **Daily delay % for the selected airport:** pick an airport in the Airport filter to see its delay % day by day.
- **Cancellations by reason, top 10 airports:** the airports with the most cancellations, split by reason.

### Carriers (Q4)

How each airline performs.

- **Cards:** Completed flights, On time %, Cancellation %, Avg arrival delay (min).
- **On-time % by carrier** and **Cancellation % by carrier:** compare the airlines side by side.
- **Monthly on-time % per carrier:** one line per airline. Pick airlines in the Carrier filter to compare only those.
- **Carrier scorecard:** one row per airline with flights, on-time %, delay %, cancellation % and average arrival delay. Click a column header to sort.

### Delay causes (Q2)

Why flights are late.

- **Cards:** Delayed flights, Total cause delay (min), Late aircraft delay (min), Carrier delay (min).
- **Share of delay minutes by cause:** the split of all delay minutes.
- **Delay minutes by cause and month:** how each cause changes over the months.
- **Delay minutes by cause and carrier:** which causes hit which airline.
- **Delay minutes by cause, top 10 airports:** the airports with the most delay minutes, split by cause.

### Routes and distance (Q5, Q6)

Which routes are worst, and whether distance matters.

- **Cards:** Completed flights, Delay %, Avg arrival delay (min), Routes (number of routes in the current filters).
- **20 worst routes:** routes with the highest delay %, only routes with at least 100 completed flights.
- **Delay % by distance group:** delay % for each distance band, from under 500 miles to 2,000 miles and over.
- **Distance vs delay % per route:** each dot is a route; left to right is distance, bottom to top is delay %.
- **Delay % to the 15 busiest destinations from the selected origin:** pick one airport in the Airport filter to see where its flights go and how late they are.

### Time patterns (Q3)

When delays happen.

- **Cards:** Delay %, Worst hour (the departure hour with the highest delay %), On time %, Avg departure delay (min).
- **Delay % by month** and **Delay % by weekday.**
- **Delay % by departure hour:** delays build up during the day.
- **Delay % by departure hour and weekday:** a grid; darker cells have a higher delay %.

### Weather (Q2)

How the weather at the departure airport, in the hour of the scheduled departure, changes delays and cancellations. The weather comes from Open-Meteo, hour by hour, in the airport's local time. Bad weather means snow, heavy rain, rain, or wind gusts of 50 km/h or more; everything else is Dry.

- **Cards:** Flights in bad weather, Delay % in dry weather, Delay % in bad weather, Cancellation % in snow.
- **Delay % by weather at the departure airport:** from Snow (the worst) to Dry.
- **Cancellation % by weather at the departure airport:** snow cancels far more flights than rain or wind.
- **10 airports with the most departures in bad weather:** where the weather hits the most flights.
- **Delay % by month, dry vs bad weather:** the gap between the two bars is the extra delay that bad weather brings each month.

### Data health

Whether the data can be trusted. This page has its own filter, **Load month**; the date, carrier, airport and state filters do not apply here.

- **Cards:** Last load (date and time of the last check), Rows loaded, Checks failed, Rows quarantined.
- **Rows in files vs rows loaded per month:** the two bars should be almost equal; the small gap is the quarantined rows.
- **Quality-check results:** the five checks of each month with the value found, the value expected and the result.
- **Quarantined rows per month:** rows held back because they broke a data-quality rule (6 in total: 1 in September, 4 in November, 1 in December).
- **Checks passed vs failed:** all checks should be passed. If any check failed, do not use the numbers until the data team has fixed the load.

## 7. Common problems

| Problem | What to do |
|---|---|
| Cards show "No flights" or "(Blank)" | Start Docker Desktop and `flightlens-pg`, then click Refresh. |
| Power BI asks for a user and password | Choose Database, enter `powerbi_reader` and its password. |
| "Encryption support" message | Click OK. The database runs on your own PC. |
| Numbers differ from someone else's | Check the filters on the top row; a filter may still be set. Clear them and compare again. |
| A chart says "No flights" | The filters leave no flights, for example an airport that the chosen airline does not fly from. Clear one filter. |
| Data health shows a failed check | Tell the data team before using the numbers. |
