# ml/ - FlightLens delay model

Owner: Omar Emad Hamdy.

## What the model does

It predicts whether a flight will arrive **15 minutes or more late** (`is_arr_delayed_15`), **2 hours before the scheduled departure**. Every feature is known at that time, or is a result from the days before.

## Data

`flights_v1.parquet` (3,554,937 rows, 49 columns), written by `warehouse/notebooks/04_export_ml.ipynb`. The file is never committed; its folder is `EXPORTS_DIR` in `.env`.

- 61,276 rows have no target (cancelled or diverted) and are dropped: 3,493,661 flights remain, 22.7% delayed.
- 40 columns are features, in 6 groups: schedule (10), congestion (2), delay rates of the days before (3), aircraft (6), today before the cutoff (9), weather (10). The other 9 columns are never used (see below).
- The delay rate changes a lot between months, so PR-AUC must not be compared across months.

| Month | Flights with a target | Delayed |
|---|---|---|
| 2025-07 | 612,811 | 28.9% |
| 2025-08 | 593,733 | 22.6% |
| 2025-09 | 558,328 | 16.6% |
| 2025-10 | 601,570 | 20.3% |
| 2025-11 | 555,295 | 20.6% |
| 2025-12 | 571,924 | 26.8% |

## Split (by date, never random)

Train July to October (2,366,442 flights), validation November (555,295), test December (571,924). `year_month` is not a feature: the test months never appear in training. November is used for early stopping and for choosing a threshold; December is only used for the final numbers.

## How to run

1. `pip install pandas scikit-learn lightgbm mlflow pyarrow`
2. Run the two notebooks in order, each from top to bottom (the first cell reads `EXPORTS_DIR` and `ML_OUTPUT_DIR` from `.env`; set `PARQUET_PATH` if the file is somewhere else):

| Notebook | What it does |
|---|---|
| `notebooks/01_data_check.ipynb` | Columns, missing values, the target by month, leakage guard (about 2 minutes, no training) |
| `notebooks/02_model.ipynb` | Baselines, LightGBM by feature group, final model, recall and precision, saving the model |

3. The model notebook writes its outputs to `ML_OUTPUT_DIR` from `.env`, **outside the repo**: `delay_model.txt`, `model_meta.json` (features, allowed codes and the threshold for the API), `results.csv`, and the MLflow database (`mlflow.db` and `mlartifacts/`). Nothing in it is committed.

## Results

Project target (Proposal p. 9, Design p. 38): ROC-AUC 0.70 or higher on the December test month and above the baseline. **Met**, even by the logistic regression.

| Model | Nov ROC-AUC | Dec ROC-AUC | Dec PR-AUC |
|---|---|---|---|
| Baseline: delay rate of the carrier | 0.531 | 0.506 | 0.270 |
| Logistic regression (all 40 features) | 0.776 | 0.755 | 0.590 |
| LightGBM, trained on July-October | 0.820 | 0.801 | 0.681 |
| LightGBM, refit on July-November (the saved model) | - | 0.817 | 0.701 |

A random model has a December PR-AUC of about 0.268 (the delay rate). The logistic regression was trained on a random sample of 600,000 July-October flights; missing values are filled with the median and flagged.

### What each group of features adds

LightGBM, groups added one after the other (learning rate 0.1):

| Group added | Features | Nov ROC-AUC | Dec ROC-AUC | Dec PR-AUC |
|---|---|---|---|---|
| Schedule (carrier, airports, hours, distance, calendar) | 10 | 0.664 | 0.634 | 0.373 |
| + Congestion (flights per airport-hour) | 12 | 0.666 | 0.636 | 0.376 |
| + Delay rates of the days before | 15 | 0.671 | 0.635 | 0.371 |
| + **Aircraft** (previous flight of the same plane) | 21 | 0.783 | 0.769 | 0.651 |
| + Today before the 2-hour cutoff (airport, destination, airline) | 30 | 0.809 | 0.784 | 0.667 |
| + Weather | 40 | 0.820 | 0.800 | 0.679 |

