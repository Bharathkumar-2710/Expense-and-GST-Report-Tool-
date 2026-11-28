"""Indian GST calculation engine (CGST/SGST/IGST) and GSTR-1 / GSTR-3B report builder."""

from collections import defaultdict
from datetime import date

import pandas as pd
from sqlalchemy.orm import Session, selectinload

from ..constants import GST_COMPLIANCE_DISCLAIMER, STATE_BY_CODE
from ..models import Business, Expense, Invoice


def compute_gst_split(
    taxable_amount: float,
    gst_rate: float,
    seller_state_code: str,
    place_of_supply_code: str,
    explicit_gst_amount: float | None = None,
) -> dict[str, float | str]:
    """
    Calculate CGST, SGST, or IGST based on Indian GST Place of Supply rules.
    - Intra-state (same state code): CGST = tax/2, SGST = tax/2, IGST = 0
    - Inter-state (different state codes): CGST = 0, SGST = 0, IGST = tax
    """
    taxable = round(float(taxable_amount), 2)
    rate = float(gst_rate)
    total_tax = round(float(explicit_gst_amount), 2) if explicit_gst_amount is not None else round(taxable * (rate / 100.0), 2)

    if str(seller_state_code).zfill(2) == str(place_of_supply_code).zfill(2):
        half = round(total_tax / 2.0, 2)
        # Handle odd paisa cleanly so cgst + sgst == total_tax
        other_half = round(total_tax - half, 2)
        return {
            "supply_type": "intra_state",
            "cgst": half,
            "sgst": other_half,
            "igst": 0.0,
            "total_tax": total_tax,
            "total_amount": round(taxable + total_tax, 2),
        }
    return {
        "supply_type": "inter_state",
        "cgst": 0.0,
        "sgst": 0.0,
        "igst": total_tax,
        "total_tax": total_tax,
        "total_amount": round(taxable + total_tax, 2),
    }


def calculate_invoice_totals(items_payload: list[dict], seller_state_code: str, pos_code: str) -> dict:
    """Compute line-by-line and invoice-level GST totals."""
    computed_items = []
    subtotal = 0.0
    total_cgst = 0.0
    total_sgst = 0.0
    total_igst = 0.0
    supply_type = "intra_state" if str(seller_state_code).zfill(2) == str(pos_code).zfill(2) else "inter_state"

    for item in items_payload:
        qty = float(item["quantity"])
        rate = float(item["rate"])
        discount_pct = float(item.get("discount_pct", 0.0))
        gst_rate = float(item["gst_rate"])

        gross = qty * rate
        taxable_value = round(gross * (1.0 - discount_pct / 100.0), 2)
        split = compute_gst_split(taxable_value, gst_rate, seller_state_code, pos_code)

        computed_items.append(
            {
                **item,
                "taxable_value": taxable_value,
                "cgst_amount": split["cgst"],
                "sgst_amount": split["sgst"],
                "igst_amount": split["igst"],
                "line_total": split["total_amount"],
            }
        )
        subtotal += taxable_value
        total_cgst += split["cgst"]
        total_sgst += split["sgst"]
        total_igst += split["igst"]

    subtotal = round(subtotal, 2)
    total_cgst = round(total_cgst, 2)
    total_sgst = round(total_cgst if supply_type == "intra_state" and abs(total_cgst - total_sgst) < 0.001 else total_sgst, 2)
    total_igst = round(total_igst, 2)
    total_tax = round(total_cgst + total_sgst + total_igst, 2)
    total_amount = round(subtotal + total_tax, 2)

    return {
        "supply_type": supply_type,
        "subtotal": subtotal,
        "cgst_amount": total_cgst,
        "sgst_amount": total_sgst,
        "igst_amount": total_igst,
        "total_tax": total_tax,
        "total_amount": total_amount,
        "items": computed_items,
    }


def _period_bounds(year: int, month: int | None = None) -> tuple[date, date]:
    if month is None:
        return date(year, 1, 1), date(year, 12, 31)
    start = date(year, month, 1)
    if month == 12:
        end = date(year, 12, 31)
    else:
        end = date(year, month + 1, 1) - pd.Timedelta(days=1)
        end = end.date() if hasattr(end, "date") else end
    return start, end


