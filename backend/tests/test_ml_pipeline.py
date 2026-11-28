from datetime import date, timedelta
from pathlib import Path
from PIL import Image, PngImagePlugin

from app.config import get_settings
from app.ml.ocr_engine import extract_text_from_bill, parse_bill_fields
from app.models import Expense, User
from app.routers.auth import register_business
from app.routers.expenses import create_expense, delete_expense, dismiss_anomaly, list_expenses
from app.routers.ml import (
    get_categorizer_metrics,
    get_expense_forecast,
    get_or_scan_anomalies,
    predict_expense_category,
    retrain_business_categorizer,
)
from app.schemas import CategorizeRequest, ExpenseCreate, RegisterRequest


def test_ml_categorizer_ocr_forecast_and_anomaly_pipeline(db):
    auth = register_business(
        RegisterRequest(
            full_name="ML Owner",
            email="ml_owner_v2@test.in",
            password="Password@123",
            business_name="ML Retail LLP",
            gstin="29AABCM1122K1Z1",
            address="HSR Layout, Bengaluru",
            state_code="29",
        ),
        db=db,
    )
    owner = db.query(User).filter(User.id == auth.user.id).first()

    # 0. Empty history forecast gracefully returns insufficient_data
    empty_fc = get_expense_forecast(horizon_months=3, current_user=owner, db=db)
    assert empty_fc["status"] == "insufficient_data"

    # 1. ML Categorizer predictions & explainable keywords
    pred = predict_expense_category(
        CategorizeRequest(description="Airtel fiber broadband internet monthly plan", supplier_name="Airtel"),
        current_user=owner,
    )
    assert pred["predicted_category"] == "Utilities & Internet"
    assert pred["confidence"] > 0.3
    assert len(pred["top_predictions"]) == 3
    assert len(pred["trigger_keywords"]) >= 1

    # 2. Bill photo OCR + ML extraction (PNG metadata + raw text inter-state IGST + filename fallback)
    img_path = Path(get_settings().UPLOAD_DIR) / "bluedart_bill.png"
    img = Image.new("RGB", (400, 200), color="white")
    meta = PngImagePlugin.PngInfo()
    meta.add_text(
        "bill_text",
        "BlueDart Express Ltd\nGSTIN: 27AAACB1234R1Z9\nBill No: BD-778\nDate: 15/10/2026\nTaxable Value: 2000.00\nCGST: 180.00\nSGST: 180.00\nGrand Total: 2360.00",
    )
    img.save(img_path, format="PNG", pnginfo=meta)

    raw_txt, mode = extract_text_from_bill(img_path)
    parsed = parse_bill_fields(raw_txt, business_id=owner.business_id, engine_mode=mode)
    assert parsed["extracted"]["supplier_gstin"] == "27AAACB1234R1Z9"
    assert parsed["extracted"]["bill_number"] == "BD-778"
    assert parsed["extracted"]["expense_date"] == "2026-10-15"
    assert parsed["extracted"]["taxable_amount"] == 2000.0
    assert parsed["extracted"]["gst_paid"] == 360.0
    assert parsed["extracted"]["supply_type"] == "intra_state"
    assert parsed["ml_category"]["predicted_category"] == "Logistics & Freight"

    # Raw text override with IGST (inter-state)
    raw_override, mode2 = extract_text_from_bill(
        None,
        raw_text_override="Amazon Web Services\nGSTIN 29AAACC7732P1Z8\nDate: 2026-11-05\nSubtotal: 4000\nIGST: 720\nTotal: 4720",
    )
    parsed2 = parse_bill_fields(raw_override, business_id=owner.business_id, engine_mode=mode2)
    assert parsed2["extracted"]["supply_type"] == "inter_state"
    assert parsed2["ml_category"]["predicted_category"] == "Software & Cloud Subscriptions"

    # Auto-category expense creation (category omitted -> ML assigns automatically)
    auto_exp = create_expense(
        ExpenseCreate(
            supplier_name="Zoho Books",
            description="Zoho CRM software monthly subscription",
            expense_date=date.today() - timedelta(days=150),
            taxable_amount=1500,
            gst_rate=18,
            category=None,
        ),
        current_user=owner,
        db=db,
    )
    assert auto_exp.category == "Software & Cloud Subscriptions"
    assert auto_exp.ml_confidence is not None

    # 3. Short-history Ridge forecast (3 months)
    for m in range(2, 0, -1):
        create_expense(
            ExpenseCreate(
                supplier_name="IndianOil Pump",
                description="Petrol diesel fuel bill",
                expense_date=date.today() - timedelta(days=30 * m),
                taxable_amount=3000,
                gst_rate=0,
            ),
            current_user=owner,
            db=db,
        )
    short_fc = get_expense_forecast(horizon_months=2, current_user=owner, db=db)
    assert short_fc["status"] == "ready"
    assert len(short_fc["forecast"]) == 2

    # 4. Full Ensemble forecast (6+ months) + Anomaly tests (spike, duplicate, GST mismatch)
    for m in range(6, 2, -1):
        create_expense(
            ExpenseCreate(
                supplier_name="IndianOil Pump",
                description="Petrol diesel fuel bill",
                expense_date=date.today() - timedelta(days=31 * m),
                taxable_amount=3100,
                gst_rate=0,
            ),
            current_user=owner,
            db=db,
        )

    # Spike anomaly
    spike = create_expense(
        ExpenseCreate(
            supplier_name="IndianOil Pump",
            description="Bulk fuel tank expense",
            expense_date=date.today(),
            taxable_amount=28000,
            gst_rate=0,
        ),
        current_user=owner,
        db=db,
    )
    # Duplicate + GST mismatch
    d1 = create_expense(
        ExpenseCreate(
            supplier_name="Airtel Fiber",
            description="Broadband internet plan",
            expense_date=date.today(),
            taxable_amount=2000,
            gst_rate=18,
            gst_paid=100,  # Mismatch vs 18% (360)
        ),
        current_user=owner,
        db=db,
    )
    create_expense(
        ExpenseCreate(
            supplier_name="Airtel Fiber",
            description="Broadband internet plan",
            expense_date=date.today() - timedelta(days=1),
            taxable_amount=2000,
            gst_rate=18,
            gst_paid=100,
        ),
        current_user=owner,
        db=db,
    )

    full_fc = get_expense_forecast(horizon_months=3, current_user=owner, db=db)
    assert "Ensemble" in full_fc["model"]
    assert len(full_fc["forecast"]) == 3
    assert all(pt["predicted_expense"] >= 0 and pt["lower_bound"] >= 0 for pt in full_fc["forecast"])

    an = get_or_scan_anomalies(rescan=True, current_user=owner, db=db)
    assert an["flagged_count"] >= 2
    assert len(list_expenses(category=None, status_filter=None, anomalies_only=True, search=None, limit=100, current_user=owner, db=db)) >= 2

    dismissed = dismiss_anomaly(spike.id, current_user=owner, db=db)
    assert dismissed.is_anomaly_flagged is False

    delete_expense(d1.id, current_user=owner, db=db)

    # 5. Personalized retraining & metrics
    retrain = retrain_business_categorizer(current_user=owner, db=db)
    assert retrain["metrics"]["business_personalized"] is True
    metrics = get_categorizer_metrics(current_user=owner)
    assert metrics["model_source"] == f"personalized-biz-{owner.business_id}"
