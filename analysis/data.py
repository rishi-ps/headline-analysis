"""Download the Upworthy Research Archive and build clean tables with DuckDB."""

from __future__ import annotations

import urllib.request
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"

# Exploratory sample of the Upworthy Research Archive (Matias, Munger, Le Quere & Ebersole, 2021).
# Project page: https://osf.io/jd64p/
RAW_URL = "https://osf.io/download/3vqmp/"
RAW_CSV = RAW_DIR / "upworthy-archive-exploratory-packages-03.12.2020.csv"


def download(force: bool = False) -> Path:
    if RAW_CSV.exists() and not force:
        return RAW_CSV
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {RAW_URL} ...")
    urllib.request.urlretrieve(RAW_URL, RAW_CSV)
    return RAW_CSV


def build_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run sql/01_clean.sql and return (arms, tests) as DataFrames. Also saves parquet copies."""
    csv = download()
    con = duckdb.connect()
    sql = (SQL_DIR / "01_clean.sql").read_text().replace("{raw_csv}", str(csv).replace("'", "''"))
    con.execute(sql)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    for table in ("arms", "tests"):
        con.execute(f"COPY {table} TO '{PROCESSED_DIR / (table + '.parquet')}' (FORMAT parquet)")
    arms = con.sql("SELECT * FROM arms ORDER BY test_id, ctr_rank").df()
    tests = con.sql("SELECT * FROM tests ORDER BY started_at").df()
    con.close()
    return arms, tests