def build_gst_report(db: Session, business: Business, year: int, month: int | None = None) -> dict:
    """
    Build comprehensive GSTR-1 and GSTR-3B working report for a given month (or full year if month is None).
    Uses fast indexed queries + pandas aggregation so thousands of rows process in milliseconds.
    """
    start_date, end_date = _period_bounds(year, month)

    invoices = (
        db.query(Invoice)
        .options(selectinload(Invoice.items))
        .filter(
            Invoice.business_id == business.id,
            Invoice.invoice_date >= start_date,
            Invoice.invoice_date <= end_date,
        )
        .order_by(Invoice.invoice_date.asc())
        .all()
    )

    expenses = (
        db.query(Expense)
        .filter(
            Expense.business_id == business.id,
            Expense.expense_date >= start_date,
            Expense.expense_date <= end_date,
        )
        .order_by(Expense.expense_date.asc())
        .all()
    )

    # --- Output GST & GSTR-1 Sections ---
    b2b_rows = []
    b2cl_rows = []
    b2cs_map: dict[tuple[str, float], dict] = {}
    hsn_map: dict[tuple[str, float], dict] = {}

    out_taxable = out_cgst = out_sgst = out_igst = 0.0

    for inv in invoices:
        out_taxable += inv.subtotal
        out_cgst += inv.cgst_amount
        out_sgst += inv.sgst_amount
        out_igst += inv.igst_amount

        pos_label = f"{inv.place_of_supply_code}-{inv.place_of_supply_state}"
        if inv.customer_gstin:
            b2b_rows.append(
                {
                    "invoice_number": inv.invoice_number,
                    "invoice_date": inv.invoice_date.isoformat(),
                    "recipient_name": inv.customer_name,
                    "recipient_gstin": inv.customer_gstin,
                    "place_of_supply": pos_label,
                    "supply_type": "Intra-State" if inv.supply_type == "intra_state" else "Inter-State",
                    "taxable_value": round(inv.subtotal, 2),
                    "cgst": round(inv.cgst_amount, 2),
                    "sgst": round(inv.sgst_amount, 2),
                    "igst": round(inv.igst_amount, 2),
                    "invoice_value": round(inv.total_amount, 2),
                }
            )
        elif inv.supply_type == "inter_state" and inv.total_amount > 250000:
            b2cl_rows.append(
                {
                    "invoice_number": inv.invoice_number,
                    "invoice_date": inv.invoice_date.isoformat(),
                    "recipient_name": inv.customer_name,
                    "place_of_supply": pos_label,
                    "taxable_value": round(inv.subtotal, 2),
                    "igst": round(inv.igst_amount, 2),
                    "invoice_value": round(inv.total_amount, 2),
                }
            )
        else:
            # Group B2CS by Place of Supply & GST rate
            for item in inv.items:
                key = (pos_label, item.gst_rate)
                if key not in b2cs_map:
                    b2cs_map[key] = {
                        "place_of_supply": pos_label,
                        "gst_rate": item.gst_rate,
                        "taxable_value": 0.0,
                        "cgst": 0.0,
                        "sgst": 0.0,
                        "igst": 0.0,
                    }
                b2cs_map[key]["taxable_value"] += item.taxable_value
                b2cs_map[key]["cgst"] += item.cgst_amount
                b2cs_map[key]["sgst"] += item.sgst_amount
                b2cs_map[key]["igst"] += item.igst_amount

        for item in inv.items:
            hkey = (item.hsn_sac, item.gst_rate)
            if hkey not in hsn_map:
                hsn_map[hkey] = {
                    "hsn_sac": item.hsn_sac,
                    "description": item.description[:60],
                    "uqc": item.unit,
                    "gst_rate": item.gst_rate,
                    "total_quantity": 0.0,
                    "taxable_value": 0.0,
                    "cgst": 0.0,
                    "sgst": 0.0,
                    "igst": 0.0,
                    "total_tax": 0.0,
                }
            hsn_map[hkey]["total_quantity"] += item.quantity
            hsn_map[hkey]["taxable_value"] += item.taxable_value
            hsn_map[hkey]["cgst"] += item.cgst_amount
            hsn_map[hkey]["sgst"] += item.sgst_amount
            hsn_map[hkey]["igst"] += item.igst_amount
            hsn_map[hkey]["total_tax"] += item.cgst_amount + item.sgst_amount + item.igst_amount

    b2cs_rows = [{k: round(v, 2) if isinstance(v, float) and k != "gst_rate" else v for k, v in row.items()} for row in b2cs_map.values()]
    hsn_rows = [{k: round(v, 2) if isinstance(v, float) and k != "gst_rate" else v for k, v in row.items()} for row in hsn_map.values()]

    # --- Input GST (ITC) from Purchases & Expenses ---
    in_taxable = in_cgst = in_sgst = in_igst = ineligible_gst = 0.0
    itc_by_category: dict[str, dict] = defaultdict(lambda: {"taxable": 0.0, "itc_claimed": 0.0, "count": 0})

    for exp in expenses:
        in_taxable += exp.taxable_amount
        if exp.itc_eligible:
            in_cgst += exp.cgst_paid
            in_sgst += exp.sgst_paid
            in_igst += exp.igst_paid
            itc_by_category[exp.category]["itc_claimed"] += exp.gst_paid
        else:
            ineligible_gst += exp.gst_paid
        itc_by_category[exp.category]["taxable"] += exp.taxable_amount
        itc_by_category[exp.category]["count"] += 1

    output_total = round(out_cgst + out_sgst + out_igst, 2)
    input_total = round(in_cgst + in_sgst + in_igst, 2)
    net_payable = round(output_total - input_total, 2)

    # GSTR-3B Section 3.2: Inter-state supplies to unregistered persons (B2C)
    inter_state_unreg = sum(
        inv.subtotal for inv in invoices if inv.supply_type == "inter_state" and not inv.customer_gstin
    )
    inter_state_unreg_igst = sum(
        inv.igst_amount for inv in invoices if inv.supply_type == "inter_state" and not inv.customer_gstin
    )

    period_label = f"{year}-{str(month).zfill(2)}" if month else f"FY/Year {year}"

    return {
        "period": period_label,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "business": {
            "name": business.name,
            "gstin": business.gstin,
            "state": f"{business.state_code}-{business.state}",
        },
        "summary": {
            "invoice_count": len(invoices),
            "expense_count": len(expenses),
            "output_taxable_value": round(out_taxable, 2),
            "output_cgst": round(out_cgst, 2),
            "output_sgst": round(out_sgst, 2),
            "output_igst": round(out_igst, 2),
            "total_output_gst": output_total,
            "input_taxable_value": round(in_taxable, 2),
            "input_cgst": round(in_cgst, 2),
            "input_sgst": round(in_sgst, 2),
            "input_igst": round(in_igst, 2),
            "total_input_itc": input_total,
            "ineligible_itc": round(ineligible_gst, 2),
            "net_cgst_payable": round(max(0.0, out_cgst - in_cgst), 2),
            "net_sgst_payable": round(max(0.0, out_sgst - in_sgst), 2),
            "net_igst_payable": round(max(0.0, out_igst - in_igst), 2),
            "net_gst_payable": round(max(0.0, net_payable), 2),
            "itc_credit_carry_forward": round(abs(min(0.0, net_payable)), 2),
        },
        "gstr1": {
            "table_4_b2b": b2b_rows,
            "table_5_b2cl": b2cl_rows,
            "table_7_b2cs": b2cs_rows,
            "table_12_hsn": hsn_rows,
        },
        "gstr3b": {
            "table_3_1_outward_taxable": {
                "nature_of_supplies": "Outward taxable supplies (other than zero rated, nil rated and exempted)",
                "total_taxable_value": round(out_taxable, 2),
                "integrated_tax": round(out_igst, 2),
                "central_tax": round(out_cgst, 2),
                "state_ut_tax": round(out_sgst, 2),
            },
            "table_3_2_inter_state_unregistered": {
                "taxable_value": round(inter_state_unreg, 2),
                "integrated_tax": round(inter_state_unreg_igst, 2),
            },
            "table_4_eligible_itc": {
                "import_goods": {"igst": 0.0, "cgst": 0.0, "sgst": 0.0},
                "all_other_itc": {
                    "igst": round(in_igst, 2),
                    "cgst": round(in_cgst, 2),
                    "sgst": round(in_sgst, 2),
                },
                "ineligible_itc": round(ineligible_gst, 2),
            },
            "table_6_1_tax_payable": {
                "igst": {"tax_payable": round(out_igst, 2), "paid_through_itc": round(min(out_igst, in_igst), 2), "cash_payable": round(max(0.0, out_igst - in_igst), 2)},
                "cgst": {"tax_payable": round(out_cgst, 2), "paid_through_itc": round(min(out_cgst, in_cgst), 2), "cash_payable": round(max(0.0, out_cgst - in_cgst), 2)},
                "sgst": {"tax_payable": round(out_sgst, 2), "paid_through_itc": round(min(out_sgst, in_sgst), 2), "cash_payable": round(max(0.0, out_sgst - in_sgst), 2)},
            },
            "itc_by_category": [
                {
                    "category": cat,
                    "bills": vals["count"],
                    "taxable_value": round(vals["taxable"], 2),
                    "itc_claimed": round(vals["itc_claimed"], 2),
                }
                for cat, vals in sorted(itc_by_category.items(), key=lambda x: x[1]["itc_claimed"], reverse=True)
            ],
        },
        "disclaimer": GST_COMPLIANCE_DISCLAIMER,
    }


