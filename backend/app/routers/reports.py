from datetime import date
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..ml.forecasting import forecast_business_expenses
from ..models import Business, Expense, Invoice, User
from ..security import get_current_user
from ..services.gst_engine import _period_bounds, build_expense_pnl_report, build_gst_report
from ..services.reports import (
    generate_expense_report_excel,
    generate_expense_report_pdf,
    generate_gst_report_excel,
    generate_gst_report_pdf,
)

router = APIRouter(prefix="/api/reports", tags=["Dashboard, GST & Expense Reports"])


@router.get("/dashboard")
def get_dashboard_summary(
    year: int | None = Query(default=None),
    month: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    sel_year = year or today.year
    sel_month = month

    biz = db.query(Business).filter(Business.id == current_user.business_id).first()
    gst = build_gst_report(db, biz, sel_year, sel_month)
    pnl = build_expense_pnl_report(db, biz, sel_year, sel_month)
    yearly_pnl = build_expense_pnl_report(db, biz, sel_year, None)
    forecast = forecast_business_expenses(db, biz.id, horizon_months=3)

    # Reminders: pending & overdue invoices + pending supplier bills
    pending_invoices = (
        db.query(Invoice)
        .filter(
            Invoice.business_id == biz.id,
            Invoice.payment_status.in_(["pending", "overdue"]),
        )
        .order_by(Invoice.due_date.asc())
        .limit(8)
        .all()
    )
    pending_expenses = (
        db.query(Expense)
        .filter(Expense.business_id == biz.id, Expense.payment_status == "pending")
        .order_by(Expense.expense_date.desc())
        .limit(8)
        .all()
    )
    anomaly_count = (
        db.query(func.count(Expense.id))
        .filter(Expense.business_id == biz.id, Expense.is_anomaly_flagged.is_(True))
        .scalar()
        or 0
    )

    return {
        "period": gst["period"],
        "kpis": {
            "total_sales": pnl["pnl"]["revenue_incl_gst"],
            "total_expenses": pnl["pnl"]["expenses_incl_gst"],
            "net_profit": pnl["pnl"]["net_profit"],
            "profit_margin_pct": pnl["pnl"]["profit_margin_pct"],
            "net_gst_payable": gst["summary"]["net_gst_payable"],
            "itc_carry_forward": gst["summary"]["itc_credit_carry_forward"],
            "output_gst": gst["summary"]["total_output_gst"],
            "input_itc": gst["summary"]["total_input_itc"],
            "anomaly_alerts": anomaly_count,
        },
        "monthly_trend": yearly_pnl["monthly_trend"],
        "expense_by_category": pnl["by_category"][:6],
        "reminders": {
            "receivables": [
                {
                    "id": inv.id,
                    "invoice_number": inv.invoice_number,
                    "customer_name": inv.customer_name,
                    "amount": inv.total_amount,
                    "due_date": inv.due_date.isoformat() if inv.due_date else None,
                    "status": inv.payment_status,
                }
                for inv in pending_invoices
            ],
            "payables": [
                {
                    "id": exp.id,
                    "supplier_name": exp.supplier_name,
                    "category": exp.category,
                    "amount": exp.total_amount,
                    "expense_date": exp.expense_date.isoformat(),
                }
                for exp in pending_expenses
            ],
        },
        "ml_snapshot": {
            "next_month_forecast": forecast["forecast"][0] if forecast.get("forecast") else None,
            "projected_net_gst": forecast.get("projected_next_month_net_gst"),
            "anomaly_alerts": anomaly_count,
        },
    }


@router.get("/gst")
def get_gst_report(
    year: int = Query(default=date.today().year),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()
    return build_gst_report(db, biz, year, month)


@router.get("/gst/export/excel")
def export_gst_excel(
    year: int = Query(default=date.today().year),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()
    report = build_gst_report(db, biz, year, month)
    xlsx = generate_gst_report_excel(report)
    fname = f"GST_Report_{report['period'].replace(' ', '_')}.xlsx"
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/gst/export/pdf")
def export_gst_pdf(
    year: int = Query(default=date.today().year),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()
    report = build_gst_report(db, biz, year, month)
    pdf = generate_gst_report_pdf(report)
    fname = f"GST_Report_{report['period'].replace(' ', '_')}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/expenses")
def get_expense_report(
    year: int = Query(default=date.today().year),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()
    return build_expense_pnl_report(db, biz, year, month)


@router.get("/expenses/export/excel")
def export_expense_excel(
    year: int = Query(default=date.today().year),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()
    pnl = build_expense_pnl_report(db, biz, year, month)
    start_d, end_d = _period_bounds(year, month)
    expenses = (
        db.query(Expense)
        .filter(Expense.business_id == biz.id, Expense.expense_date >= start_d, Expense.expense_date <= end_d)
        .order_by(Expense.expense_date.desc())
        .all()
    )
    xlsx = generate_expense_report_excel(pnl, expenses)
    fname = f"Expense_PnL_{pnl['period'].replace(' ', '_')}.xlsx"
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/expenses/export/pdf")
def export_expense_pdf(
    year: int = Query(default=date.today().year),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()
    pnl = build_expense_pnl_report(db, biz, year, month)
    pdf = generate_expense_report_pdf(pnl)
    fname = f"Expense_PnL_{pnl['period'].replace(' ', '_')}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
