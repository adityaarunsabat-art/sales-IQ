"""Forecasting: daily revenue + calendar features, chronological split, 3 models compared."""
import os
import joblib, numpy as np, pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

def daily(df):
    s = df.groupby(df["Order Date"].dt.normalize())["Revenue"].sum()
    return s.asfreq("D", fill_value=0.0)

def features(idx, t0):
    # Only calendar/trend features -> future rows can be built without leaking or guessing lags.
    return pd.DataFrame({"t": (idx - t0).days, "dow": idx.dayofweek, "weekend": (idx.dayofweek >= 5).astype(int),
                         "month": idx.month, "dom": idx.day, "doy": idx.dayofyear}, index=idx)

def models():
    return {"Linear Regression": LinearRegression(),
            "Random Forest": RandomForestRegressor(n_estimators=200, random_state=42),
            "Gradient Boosting": GradientBoostingRegressor(random_state=42)}

def metrics(y, p):
    nz = y != 0
    mape = float(np.mean(np.abs((y[nz] - p[nz]) / y[nz])) * 100) if nz.any() else None
    return {"MAE": round(float(mean_absolute_error(y, p)), 2),
            "RMSE": round(float(np.sqrt(mean_squared_error(y, p))), 2),
            "MAPE": None if mape is None else round(mape, 2), "R2": round(float(r2_score(y, p)), 3)}

def split_point(n):
    return int(n * 0.8)          # first 80% train, last 20% test (never shuffled)

def forecast(df, days, model_dir=None):
    s = daily(df)
    if len(s) < 60:
        raise ValueError("Need at least 60 days of sales history to forecast.")
    t0 = s.index[0]; X = features(s.index, t0); cut = split_point(len(s))
    Xtr, Xte, ytr, yte = X.iloc[:cut], X.iloc[cut:], s.values[:cut], s.values[cut:]
    res, preds = {}, {}
    for name, m in models().items():
        m.fit(Xtr, ytr); preds[name] = m.predict(Xte); res[name] = metrics(yte, preds[name])
    best = min(res, key=lambda k: res[k]["RMSE"])
    final = models()[best].fit(X, s.values)                      # refit winner on all history
    fidx = pd.date_range(s.index[-1] + pd.Timedelta(days=1), periods=days)
    fp = np.clip(final.predict(features(fidx, t0)), 0, None)
    if model_dir:
        os.makedirs(model_dir, exist_ok=True); joblib.dump(final, os.path.join(model_dir, "best_model.joblib"))
    f = lambda idx: [d.strftime("%Y-%m-%d") for d in idx]
    return {"model": best, "metrics": res, "horizon": days,
            "actual": {"dates": f(s.index[-120:]), "values": np.round(s.values[-120:], 2).tolist()},
            "backtest": {"dates": f(s.index[cut:]), "values": np.round(preds[best], 2).tolist()},
            "future": {"dates": f(fidx), "values": np.round(fp, 2).tolist()}}
