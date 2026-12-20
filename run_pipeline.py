import os
import sqlite3
from pathlib import Path
import pandas as pd

RAW_FILE = "Coffee Shop Sales.xlsx"
SHEET_NAME = "Transactions"
DB_FILE = "maven_roasters_dw.db"
OUT_DIR = Path("output")


def extract_cup_size(detail: str) -> str:
    if detail.endswith(" Sm"):
        return "Small"
    if detail.endswith(" Rg"):
        return "Regular"
    if detail.endswith(" Lg"):
        return "Large"
    return "Not Applicable"


def map_shift(hour: int) -> str:
    if 6 <= hour <= 11:
        return "Morning"
    if 12 <= hour <= 16:
        return "Afternoon"
    return "Evening"


def run_pipeline() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    if os.path.exists(DB_FILE):
        os.remove(DB_FILE)

    # 1. EXTRACT & STAGING
    df_raw = pd.read_excel(RAW_FILE, sheet_name=SHEET_NAME)
    raw_rows = len(df_raw)

    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA foreign_keys = ON;")

    df_stage = df_raw.copy()
    df_stage["transaction_date"] = df_stage["transaction_date"].astype(str)
    df_stage["transaction_time"] = df_stage["transaction_time"].astype(str)
    df_stage.to_sql("staging_transactions", conn, if_exists="replace", index=False)
    staging_rows = conn.execute("SELECT COUNT(*) FROM staging_transactions").fetchone()[0]

    audit = [
        {"tahap": "raw_excel", "jumlah_baris": raw_rows, "keterangan": f"Sheet {SHEET_NAME}"},
        {"tahap": "staging_transactions", "jumlah_baris": staging_rows, "keterangan": "Data mentah dimuat"},
    ]

    # 2. TRANSFORM & CLEANING
    df = df_raw.copy()

    key_cols = ["transaction_id", "transaction_date", "transaction_time", "store_id", "product_id"]
    before = len(df)
    df = df.dropna(subset=key_cols)
    audit.append({"tahap": "drop_null_keys", "jumlah_baris": len(df), "keterangan": f"dibuang: {before - len(df)}"})

    before = len(df)
    df = df.drop_duplicates(subset=["transaction_id"])
    audit.append({"tahap": "drop_dup_id", "jumlah_baris": len(df), "keterangan": f"dibuang: {before - len(df)}"})

    before = len(df)
    df = df[(df["transaction_qty"] > 0) & (df["unit_price"] > 0)].copy()
    audit.append({"tahap": "validasi_qty_price", "jumlah_baris": len(df), "keterangan": f"dibuang: {before - len(df)}"})

    text_cols = ["store_location", "product_category", "product_type", "product_detail"]
    trimmed_total = 0
    for col in text_cols:
        original = df[col].astype(str)
        cleaned = original.str.strip()
        trimmed_total += int((original != cleaned).sum())
        df[col] = cleaned
    audit.append({"tahap": "trim_teks", "jumlah_baris": len(df), "keterangan": f"spasi dibersihkan: {trimmed_total} sel"})

    dt = pd.to_datetime(df["transaction_date"])
    df["date_key"] = dt.dt.strftime("%Y%m%d").astype(int)

    t_str = df["transaction_time"].astype(str)
    df["hour_of_day"] = t_str.str.slice(0, 2).astype(int)
    df["minute"] = t_str.str.slice(3, 5).astype(int)
    df["time_key"] = df["hour_of_day"] * 100 + df["minute"]

    df["cup_size"] = df["product_detail"].apply(extract_cup_size)
    df["operating_shift"] = df["hour_of_day"].apply(map_shift)
    df["total_revenue"] = (df["transaction_qty"] * df["unit_price"]).round(2)

    # 3. LOAD STAR SCHEMA
    dim_product = (
        df[["product_id", "product_category", "product_type", "product_detail", "cup_size"]]
        .drop_duplicates()
        .sort_values("product_id")
        .reset_index(drop=True)
    )

    dim_store = (
        df[["store_id", "store_location"]]
        .drop_duplicates()
        .sort_values("store_id")
        .reset_index(drop=True)
    )

    unique_dt = dt.drop_duplicates().sort_values().reset_index(drop=True)
    dim_date = pd.DataFrame({
        "date_key": unique_dt.dt.strftime("%Y%m%d").astype(int),
        "calendar_date": unique_dt.dt.strftime("%Y-%m-%d"),
        "day_name": unique_dt.dt.day_name(),
        "day_of_week": unique_dt.dt.dayofweek + 1,
        "month_num": unique_dt.dt.month,
        "month_name": unique_dt.dt.month_name(),
        "quarter": unique_dt.dt.quarter,
        "year": unique_dt.dt.year,
        "is_weekend": (unique_dt.dt.dayofweek >= 5).astype(int),
    })

    dim_time = (
        df[["time_key", "hour_of_day", "minute", "operating_shift"]]
        .drop_duplicates()
        .sort_values("time_key")
        .reset_index(drop=True)
    )

    fact_sales = df[[
        "transaction_id", "product_id", "store_id", "date_key", "time_key",
        "transaction_qty", "unit_price", "total_revenue"
    ]].copy()

    conn.executescript("""
        CREATE TABLE dim_product (
            product_id INTEGER PRIMARY KEY,
            product_category TEXT NOT NULL,
            product_type TEXT NOT NULL,
            product_detail TEXT NOT NULL,
            cup_size TEXT NOT NULL
        );
        CREATE TABLE dim_store (
            store_id INTEGER PRIMARY KEY,
            store_location TEXT NOT NULL
        );
        CREATE TABLE dim_date (
            date_key INTEGER PRIMARY KEY,
            calendar_date TEXT NOT NULL,
            day_name TEXT NOT NULL,
            day_of_week INTEGER NOT NULL,
            month_num INTEGER NOT NULL,
            month_name TEXT NOT NULL,
            quarter INTEGER NOT NULL,
            year INTEGER NOT NULL,
            is_weekend INTEGER NOT NULL
        );
        CREATE TABLE dim_time (
            time_key INTEGER PRIMARY KEY,
            hour_of_day INTEGER NOT NULL,
            minute INTEGER NOT NULL,
            operating_shift TEXT NOT NULL
        );
        CREATE TABLE fact_sales (
            transaction_id INTEGER PRIMARY KEY,
            product_id INTEGER NOT NULL,
            store_id INTEGER NOT NULL,
            date_key INTEGER NOT NULL,
            time_key INTEGER NOT NULL,
            transaction_qty INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            total_revenue REAL NOT NULL,
            FOREIGN KEY (product_id) REFERENCES dim_product(product_id),
            FOREIGN KEY (store_id) REFERENCES dim_store(store_id),
            FOREIGN KEY (date_key) REFERENCES dim_date(date_key),
            FOREIGN KEY (time_key) REFERENCES dim_time(time_key)
        );
    """)

    tables = {
        "dim_product": dim_product,
        "dim_store": dim_store,
        "dim_date": dim_date,
        "dim_time": dim_time,
        "fact_sales": fact_sales,
    }

    for name, table_df in tables.items():
        table_df.to_sql(name, conn, if_exists="append", index=False)
        table_df.to_csv(OUT_DIR / f"{name}.csv", index=False)
        cnt = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        audit.append({"tahap": name, "jumlah_baris": cnt, "keterangan": "loaded ke DW & export CSV"})

    fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_errors:
        raise ValueError(f"Ada pelanggaran foreign key: {fk_errors[:5]}")

    audit_df = pd.DataFrame(audit)
    audit_df.to_csv(OUT_DIR / "audit_log.csv", index=False)

    kpi = conn.execute("""
        SELECT
            ROUND(SUM(total_revenue), 2) AS total_revenue,
            SUM(transaction_qty) AS total_units,
            COUNT(DISTINCT transaction_id) AS total_transactions,
            ROUND(SUM(total_revenue) / COUNT(DISTINCT transaction_id), 2) AS atv,
            ROUND(CAST(SUM(transaction_qty) AS REAL) / COUNT(DISTINCT transaction_id), 2) AS abs
        FROM fact_sales
    """).fetchone()

    conn.close()

    print("=== AUDIT LOG ===")
    print(audit_df.to_string(index=False))
    print("\n=== RINGKASAN KPI DARI DW ===")
    print(f"Total Revenue      : ${kpi[0]:,.2f}")
    print(f"Total Units Sold   : {kpi[1]:,}")
    print(f"Total Transactions : {kpi[2]:,}")
    print(f"ATV                : ${kpi[3]:.2f}")
    print(f"ABS                : {kpi[4]:.2f}")
    print(f"\nSelesai! DB: {DB_FILE} | CSV siap pakai ada di folder: {OUT_DIR}/")


if __name__ == "__main__":
    run_pipeline()