The biggest signal is the previous flight of the plane: it lifts December ROC-AUC by 0.134. Without weather the model reaches 0.784.

### Most used features (share of the gain, final model)

| Feature | Share |
|---|---|
| `prev_leg_delay_minus_turn` | 30.4% |
| `dest_code` | 8.4% |
| `origin_code` | 7.5% |
| `origin_hour_delay_rate_before` | 7.2% |
| `origin_today_avg_dep_delay` | 4.7% |
| `prev_leg_cancelled` | 4.2% |
| `prev_leg_dep_delay_min` | 4.0% |
| `tail_leg_of_day` | 3.7% |
| `tail_prev_turn_min` | 3.6% |
| `origin_today_late_share` | 2.9% |

### Recall and precision (December, model trained on July-October)

| Threshold | Recall | Precision | Flights flagged |
|---|---|---|---|
| 0.15 | 83.3% | 40.0% | 55.8% |
| 0.20 | 75.3% | 45.8% | 44.1% |
| 0.25 | 68.7% | 51.0% | 36.1% |
| 0.30 | 63.2% | 55.8% | 30.3% |
| 0.40 | 54.6% | 64.6% | 22.6% |
| 0.50 | 47.5% | 72.3% | 17.6% |

The threshold sets the recall. A threshold chosen on November for 70% recall (0.192) gives December recall 76.5% and precision 44.9%, flagging 45.6% of flights, because December has more delays (26.8% against 20.6%).

This threshold (0.192) is saved in `model_meta.json` as `threshold`, so the API flags a flight as delayed when the probability is 0.192 or more. With it the saved model (refit on July-November) gives December recall 78.5% and precision 46.0%, flagging 45.7% of flights.

## Columns the model must not use

`flight_status`, `is_dep_delayed_15`, `is_cancelled`, `is_diverted` (they reveal the answer), `year_month`, `full_date`, `day_name` and `distance_group` (they repeat other columns), and the target itself. The notebooks stop if one of them is in the features.

## Limits

- **Weather is observed, not forecast.** The file holds the weather that happened (ERA5). Two hours before departure only a forecast exists, so real performance can be lower. The model without weather reaches ROC-AUC 0.784, with weather 0.800.
- **Same-day features need live data.** Features such as the previous flight's delay and the airport's delays today mean the API cannot work from carrier, airports, date and hour alone. The assistant API (`assistant/`) takes those 5 inputs and finds the scheduled flight in `flights_v1.parquet` to get the other columns, so it replays July to December 2025; a live version would need today's data.
- **Empty previous-flight delay (checked with the Gold owner, not a leak):** December ROC-AUC is higher when the previous flight is unknown (0.822, 217,577 flights) than when it is known (0.783, 354,347 flights). Section 5 of `01_data_check.ipynb` shows why: the empty cases are very different from each other (all months, flights with a target).

| Case | Flights | Delay rate |
|---|---|---|
| A: previous flight known | 2,227,855 | 20.7% |
| B: previous flight cancelled | 4,316 | 47.6% |
| C: no previous leg known (first flight, no tail) | 933,609 | 17.7% |
| D: previous leg exists, its delay is empty, not cancelled | 327,881 | 50.1% |

  Case D has more than twice the average delay rate, so an empty value is itself a strong signal and the "unknown" group is easy to separate (17.7% against 50.1%). This is legitimate: `prev_leg_dep_delay_min` is only filled when the previous flight had left before the cutoff (2 hours before the scheduled departure). In case D the previous flight was either due to leave before the cutoff and had not left yet (known at the cutoff, and these flights are late much more often), or is due after the cutoff.
- **Leakage guard:** no single feature has a ROC-AUC above 0.65 on its own (best: `origin_hour_delay_rate_before`, 0.651). This catches an obvious leak, not a leak that needs several features.
- The final numbers come from one split (train July-October, test December). December is the hardest month for a reason that is not about the model: more delays and winter weather.
