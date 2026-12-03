# Tests

Each part keeps its tests next to its code, and GitHub Actions runs them on every pull request. 129 tests in total.

| Folder | Tests | What they check |
|---|---|---|
| [`ingestion/tests`](../ingestion/tests) | 32 | BTS and weather downloads (no network), Bronze and weather notebooks |
| [`spark/tests`](../spark/tests) | 12 | Silver notebooks: settings, no fixed folders or passwords, outputs cleared |
| [`warehouse/tests`](../warehouse/tests) | 52 | Repo rules, and Gold in PostgreSQL: counts, keys, duplicates, quality rules, read-only access |
| [`ml/tests`](../ml/tests) | 11 | Leakage guard, split by month, model file fields the API needs |
| [`assistant/tests`](../assistant/tests) | 11 | `/health`, `/predict` and `/ask` |
| [`orchestration/tests`](../orchestration/tests) | 11 | Airflow DAGs load, Docker settings |

Run one part from the top of the repo, for example `pytest warehouse/tests -v`. Tests that need data or PostgreSQL skip themselves when they are not available.
