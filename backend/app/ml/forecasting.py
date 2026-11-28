"""Time-series Expense & GST Forecasting using scikit-learn (Ridge + GradientBoosting ensemble)."""

from datetime import date
import math

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sqlalchemy.orm import Session

from ..models import Expense, Invoice


def _next_month_label(last_period: pd.Period, offset: int) -> str:
    target = last_period + offset
    return target.strftime("%b %Y")


def forecast_business_expenses(db: Session, business_id: int, horizon_months: int = 3) -> dict:
    """
    Build monthly expense & revenue series from DB records, engineer lag + rolling + seasonal features,
    evaluate regression accuracy, and forecast next `horizon_months` with 90% confidence intervals.
    """
    rows = (
        db.query(Expense.expense_date, Expense.total_amount, Expense.gst_paid, Expense.category)
        .filter(Expense.business_id == business_id)
        .order_by(Expense.expense_date.asc())
        .all()
    )

    inv_rows = (
        db.query(Invoice.invoice_date, Invoice.total_tax, Invoice.total_amount)
        .filter(Invoice.business_id == business_id)
        .order_by(Invoice.invoice_date.asc())
        .all()
    )

    if not rows:
        return {
            "status": "insufficient_data",
            "message": "Record at least 2 months of expenses to generate ML expense forecasts.",
            "history": [],
            "forecast": [],
            "category_forecasts": [],
            "metrics": {},
        }

    df = pd.DataFrame(rows, columns=["date", "amount", "gst_paid", "category"])
    df["period"] = pd.to_datetime(df["date"]).dt.to_period("M")

    # Fill continuous monthly calendar between min & max period
    full_range = pd.period_range(df["period"].min(), df["period"].max(), freq="M")
    monthly = (
        df.groupby("period")[["amount", "gst_paid"]]
        .sum()
        .reindex(full_range, fill_value=0.0)
        .reset_index()
        .rename(columns={"index": "period"})
    )

    history = [
        {
            "period": row["period"].strftime("%b %Y"),
            "period_iso": row["period"].strftime("%Y-%m"),
            "actual_expense": round(float(row["amount"]), 2),
            "actual_itc": round(float(row["gst_paid"]), 2),
        }
        for _, row in monthly.iterrows()
    ]

    y_vals = monthly["amount"].to_numpy(dtype=float)
    n = len(y_vals)

    # Feature engineering for supervised ML regression when >= 5 months exist; adaptive Ridge/Trend fallback for shorter history
    if n >= 5:
        X_rows, y_targets = [], []
        for i in range(3, n):
            m_num = monthly.loc[i, "period"].month
            X_rows.append(
                [
                    i,
                    y_vals[i - 1],
                    y_vals[i - 2],
                    float(np.mean(y_vals[i - 3 : i])),
                    math.sin(2 * math.pi * m_num / 12.0),
                    math.cos(2 * math.pi * m_num / 12.0),
                ]
            )
            y_targets.append(y_vals[i])

        X = np.array(X_rows, dtype=float)
        y = np.array(y_targets, dtype=float)

        ridge = Ridge(alpha=5.0)
        gbr = GradientBoostingRegressor(
            n_estimators=60,
            max_depth=2,
            learning_rate=0.08,
            random_state=42,
        )
        ridge.fit(X, y)
        gbr.fit(X, y)

        preds_in = 0.45 * ridge.predict(X) + 0.55 * gbr.predict(X)
        mae = float(mean_absolute_error(y, preds_in))
        rmse = float(root_mean_squared_error(y, preds_in))
        residual_std = float(np.std(y - preds_in)) if len(y) > 1 else max(float(np.std(y_vals)) * 0.15, 500.0)
        model_name = "Ensemble (GradientBoosting + Ridge Lag/Seasonality)"
    else:
        # Lightweight trend Ridge model for young accounts (2-4 months)
        idx = np.arange(n, dtype=float).reshape(-1, 1)
        ridge = Ridge(alpha=2.0)
        ridge.fit(idx, y_vals)
        preds_in = ridge.predict(idx)
        mae = float(mean_absolute_error(y_vals, preds_in))
        rmse = float(root_mean_squared_error(y_vals, preds_in))
        residual_std = max(float(np.std(y_vals)) * 0.2, 500.0)
        gbr = None
        model_name = "Ridge Trend Regressor (Short-History Mode)"

    # Recursive multi-step forecast
    last_period = monthly["period"].iloc[-1]
    rolling_series = list(y_vals)
    avg_gst_ratio = float(monthly["gst_paid"].sum() / monthly["amount"].sum()) if monthly["amount"].sum() > 0 else 0.15

    forecast_points = []
    for step in range(1, horizon_months + 1):
        target_period = last_period + step
        idx_t = n - 1 + step
        if n >= 5 and gbr is not None:
            m_num = target_period.month
            feat = np.array(
                [
                    [
                        idx_t,
                        rolling_series[-1],
                        rolling_series[-2],
                        float(np.mean(rolling_series[-3:])),
                        math.sin(2 * math.pi * m_num / 12.0),
                        math.cos(2 * math.pi * m_num / 12.0),
                    ]
                ]
            )
            pred = float(0.45 * ridge.predict(feat)[0] + 0.55 * gbr.predict(feat)[0])
        else:
            pred = float(ridge.predict(np.array([[idx_t]]))[0])

        # Clamp negative predictions while allowing realistic variance
        pred = max(0.0, pred)
        band = 1.645 * max(residual_std, pred * 0.08) * math.sqrt(step)
        rolling_series.append(pred)

        forecast_points.append(
            {
                "period": _next_month_label(last_period, step),
                "period_iso": target_period.strftime("%Y-%m"),
                "predicted_expense": round(pred, 2),
                "lower_bound": round(max(0.0, pred - band), 2),
                "upper_bound": round(pred + band, 2),
                "projected_itc": round(pred * avg_gst_ratio, 2),
            }
        )

    # Category-level next-month projection using weighted moving average + trend
    cat_forecasts = []
    recent_periods = full_range[-3:]
    for cat, grp in df.groupby("category"):
        cat_m = grp.groupby("period")["amount"].sum().reindex(full_range, fill_value=0.0)
        recent_vals = cat_m.loc[recent_periods].to_numpy(dtype=float)
        weights = np.arange(1, len(recent_vals) + 1, dtype=float)
        weighted_avg = float(np.average(recent_vals, weights=weights)) if len(recent_vals) else 0.0
        overall_avg = float(cat_m.mean())
        trend_pct = ((weighted_avg - overall_avg) / overall_avg * 100.0) if overall_avg > 0 else 0.0
        cat_forecasts.append(
            {
                "category": str(cat),
                "monthly_avg": round(overall_avg, 2),
                "next_month_forecast": round(max(0.0, weighted_avg), 2),
                "trend_pct": round(trend_pct, 1),
            }
        )
    cat_forecasts.sort(key=lambda x: x["next_month_forecast"], reverse=True)

    # Projected GST cashflow note from recent invoices
    avg_output_gst = 0.0
    if inv_rows:
        idf = pd.DataFrame(inv_rows, columns=["date", "tax", "amount"])
        idf["period"] = pd.to_datetime(idf["date"]).dt.to_period("M")
        avg_output_gst = float(idf.groupby("period")["tax"].sum().tail(3).mean())

    next_itc = forecast_points[0]["projected_itc"] if forecast_points else 0.0

    return {
        "status": "ready",
        "model": model_name,
        "months_analyzed": n,
        "history": history[-12:],
        "forecast": forecast_points,
        "category_forecasts": cat_forecasts[:6],
        "projected_next_month_net_gst": round(max(0.0, avg_output_gst - next_itc), 2),
        "metrics": {
            "mae": round(mae, 2),
            "rmse": round(rmse, 2),
            "avg_monthly_spend": round(float(np.mean(y_vals)), 2),
        },
    }
