import os, sqlite3
from functools import wraps
import pandas as pd
from flask import Flask, Response, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from utils import ml
from utils.data import DataError, clean
from utils.sample import make_sample

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("SALESIQ_DB", os.path.join(BASE, "data", "salesiq.db"))
SAMPLE = os.path.join(BASE, "data", "sample_sales.csv")
MODELS_DIR = os.path.join(BASE, "models")
PWHASH = generate_password_hash(os.environ.get("SALESIQ_PASSWORD", "admin123"))   # demo login: admin / admin123

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-change-me")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

def login_required(fn):
    @wraps(fn)
    def w(*a, **k):
        return fn(*a, **k) if "user" in session else redirect(url_for("login"))
    return w

# ---------- data layer ----------
def save(df):
    d = df.copy(); d["Order Date"] = d["Order Date"].dt.strftime("%Y-%m-%d")
    with sqlite3.connect(DB) as c:
        d.to_sql("sales", c, if_exists="replace", index=False)

def load_sample():
    if not os.path.exists(SAMPLE):
        make_sample(SAMPLE)
    df, _ = clean(pd.read_csv(SAMPLE)); save(df); return df

def load():
    try:
        with sqlite3.connect(DB) as c:
            df = pd.read_sql("select * from sales", c, parse_dates=["Order Date"])
    except Exception:
        df = None
    return load_sample() if df is None or df.empty else df

def ser(s):
    return {"labels": [str(i) for i in s.index], "values": [round(float(v), 2) for v in s.values]}

def kpis(df):
    m = df.groupby(df["Order Date"].dt.to_period("M"))["Revenue"].sum()
    growth = float((m.iloc[-1] / m.iloc[-2] - 1) * 100) if len(m) > 1 and m.iloc[-2] else 0.0
    rev, orders = float(df["Revenue"].sum()), int(df["Order ID"].nunique())
    return {"revenue": round(rev, 2), "orders": orders, "aov": round(rev / max(orders, 1), 2),
            "best_product": str(df.groupby("Product")["Quantity"].sum().idxmax()), "growth": round(growth, 1)}

def insights(df):
    d = df.assign(M=df["Order Date"].dt.to_period("M").astype(str), Y=df["Order Date"].dt.year)
    g = lambda k: d.groupby(k)["Revenue"].sum()
    monthly = g("M")
    return {"monthly": ser(monthly), "yearly": ser(g("Y")), "product": ser(g("Product").sort_values(ascending=False)),
            "category": ser(g("Category").sort_values(ascending=False)), "region": ser(g("Region").sort_values(ascending=False)),
            "growth": ser((monthly.pct_change() * 100).round(1).fillna(0)), "dist": df["Revenue"].round(2).tolist()}

def summary(df, ins):
    top = lambda s: max(zip(s["values"], s["labels"]))[1]
    k = kpis(df)
    return [f"Total revenue is ${k['revenue']:,.0f} from {k['orders']:,} orders (average ${k['aov']:,.2f} per order).",
            f"Top product by revenue: {top(ins['product'])}. Best seller by units: {k['best_product']}.",
            f"Top category: {top(ins['category'])}. Top region: {top(ins['region'])}.",
            f"Strongest month: {top(ins['monthly'])}.",
            f"Latest month revenue changed {k['growth']:+.1f}% versus the previous month."]

# ---------- auth ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form.get("username", "").strip() == "admin" and check_password_hash(PWHASH, request.form.get("password", "")):
            session["user"] = "admin"; return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login"))

# ---------- pages ----------
@app.route("/")
@login_required
def dashboard():
    return render_template("dashboard.html", page="dashboard")

@app.route("/forecast")
@login_required
def forecast_page():
    return render_template("predict.html", page="predict")

@app.route("/insights")
@login_required
def insights_page():
    return render_template("insights.html", page="insights")

@app.route("/reports")
@login_required
def reports():
    df = load()
    return render_template("reports.html", page="reports", points=summary(df, insights(df)))

@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    info = None
    if request.method == "POST":
        f = request.files.get("file")
        if not f or not f.filename.lower().endswith(".csv"):
            flash("Please choose a .csv file.", "danger")
        else:
            try:
                df, info = clean(pd.read_csv(f)); save(df)
                flash(f"Uploaded: {info['rows_kept']} rows kept, {info['removed']} removed during cleaning.", "success")
            except DataError as e:
                flash(str(e), "danger")
            except Exception:
                flash("Could not read that file as a CSV.", "danger")
    df = load()
    table = df.head(15).to_html(classes="table table-sm", index=False, border=0)
    return render_template("upload.html", page="upload", table=table, total=len(df))

@app.route("/reset", methods=["POST"])
@login_required
def reset():
    load_sample(); flash("Sample dataset restored.", "success"); return redirect(url_for("upload"))

# ---------- JSON APIs ----------
@app.route("/api/dashboard")
@login_required
def api_dashboard():
    df = load(); ins = insights(df)
    return jsonify(kpis=kpis(df), monthly=ins["monthly"], product=ins["product"])

@app.route("/api/insights")
@login_required
def api_insights():
    df = load(); ins = insights(df); ins["summary"] = summary(df, ins); return jsonify(ins)

@app.route("/api/forecast")
@login_required
def api_forecast():
    days = request.args.get("days", 30, type=int)
    if days not in (7, 30, 90):
        return jsonify(error="days must be 7, 30 or 90"), 400
    try:
        return jsonify(ml.forecast(load(), days, MODELS_DIR))
    except ValueError as e:
        return jsonify(error=str(e)), 422

# ---------- downloads ----------
def csv_response(df, name):
    return Response(df.to_csv(index=False), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={name}"})

@app.route("/download/report.csv")
@login_required
def dl_report():
    ins = insights(load()); rows = []
    for k in ("monthly", "yearly", "product", "category", "region"):
        rows += [(k, l, v) for l, v in zip(ins[k]["labels"], ins[k]["values"])]
    return csv_response(pd.DataFrame(rows, columns=["section", "name", "revenue"]), "salesiq_report.csv")

@app.route("/download/predictions.csv")
@login_required
def dl_predictions():
    days = request.args.get("days", 30, type=int)
    if days not in (7, 30, 90):
        return "days must be 7, 30 or 90", 400
    try:
        r = ml.forecast(load(), days, MODELS_DIR)
    except ValueError as e:
        return str(e), 422
    return csv_response(pd.DataFrame({"date": r["future"]["dates"], "predicted_revenue": r["future"]["values"], "model": r["model"]}), f"predictions_{days}d.csv")

@app.route("/download/sample.csv")
@login_required
def dl_sample():
    load(); return send_file(SAMPLE, as_attachment=True, download_name="sample_sales.csv")

@app.errorhandler(413)
def too_big(_):
    flash("File too large (10 MB max).", "danger"); return redirect(url_for("upload"))

if __name__ == "__main__":
    app.run(debug=True)
