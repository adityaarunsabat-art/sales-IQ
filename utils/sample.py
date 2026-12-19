"""Generates the SYNTHETIC sample dataset (trend + yearly seasonality + weekend lift)."""
import numpy as np, pandas as pd
PRODUCTS = {"Laptop": ("Electronics", 750), "Smartphone": ("Electronics", 480), "Headphones": ("Electronics", 90),
            "Office Chair": ("Furniture", 160), "Desk": ("Furniture", 220), "Notebook Pack": ("Stationery", 12),
            "Pen Set": ("Stationery", 8), "Coffee Maker": ("Appliances", 75), "Blender": ("Appliances", 55),
            "Backpack": ("Accessories", 45)}
COLS = ["Order Date", "Order ID", "Product", "Category", "Quantity", "Unit Price", "Revenue", "Region"]

def make_sample(path, seed=42):
    rng = np.random.default_rng(seed)
    names = list(PRODUCTS)
    w = np.array([.06, .09, .14, .07, .05, .2, .18, .07, .06, .08]); w = w / w.sum()
    rows, oid = [], 1000
    for i, day in enumerate(pd.date_range("2024-01-01", "2026-11-30")):
        lam = 9 * (1 + i / 1500) * (1 + .25 * np.sin(2 * np.pi * (day.dayofyear - 80) / 365))
        lam *= 1.3 if day.dayofweek >= 5 else 1
        lam *= 1.35 if day.month in (11, 12) else 1
        for _ in range(rng.poisson(lam)):
            p = rng.choice(names, p=w); cat, price = PRODUCTS[p]
            q = int(rng.integers(1, 4)); up = round(price * rng.uniform(.95, 1.05), 2)
            rows.append((day.strftime("%Y-%m-%d"), f"ORD-{oid}", p, cat, q, up, round(q * up, 2),
                         str(rng.choice(["North", "South", "East", "West"]))))
            oid += 1
    pd.DataFrame(rows, columns=COLS).to_csv(path, index=False)

if __name__ == "__main__":
    make_sample("data/sample_sales.csv")
