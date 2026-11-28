from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..ml.anomaly import analyze_business_anomalies
from ..ml.categorizer import categorizer_service
from ..ml.forecasting import forecast_business_expenses
from ..models import Expense, User
from ..schemas import CategorizeRequest, CategorizeResponse
from ..security import get_current_user

router = APIRouter(prefix="/api/ml", tags=["ML Intelligence"])


@router.post("/categorize", response_model=CategorizeResponse)
def predict_expense_category(
    payload: CategorizeRequest,
    current_user: User = Depends(get_current_user),
):
    return categorizer_service.predict(
        description=payload.description,
        supplier_name=payload.supplier_name,
        gst_rate=payload.gst_rate,
        business_id=current_user.business_id,
    )


@router.post("/retrain-categorizer")
def retrain_business_categorizer(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    expenses = (
        db.query(Expense.supplier_name, Expense.description, Expense.category)
        .filter(Expense.business_id == current_user.business_id)
        .all()
    )
    extra = [(f"{sup} {desc}", cat) for sup, desc, cat in expenses]
    metrics = categorizer_service.train(extra_samples=extra, business_id=current_user.business_id)
    return {
        "message": f"Retrained ML categorizer using {len(extra)} business expense records.",
        "metrics": metrics,
    }


@router.get("/categorizer-metrics")
def get_categorizer_metrics(current_user: User = Depends(get_current_user)):
    return categorizer_service.get_metrics(business_id=current_user.business_id)


@router.get("/forecast")
def get_expense_forecast(
    horizon_months: int = Query(default=3, ge=1, le=6),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return forecast_business_expenses(db, current_user.business_id, horizon_months=horizon_months)


@router.get("/anomalies")
def get_or_scan_anomalies(
    rescan: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return analyze_business_anomalies(db, current_user.business_id, update_db=rescan)
