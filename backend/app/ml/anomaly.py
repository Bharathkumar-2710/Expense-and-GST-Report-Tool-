"""Expense Anomaly, Duplicate Bill, and GST Mismatch Detector using IsolationForest + Statistical Rules."""

from datetime import timedelta
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sqlalchemy.orm import Session

from ..constants import ALLOWED_GST_RATES
from ..models import Expense


def analyze_business_anomalies(db: Session, business_id: int, update_db: bool = True) -> dict:
    """
    Detect three types of anomalies across a business's expenses:
    1. Multivariate spend outliers via scikit-learn IsolationForest + category modified Z-score
    2. Potential duplicate supplier bills (same supplier, similar amount within 3 days)
    3. GST tax calculation / slab anomalies (effective GST % diverges from expected slab)
    """
    expenses = (
        db.query(Expense)
        .filter(Expense.business_id == business_id)
        .order_by(Expense.expense_date.desc())
        .all()
    )

    if not expenses:
        return {"total_checked": 0, "flagged_count": 0, "anomalies": []}

    records = []
    for e in expenses:
        eff_rate = (e.gst_paid / e.taxable_amount * 100.0) if e.taxable_amount > 0 else 0.0
        records.append(
            {
                "id": e.id,
                "date": e.expense_date,
                "supplier": e.supplier_name.strip().lower(),
                "category": e.category,
                "taxable": float(e.taxable_amount),
                "gst_paid": float(e.gst_paid),
                "gst_rate": float(e.gst_rate),
                "eff_rate": eff_rate,
                "total": float(e.total_amount),
            }
        )
    df = pd.DataFrame(records)

    # 1. IsolationForest multivariate outlier detection when >= 10 expenses exist
    iso_outliers: set[int] = set()
    if len(df) >= 10:
        cat_codes = pd.Categorical(df["category"]).codes.astype(float)
        day_of_month = pd.to_datetime(df["date"]).dt.day.to_numpy(dtype=float)
        features = np.column_stack(
            [
                np.log1p(df["total"].to_numpy(dtype=float)),
                cat_codes,
                df["gst_rate"].to_numpy(dtype=float),
                day_of_month,
                np.abs(df["eff_rate"].to_numpy(dtype=float) - df["gst_rate"].to_numpy(dtype=float)),
            ]
        )
        iso = IsolationForest(contamination=0.08, random_state=42)
        preds = iso.fit_predict(features)
        for idx, p in enumerate(preds):
            if p == -1:
                iso_outliers.add(int(df.iloc[idx]["id"]))

    # 2. Category medians for human-friendly spike explanations
    cat_stats: dict[str, tuple[float, float]] = {}
    for cat, grp in df.groupby("category"):
        med = float(grp["total"].median())
        mad = float(np.median(np.abs(grp["total"] - med)))
        cat_stats[str(cat)] = (med, mad)

    # 3. Evaluate each expense and collect human-readable reasons
    flagged_items = []
    for idx, exp in enumerate(expenses):
        reasons: list[str] = []
        severity = "medium"

        med, mad = cat_stats.get(exp.category, (exp.total_amount, 0.0))
        ratio = (exp.total_amount / med) if med > 0 else 1.0
        mod_z = (0.6745 * (exp.total_amount - med) / mad) if mad > 0 else 0.0

        if (exp.id in iso_outliers and ratio >= 1.8) or (ratio >= 2.8 and exp.total_amount > 2000):
            reasons.append(
                f"Unusually high spend for {exp.category}: ₹{exp.total_amount:,.0f} ({ratio:.1f}x typical ₹{med:,.0f})"
            )
            if ratio >= 3.5 or mod_z >= 4.0:
                severity = "high"

        # Check GST rate mismatch
        eff_rate = (exp.gst_paid / exp.taxable_amount * 100.0) if exp.taxable_amount > 0 else 0.0
        if exp.gst_paid > 0 and abs(eff_rate - exp.gst_rate) > 1.5:
            closest = min(ALLOWED_GST_RATES, key=lambda r: abs(r - eff_rate))
            if abs(eff_rate - closest) > 1.5:
                reasons.append(
                    f"GST mismatch: effective rate is {eff_rate:.1f}% vs declared {exp.gst_rate:.0f}%"
                )

        # Check potential duplicate bills within +/- 3 days for same supplier & near-identical amount
        for other in expenses[idx + 1 :]:
            day_diff = abs((exp.expense_date - other.expense_date).days)
            if day_diff > 3:
                continue
            if (
                exp.supplier_name.strip().lower() == other.supplier_name.strip().lower()
                and abs(exp.total_amount - other.total_amount) <= max(5.0, exp.total_amount * 0.01)
            ):
                reasons.append(
                    f"Possible duplicate bill from {exp.supplier_name} on {other.expense_date.isoformat()} (₹{other.total_amount:,.0f})"
                )
                severity = "high"
                break

        is_flagged = len(reasons) > 0
        reason_text = "; ".join(reasons) if reasons else None

        if update_db:
            exp.is_anomaly_flagged = is_flagged
            exp.anomaly_reason = reason_text[:255] if reason_text else None

        if is_flagged:
            flagged_items.append(
                {
                    "expense_id": exp.id,
                    "expense_date": exp.expense_date.isoformat(),
                    "supplier_name": exp.supplier_name,
                    "category": exp.category,
                    "total_amount": round(exp.total_amount, 2),
                    "severity": severity,
                    "reasons": reasons,
                    "reason_summary": reason_text,
                }
            )

    if update_db:
        db.commit()

    return {
        "total_checked": len(expenses),
        "flagged_count": len(flagged_items),
        "anomalies": flagged_items,
    }
