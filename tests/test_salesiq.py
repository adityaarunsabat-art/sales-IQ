import os, sys, io, tempfile
os.environ["SALESIQ_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, pandas as pd, pytest
from app import app
from utils import ml
from utils.data import DataError, clean

@pytest.fixture
def client():
    app.config["TESTING"] = True
    c = app.test_client(); c.post("/login", data={"username": "admin", "password": "admin123"}); return c

def test_login_required():
    r = app.test_client().get("/"); assert r.status_code == 302 and "/login" in r.location

def test_bad_login():
    r = app.test_client().post("/login", data={"username": "x", "password": "y"}); assert b"Invalid" in r.data

@pytest.mark.parametrize("url", ["/", "/upload", "/forecast", "/insights", "/reports", "/api/dashboard", "/api/insights",
                                  "/download/report.csv", "/download/predictions.csv?days=7", "/download/sample.csv"])
def test_pages_work(client, url):
    assert client.get(url).status_code == 200

def test_forecast_real_metrics(client):
    d = client.get("/api/forecast?days=30").get_json()
    assert len(d["future"]["values"]) == 30 and set(d["metrics"]) == {"Linear Regression", "Random Forest", "Gradient Boosting"}
    assert d["model"] in d["metrics"] and all(k in d["metrics"][d["model"]] for k in ("MAE", "RMSE", "MAPE", "R2"))

def test_invalid_days(client):
    assert client.get("/api/forecast?days=5").status_code == 400

def test_upload_rejects_bad_files(client):
    r = client.post("/upload", data={"file": (io.BytesIO(b"a,b\n1,2\n"), "x.csv")}, content_type="multipart/form-data")
    assert b"Missing columns" in r.data
    r = client.post("/upload", data={"file": (io.BytesIO(b"hi"), "x.txt")}, content_type="multipart/form-data")
    assert b"choose a .csv" in r.data

def test_upload_valid_then_reset(client):
    df = pd.DataFrame({"Order Date": pd.date_range("2025-01-01", periods=90), "Order ID": range(90), "Product": "A", "Category": "C",
                       "Quantity": 2, "Unit Price": 5.0, "Revenue": 10.0, "Region": "N"})
    r = client.post("/upload", data={"file": (io.BytesIO(df.to_csv(index=False).encode()), "ok.csv")}, content_type="multipart/form-data")
    assert b"Uploaded: 90 rows" in r.data
    client.post("/reset")

def test_clean_fills_revenue_and_drops_duplicates():
    df = pd.DataFrame({"order date": pd.date_range("2025-01-01", periods=70), "Order ID": range(70), "Product": "A", "Category": None,
                       "Quantity": 2, "Unit Price": 5.0, "Revenue": np.nan, "Region": "N"})
    out, info = clean(pd.concat([df, df.head(5)]))
    assert info["removed"] == 5 and (out["Revenue"] == 10).all() and (out["Category"] == "Unknown").all()

def test_clean_too_few_rows():
    with pytest.raises(DataError):
        clean(pd.DataFrame({c: [1] for c in ["Order Date", "Order ID", "Product", "Category", "Quantity", "Unit Price", "Revenue", "Region"]}))

def test_chronological_split():
    assert ml.split_point(100) == 80   # train = first 80 days, test = last 20, never shuffled
