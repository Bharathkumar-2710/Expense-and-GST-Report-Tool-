from datetime import date, timedelta
from pathlib import Path
from PIL import Image, PngImagePlugin

from app.config import get_settings
from app.ml.ocr_engine import extract_text_from_bill, parse_bill_fields
from app.models import User
from app.routers.auth import register_business
from app.routers.expenses import create_expense
from app.routers.ml import get_expense_forecast, get_or_scan_anomalies, predict_expense_category, retrain_business_categorizer
from app.schemas import CategorizeRequest, ExpenseCreate, RegisterRequest


def test_ml_categorizer_ocr_forecast_and_anomaly_pipeline(db):
    auth = register_business(
        RegisterRequest(
            full_name="ML Owner",
            email="ml_owner@test.in",
            password="Password@123",
            business_name="ML Retail LLP",
            gstin="29AABCM1122K1Z1",
            address="HSR Layout, Bengaluru",
            state_code="29",
        ),
        db=db,
    )
    owner = db.query(User).filter(User.id == auth.user.id).first()

    # 1. ML Categorizer prediction
    pred = predict_expense_category(
        CategorizeRequest(description="Airtel fiber broadband internet monthly plan", supplier_name="Airtel"),
        current_user=owner,
    )
    assert pred["predicted_category"] == "Utilities & Internet"
    assert pred["confidence"] > 0.3

    # 2. Bill photo OCR + ML field extraction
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
    assert parsed["extracted"]["taxable_amount"] == 2000.0
    assert parsed["extracted"]["gst_paid"] == 360.0
    assert parsed["ml_category"]["predicted_category"] == "Logistics & Freight"

    # 3. Multi-month expenses + spike anomaly
    base = date.today().replace(day=10)
    for m in range(5, 0, -1):
        d = base - timedelta(days=30 * m)
        create_expense(
            ExpenseCreate(
                supplier_name="IndianOil Pump",
                description="Petrol diesel fuel bill",
                expense_date=d,
                taxable_amount=3000,
                gst_rate=0,
            ),
            current_user=owner,
            db=db,
        )

    create_expense(
        ExpenseCreate(
            supplier_name="IndianOil Pump",
            description="Bulk fuel tank expense",
            expense_date=date.today(),
            taxable_amount=25000,
            gst_rate=0,
        ),
        current_user=owner,
        db=db,
    )

    fc = get_expense_forecast(horizon_months=3, current_user=owner, db=db)
    assert fc["status"] == "ready"
    assert len(fc["forecast"]) == 3

    an = get_or_scan_anomalies(rescan=True, current_user=owner, db=db)
    assert an["flagged_count"] >= 1

    retrain = retrain_business_categorizer(current_user=owner, db=db)
    assert retrain["metrics"]["business_personalized"] is True
