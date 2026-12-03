from pathlib import Path

import pandas as pd

from vietsky.load import get_conn

DEMO_DIR = Path(__file__).resolve().parents[1] / "dashboard" / "demo"

TABLES = {
    "fact_air_quality_hourly": "SELECT location_key, date_key, hour_vn, ts_utc, pm2_5 FROM mart.fact_air_quality_hourly",
    "fact_weather_hourly": "SELECT location_key, ts_utc, precipitation, wind_speed FROM mart.fact_weather_hourly",
    "dim_location": "SELECT location_key, name, region, lat, lon FROM mart.dim_location",
    "dim_date": "SELECT date_key, full_date, month FROM mart.dim_date",
    "pipeline_runs": "SELECT * FROM ops.pipeline_runs",
    "dq_results": "SELECT * FROM ops.dq_results",
    "stg_weather_hourly": "SELECT MAX(loaded_at) AS loaded_at FROM stg_weather_hourly",
    "stg_air_quality_hourly": "SELECT MAX(loaded_at) AS loaded_at FROM stg_air_quality_hourly",
}


def read_table(conn, sql: str) -> pd.DataFrame:
    cur = conn.execute(sql)
    df = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
    if "run_id" in df:
        df["run_id"] = df["run_id"].astype(str)
    return df


def main():
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        for name, sql in TABLES.items():
            df = read_table(conn, sql)
            path = DEMO_DIR / f"{name}.parquet"
            df.to_parquet(path, index=False, compression="zstd")
            print(f"{name}: {len(df)} rows, {path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
