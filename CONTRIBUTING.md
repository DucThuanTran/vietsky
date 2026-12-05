# Contributing to VietSky

Bug reports, questions, documentation fixes and code are all welcome.

## Report a bug or suggest an idea

Open an [issue](https://github.com/DucThuanTran/vietsky/issues). For a bug, include the command you ran, what you expected, and the error. For a pipeline failure, add the failed row from `ops.pipeline_runs` (`stage`, `source`, `error_message`). Never paste your `.env` file or passwords.

## Set up

Follow the [Quick start](README.md#quick-start) in the README. It is enough for dashboard and documentation changes, and for the tests, which need neither a database nor network access:

```bash
.venv/bin/python -m pytest
```

Changes to the pipeline or SQL also need the [full pipeline](README.md#run-the-full-pipeline) running locally.

## Submit a change

1. Fork the repository and create a branch: `git checkout -b fix-short-description`.
2. Make one focused change, and add or update a test when behavior changes.
3. Run the tests. For pipeline changes, also run `pipelines/run_pipeline.py` and check that every stage is `SUCCESS`.
4. Open a pull request that says what changed, why, and how you tested it.

For a large change, open an issue first so we can agree on the approach.

## Project rules

- **Stages stay idempotent.** Running the same date twice must give the same result.
- **Raw data is never modified.** Fix problems in transform or load, then reload from raw.
- **Timestamps are stored in UTC** and converted to Vietnam time only for day and hour logic.
- **Dashboard SQL must run on both PostgreSQL and DuckDB**, because demo mode uses the same queries. Check it with and without `VIETSKY_DEMO=1`.
- **Code, comments and docs are in English.** Keep functions small and prefer early returns.

## Where to start

- **Add a data quality rule:** append an entry to `RULES` in `src/vietsky/quality.py`. The SQL returns the number of bad rows.
- **Detect timezone shifts:** no check catches [incident 05](docs/incidents/05-tz-shift.md) yet. An hour-of-day anomaly check would.
- **Log the setup step:** `sync_locations` failures are not written to `ops.pipeline_runs` ([incident 04](docs/incidents/04-swap-latlon.md)).

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