def build_expense_pnl_report(db: Session, business: Business, year: int, month: int | None = None) -> dict:
    """Fast pandas-backed Expense Breakdown & Profit/Loss summary for monthly or full-year periods."""
    start_date, end_date = _period_bounds(year, month)

    inv_rows = (
        db.query(
            Invoice.invoice_date,
            Invoice.subtotal,
            Invoice.total_tax,
            Invoice.total_amount,
            Invoice.payment_status,
        )
        .filter(
            Invoice.business_id == business.id,
            Invoice.invoice_date >= start_date,
            Invoice.invoice_date <= end_date,
        )
        .all()
    )

    exp_rows = (
        db.query(
            Expense.expense_date,
            Expense.category,
            Expense.taxable_amount,
            Expense.gst_paid,
            Expense.total_amount,
            Expense.payment_status,
            Expense.is_anomaly_flagged,
        )
        .filter(
            Expense.business_id == business.id,
            Expense.expense_date >= start_date,
            Expense.expense_date <= end_date,
        )
        .all()
    )

    inv_df = pd.DataFrame(
        inv_rows,
        columns=["date", "subtotal", "tax", "total", "status"],
    ) if inv_rows else pd.DataFrame(columns=["date", "subtotal", "tax", "total", "status"])

    exp_df = pd.DataFrame(
        exp_rows,
        columns=["date", "category", "taxable", "gst", "total", "status", "anomaly"],
    ) if exp_rows else pd.DataFrame(columns=["date", "category", "taxable", "gst", "total", "status", "anomaly"])

    revenue_excl_gst = float(inv_df["subtotal"].sum()) if not inv_df.empty else 0.0
    revenue_incl_gst = float(inv_df["total"].sum()) if not inv_df.empty else 0.0
    expense_excl_gst = float(exp_df["taxable"].sum()) if not exp_df.empty else 0.0
    expense_incl_gst = float(exp_df["total"].sum()) if not exp_df.empty else 0.0
    net_profit = revenue_excl_gst - expense_excl_gst
    profit_margin = (net_profit / revenue_excl_gst * 100.0) if revenue_excl_gst > 0 else 0.0

    by_category = []
    if not exp_df.empty:
        grouped = (
            exp_df.groupby("category", as_index=False)
            .agg(
                count=("total", "count"),
                taxable_total=("taxable", "sum"),
                gst_total=("gst", "sum"),
                gross_total=("total", "sum"),
            )
            .sort_values("gross_total", ascending=False)
        )
        for _, r in grouped.iterrows():
            share = (float(r["gross_total"]) / expense_incl_gst * 100.0) if expense_incl_gst > 0 else 0.0
            by_category.append(
                {
                    "category": str(r["category"]),
                    "count": int(r["count"]),
                    "taxable_amount": round(float(r["taxable_total"]), 2),
                    "gst_paid": round(float(r["gst_total"]), 2),
                    "total_amount": round(float(r["gross_total"]), 2),
                    "share_pct": round(share, 1),
                }
            )

    monthly_series = []
    if month is None:
        # Build 12-month P&L trend for the selected year
        if not inv_df.empty:
            inv_df["m"] = pd.to_datetime(inv_df["date"]).dt.month
            inv_m = inv_df.groupby("m")[["subtotal", "total"]].sum()
        else:
            inv_m = pd.DataFrame()

        if not exp_df.empty:
            exp_df["m"] = pd.to_datetime(exp_df["date"]).dt.month
            exp_m = exp_df.groupby("m")[["taxable", "total"]].sum()
        else:
            exp_m = pd.DataFrame()

        month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        for m_idx in range(1, 13):
            rev = float(inv_m.loc[m_idx, "subtotal"]) if (not inv_m.empty and m_idx in inv_m.index) else 0.0
            exp_val = float(exp_m.loc[m_idx, "taxable"]) if (not exp_m.empty and m_idx in exp_m.index) else 0.0
            monthly_series.append(
                {
                    "month": m_idx,
                    "label": f"{month_names[m_idx - 1]} {year}",
                    "revenue": round(rev, 2),
                    "expenses": round(exp_val, 2),
                    "profit": round(rev - exp_val, 2),
                }
            )

    return {
        "period": f"{year}-{str(month).zfill(2)}" if month else f"Year {year}",
        "pnl": {
            "revenue_excl_gst": round(revenue_excl_gst, 2),
            "revenue_incl_gst": round(revenue_incl_gst, 2),
            "expenses_excl_gst": round(expense_excl_gst, 2),
            "expenses_incl_gst": round(expense_incl_gst, 2),
            "net_profit": round(net_profit, 2),
            "profit_margin_pct": round(profit_margin, 2),
            "flagged_anomalies": int(exp_df["anomaly"].sum()) if not exp_df.empty else 0,
        },
        "by_category": by_category,
        "monthly_trend": monthly_series,
    }
