# VietSky

An hourly weather and air-quality data pipeline for Vietnam's 34 provinces (post-merger boundaries, effective 2025-07-01), covering August 2022 to November 2026: **~2.58 million records**.
Data flows raw → staging → quality gate → star schema. Airflow orchestrates the pipeline, 9 automated data quality checks guard it (including a daily raw = staging = mart reconciliation), and a two-page dashboard serves analytics and operations. Six incident scenarios were drilled, with postmortems and a runbook.

**Stack:** Python 3.13 · PostgreSQL 16 · Apache Airflow 3 · Docker Compose · pandas · DuckDB · Parquet · Streamlit · Plotly · pytest

**Live demo:** [vietsky.streamlit.app](https://vietsky.streamlit.app). The hosted dashboard reads a Parquet snapshot of the mart with DuckDB, so it needs no database. If the app has been idle, click "Yes, get this app back up!" and wait about 30 seconds.

## Who is it for

- **Learners and data engineers** who want a small but complete pipeline to run, read and break: ingestion, quality gate, star schema, orchestration, monitoring and incident drills.
- **Analysts and researchers** who need hourly weather and PM2.5 history for Vietnam's 34 new provinces in a ready-to-query star schema.
- **Developers** who want a starting point for another Open-Meteo pipeline: swap the locations in `config/provinces.csv` and the variables in `src/vietsky/config.py`, then adjust the Vietnam-specific checks (34 provinces, coordinate bounds, timezone).

## Quick start

Run the dashboard on the bundled data snapshot. You only need Git and Python 3.12+ (no Docker, database or API key). Commands are for macOS and Linux.

1. Get the code:
   ```bash
   git clone https://github.com/DucThuanTran/vietsky.git && cd vietsky
   ```
2. Install the dependencies (use any Python 3.12+ in place of `python3.13`):
   ```bash
   python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
   ```
3. Start the dashboard, then open `http://localhost:8501`:
   ```bash
   VIETSKY_DEMO=1 .venv/bin/streamlit run dashboard/app.py
   ```

To fetch fresh data and build the warehouse yourself, continue with [Run the full pipeline](#run-the-full-pipeline).

## Architecture

```mermaid
flowchart LR
    A[Open-Meteo API<br/>forecast · archive · air quality] -->|extract| B[data/raw/ JSON<br/>kept forever]
    B -->|transform + load| C[(Postgres staging<br/>stg_weather_hourly<br/>stg_air_quality_hourly)]
    D[config/provinces.csv] -->|validate + sync| E[(dim_location)]
    C -->|quality_check<br/>quality gate| G{pass?}
    G -->|yes| M[(mart: star schema<br/>dim_location · dim_date<br/>fact_weather_hourly<br/>fact_air_quality_hourly)]
    G -->|no: stop, mart keeps last good version| X[ops.dq_results]
    E --> M
    B & C & M -->|reconcile| X
    M --> S[Streamlit dashboard<br/>Vietnam Sky · Operations]
    AF[Airflow DAG vietsky_daily<br/>schedule: daily 07:00, 2 retries] -.orchestrates.-> A
    AF -.per-stage log.-> H[(ops.pipeline_runs)]
```

**Data flow:**
1. **Source:** hourly data for 34 provinces from Open-Meteo, in two sources: weather and air quality. Every API call retries with exponential backoff on transient errors.
2. **Raw:** each response is stored as-is in `data/raw/` before any processing. Raw is the source of truth: if the database breaks, it can be rebuilt from raw without calling the API again.
3. **Transform + load:** one row per hour. Local times get their timezone attached and are stored in UTC, and API field names are mapped to database column names. Rows are upserted into staging on the natural key (province, hour), so re-runs never create duplicates and values the source revises get updated.
4. **Mart:** once the quality gate passes, the `build_mart` stage builds a star schema in the `mart` schema. Fact grain is 1 province × 1 hour. Hour, day, month and season are precomputed in Vietnam time. Dimensions are upserted to keep keys stable, facts are fully rebuilt. Staging and mart row counts must match, otherwise the transaction rolls back and the previous mart is kept.
5. **Quality:** the `quality_check` stage (`src/vietsky/quality.py`) runs **before** the mart as a gate (Write-Audit-Publish). It checks the freshly loaded window (8 days) and writes every result to `ops.dq_results`. A `CRITICAL` failure stops the mart build, while a `WARNING` is only recorded. The `reconcile` stage runs after the mart. Details are in [Data quality and incident drills](#data-quality-and-incident-drills).
6. **Orchestration:** the Airflow DAG `vietsky_daily` is configured with a daily schedule (07:00 Vietnam time). It runs when the local Airflow stack is started with Docker Compose; there is no always-on production deployment. Both sources run in parallel and every task retries twice, except the check stages. Retries are safe because every stage is idempotent: upserts, full mart refresh, and stage logs that overwrite by `run_id`.
7. **Serving:** a two-page Streamlit dashboard.
   - **Analytics:** PM2.5 map, trends, hour × month heatmap, rain and wind correlation.
   - **Operations:** freshness, recent runs, rows per stage, quality pass rate.
   - **Demo mode:** without database settings (or with `VIETSKY_DEMO=1`), the same SQL runs on DuckDB over a Parquet snapshot in `dashboard/demo/` (~8 MB), exported by `pipelines/export_demo.py`. This is what the live demo uses.
8. **Operations:** every run has a `run_id`. Each stage writes one row to `ops.pipeline_runs` with status, timing, `rows_in`/`rows_out` and the error, so you can tell whether the pipeline ran and which stage broke.

## Screenshots

**Airflow: DAG `vietsky_daily` succeeding**

![Airflow DAG vietsky_daily](docs/img/airflow-dag.png)

**Dashboard: Vietnam Sky (analytics)**

![Dashboard analytics page](docs/img/dashboard-sky.png)

**Dashboard: Operations**

![Dashboard operations page](docs/img/dashboard-ops.png)

## Project structure

```
config/provinces.csv     34 provinces with coordinates (built by src/vietsky/geocode.py, 6 fixed manually)
dags/vietsky_daily.py    Airflow DAG
dashboard/app.py         Streamlit dashboard (analytics + operations)
dashboard/demo/          Parquet snapshot of the mart for the live demo
pipelines/               run_pipeline.py (daily), backfill.py (history), export_lake.py + benchmark.py (Parquet), export_demo.py (demo snapshot)
sql/                     00_ops (logging tables), 01_staging, 02_mart, mart/ (build SQL), explore + dq_checks (ad-hoc)
src/vietsky/             config, extract, transform, load, stages, quality, mart, run_log, validate, chaos
tests/                   pytest unit tests
docs/                    runbook, incident postmortems, screenshots
```

## Run the full pipeline

Needs Docker, plus steps 1 and 2 of the [Quick start](#quick-start).

1. Create a `.env` file in the project root (never commit it), then start PostgreSQL on port 5433:
   ```
   POSTGRES_DB=vietsky
   POSTGRES_USER=vietsky
   POSTGRES_PASSWORD=choose-a-password
   ```
   ```bash
   docker compose up -d
   ```
2. Wait about 10 seconds for the first start, then create the tables. Do this **once only**: `01_staging.sql` drops and recreates the staging tables.
   ```bash
   cat sql/00_ops.sql sql/01_staging.sql sql/02_mart.sql | docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
   ```
3. Run the pipeline (about 2 minutes), then open the dashboard on your own data:
   ```bash
   PYTHONPATH=src .venv/bin/python pipelines/run_pipeline.py
   PYTHONPATH=src .venv/bin/streamlit run dashboard/app.py
   ```

The pipeline runs extract → load → quality_check → build_mart → reconcile over the 8 days up to today. Re-running is safe. Use `--date YYYY-MM-DD` for another day and `--source weather` or `--source air_quality` for one source.

### More commands

Backfill history (split into yearly chunks, safe to re-run):
```bash
PYTHONPATH=src .venv/bin/python pipelines/backfill.py --start 2022-08-04
```

Start the local Airflow stack (UI at `http://localhost:8080`). The DAG `vietsky_daily` then follows its daily schedule for as long as the stack is running. The first time, create an `airflow` database in Postgres (`CREATE DATABASE airflow;`):
```bash
docker compose --profile airflow up -d
```

Refresh the demo snapshot from your database:
```bash
PYTHONPATH=src .venv/bin/python pipelines/export_demo.py
```

Run the tests (no database needed):
```bash
.venv/bin/python -m pytest
```

Quality results of the latest run:
```sql
SELECT source, check_name, severity, status, failed_rows
FROM ops.dq_results
WHERE run_id = (SELECT run_id FROM ops.dq_results ORDER BY checked_at DESC LIMIT 1)
ORDER BY status, source, check_name;
```

## Data profiling

Checked on 2026-11-20 · Test coordinates: Ho Chi Minh City (10.82, 106.63)

### Air Quality API (`pm2_5`)

| Point in time | start_date = end_date | Status | Data (real values / all null) | Note (`reason` on error) |
|---|---|---|---|---|
| 1 month ago | 2026-10-20 | 200 | real values | |
| 6 months ago | 2026-05-20 | 200 | real values | |
| 1 year ago | 2025-11-20 | 200 | real values | |
| 3 years ago | 2023-11-20 | 200 | real values | |
| 5 years ago | 2021-11-20 | 200 | all null | ⚠️ 200 but no data (silent failure) |

### Weather API `/v1/forecast` (`temperature_2m`)

| Point in time | start_date = end_date | Status | Data (real values / all null) | Note (`reason` on error) |
|---|---|---|---|---|
| 1 month ago | 2026-10-20 | 200 | real values | |
| 6 months ago | 2026-05-20 | 400 | | Parameter 'start_date' is out of allowed range from 2026-08-19 to 2026-12-05 |
| 1 year ago | 2025-11-20 | 400 | | Parameter 'start_date' is out of allowed range from 2026-08-19 to 2026-12-05 |
| 3 years ago | 2023-11-20 | 400 | | Parameter 'start_date' is out of allowed range from 2026-08-19 to 2026-12-05 |
| 5 years ago | 2021-11-20 | 400 | | Parameter 'start_date' is out of allowed range from 2026-08-19 to 2026-12-05 |

### Findings

- **Air Quality:** the API accepts dates from 2013-01-01 and returns 200 for any well-formed request, but **real values only exist from 2022-08-04**. Before that, `pm2_5` is all `null`.
- **Weather `/v1/forecast`:** only accepts roughly **3 months back to 2 weeks ahead** (2026-08-19 → 2026-12-05 at check time). Anything outside returns 400 with a `reason`, and the window **slides daily**.
- **Impact on the pipeline:**
  - Weather older than ~3 months **cannot be re-fetched** from `/forecast`, so the pipeline must run daily and **keep raw forever**. Raw is the only historical record.
  - Row counts alone are not enough: a 200 with all 24 rows can still be entirely `null`, so `NULL` checks are needed too.
  - Longer weather history requires a different API (Historical Weather / archive), which is a new source and needs its own profiling.

## Historical backfill (2026-11-23)

Command: `PYTHONPATH=src .venv/bin/python pipelines/backfill.py --start 2022-08-04`. It splits the range into yearly chunks, upserts, and commits after each province-year.

| Source | Range | Rows | Runtime | Retries |
|---|---|---|---|---|
| weather (archive API) | 2022-08-04 → 2026-11-23 | 1,283,568 | 397s | 0 |
| air_quality | 2022-08-04 → 2026-11-23 | 1,283,568 | 475s | 0 |

- Every year has exactly 34 × 24 × number of days (2024 is a leap year: 298,656). There are no hourly gaps (DQ4 = 0).
- 238 NULL `pm2_5` rows = the first 7 hours of 2022-08-04 × 34 provinces. Real data starts at 07:00 Vietnam time.
- The archive API has no lag (data up to today). The most recent days may be revised by the source, and the upsert overwrites them.

## Benchmark: CSV vs Parquet (2026-11-25)

Dataset: `fact_air_quality_hourly` joined with its dimensions, 1,284,384 rows × 11 columns, exported to `data/lake/` by `pipelines/export_lake.py`. Measured with `pipelines/benchmark.py` (pandas 3.1, DuckDB 2.0, MacBook SSD). Sample query: Hanoi's average PM2.5 in January 2025. All three formats return **71.4**.

| Format | Size | Full read (pandas) | 1 province × 1 month query (DuckDB) |
|---|---|---|---|
| CSV | 91.6 MB | 0.07–0.09 s | 0.145 s |
| Parquet, single file | 10.2 MB | 0.09–0.13 s | 0.004 s |
| Parquet partitioned by `year=/month=` (52 files) | 18.8 MB | — | 0.013 s |

**Result:** Parquet is **9× smaller** than CSV, and analytical queries are **~35× faster** (single file) and **~11× faster** (partitioned).

- Reading all 11 columns, Parquet is not faster: columnar storage only pays off when a query selects few columns and filters.
- Partition pruning works (`Scanning Files: 1/52`), but at 92 MB listing 52 files costs more than skipping them saves. The min/max statistics in a single Parquet file's footer are enough to skip irrelevant data (predicate pushdown).
- The partitioned copy is almost twice as large because each small file carries its own footer and compression dictionary (the small files problem). Partitioning only pays off at hundreds of GB on object storage.
- CSV loses types: DuckDB reads `location_id` as an integer (`'01'` → `1`) and `us_aqi` as a float. Parquet stores the schema in the file and keeps types intact.

## Data quality and incident drills

Every run writes each check result to `ops.dq_results` (grain: 1 check × 1 source × 1 run).

| Check | Layer | Severity | Catches |
|---|---|---|---|
| `raw_schema` (also enforced at the start of load) | raw | CRITICAL | Source renamed or dropped a field (schema drift) |
| `not_null_key`, `unique_key` | staging | CRITICAL | Missing keys, duplicate rows |
| `all_provinces` | staging | CRITICAL | Missing provinces |
| `freshness_24h` | staging | CRITICAL | Nothing new loaded in 24h (based on `loaded_at`) |
| `pm25_not_null`, `temperature_not_null` | staging | CRITICAL | Source returned all-NULL values for a province |
| `pm25_range` | staging | WARNING | Impossible values (< 0 or > 1000 µg/m³) |
| `reconcile_daily` | raw = staging = mart | CRITICAL | Which layer and which day lost rows |

`src/vietsky/chaos.py` injects deliberate faults (enable with `VIETSKY_CHAOS=<fault>`). Full reports are in [`docs/incidents/`](docs/incidents/), and the troubleshooting procedure is in [`docs/runbook.md`](docs/runbook.md).

| # | Incident | Detected by | Time to detect | Finding / fix |
|---|---|---|---|---|
| 01 | API returns HTTP 500 | 4 retries → extract FAILED | 16 s | Two retry layers: in code (seconds) and in Airflow (minutes) |
| 02 | Field renamed `pm2_5` → `pm25` | load FAILED with `'pm2_5'` | ~75 s | `raw_schema` ran after load, too late → schema check moved to the start of load |
| 03 | One province returns all NULLs | first drill: **not detected**, 192 NULL hours reached the mart | ~1 s (after fix) | Added `*_not_null`; the quality gate now blocks `build_mart` |
| 04 | Lat/lon swapped for 3 provinces | coordinate validation at startup | < 1 s | The validator existed but the pipeline never called it → wired into `sync_locations` |
| 05 | Vietnam time labelled as UTC | no check catches it (tabletop) | — | Only visible in the heatmap; proposed an hour-of-day anomaly check |
| 06 | Double run with upsert disabled | staging PK → `unique_key` → reconcile | immediate | Defense in depth |

## Lessons learned
- **Raw is the source of truth.** Keeping the API's JSON untouched means every transform or load bug can be fixed by reloading, without calling the API again (`/forecast` only keeps ~3 months).
- **Idempotency is what makes retries and backfills safe:** upserts on natural keys, full refresh for facts, clearing the directory before writing partitioned Parquet, stage logs keyed by `run_id`.
- **"All rows present" does not mean "all data present".** Row-count reconciliation could not see 192 NULL hours. Checks are needed at the value level too.
- **Where a check runs matters as much as what it checks.** A check placed after the step it should protect is useless (incident 02). Audit before publishing (Write-Audit-Publish), not after.
- **Test the tests.** Comparing `'FAIL'` with `'fail'` once meant the pipeline could never stop. Injecting faults on purpose is the only way to know a check actually works.
- **Measure freshness with a timestamp you control** (`loaded_at`), not the data's `ts_utc`: forecast data contains future hours, so that check would always pass.
- **Optimizations have costs.** Partitioned Parquet was slower than a single file at 92 MB (small files problem). Measure before you trust.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, project rules and ideas for a first contribution.

## License

The code is released under the [MIT License](LICENSE). The data, including the snapshot in `dashboard/demo/`, comes from Open-Meteo and stays under CC BY 4.0: credit the source if you reuse it.

## Data sources
Weather and air-quality data from [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Air quality is based on the CAMS model (Copernicus). Coordinates for the 34 provinces: `config/provinces.csv`.
