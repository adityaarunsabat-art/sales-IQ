"""Validation and cleaning of uploaded sales CSVs."""
import pandas as pd
REQUIRED = ["Order Date", "Order ID", "Product", "Category", "Quantity", "Unit Price", "Revenue", "Region"]

class DataError(ValueError):
    pass

def clean(df):
    df = df.copy(); df.columns = [str(c).strip() for c in df.columns]
    lower = {c.lower(): c for c in df.columns}
    missing = [c for c in REQUIRED if c.lower() not in lower]
    if missing:
        raise DataError("Missing columns: " + ", ".join(missing))
    df = df.rename(columns={lower[c.lower()]: c for c in REQUIRED})[REQUIRED]
    n0 = len(df)
    df["Order Date"] = pd.to_datetime(df["Order Date"], errors="coerce")
    for c in ("Quantity", "Unit Price", "Revenue"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["Revenue"] = df["Revenue"].fillna(df["Quantity"] * df["Unit Price"])   # rebuild missing revenue
    df = df.dropna(subset=["Order Date", "Order ID", "Product", "Revenue"])    # unusable rows
    df = df[df["Revenue"] >= 0]
    df["Category"] = df["Category"].fillna("Unknown"); df["Region"] = df["Region"].fillna("Unknown")
    df["Quantity"] = df["Quantity"].fillna(1)
    df["Unit Price"] = df["Unit Price"].fillna(df["Revenue"] / df["Quantity"])
    df = df.drop_duplicates()
    if len(df) < 60:
        raise DataError("Need at least 60 valid rows after cleaning (found %d)." % len(df))
    return df.reset_index(drop=True), {"rows_in": n0, "rows_kept": len(df), "removed": n0 - len(df)}
