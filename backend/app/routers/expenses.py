from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..ml.anomaly import analyze_business_anomalies
from ..ml.categorizer import categorizer_service
from ..ml.ocr_engine import extract_text_from_bill, parse_bill_fields
from ..models import Business, Expense, User
from ..schemas import ExpenseCreate, ExpenseOut, StatusUpdate
from ..security import get_current_user
from ..services.gst_engine import compute_gst_split

router = APIRouter(prefix="/api/expenses", tags=["Purchases & Expenses"])


@router.get("", response_model=list[ExpenseOut])
def list_expenses(
    category: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    anomalies_only: bool = Query(default=False),
    search: str | None = Query(default=None),
    limit: int = Query(default=300, ge=1, le=2000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Expense).filter(Expense.business_id == current_user.business_id)
    if category:
        q = q.filter(Expense.category == category)
    if status_filter in ("paid", "pending"):
        q = q.filter(Expense.payment_status == status_filter)
    if anomalies_only:
        q = q.filter(Expense.is_anomaly_flagged.is_(True))
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Expense.supplier_name.ilike(like)) | (Expense.description.ilike(like)))
    return q.order_by(Expense.expense_date.desc(), Expense.id.desc()).limit(limit).all()


@router.post("/ocr-scan")
async def scan_bill_photo(
    file: UploadFile | None = File(default=None),
    raw_text_hint: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
):
    """Upload a bill photo (or paste receipt text) to run OCR + ML field & category extraction."""
    settings = get_settings()
    saved_rel_path: str | None = None
    saved_abs_path: Path | None = None

    if file and file.filename:
        ext = Path(file.filename).suffix.lower() or ".png"
        if ext not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
            raise HTTPException(status_code=400, detail="Supported image formats: PNG, JPG, JPEG, WEBP, BMP, TIFF.")
        biz_dir = settings.UPLOAD_DIR / f"biz_{current_user.business_id}"
        biz_dir.mkdir(parents=True, exist_ok=True)
        unique_name = f"bill_{uuid.uuid4().hex[:12]}{ext}"
        saved_abs_path = biz_dir / unique_name
        content = await file.read()
        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Bill image must be under 10 MB.")
        saved_abs_path.write_bytes(content)
        saved_rel_path = f"/uploads/biz_{current_user.business_id}/{unique_name}"

    raw_text, engine_mode = extract_text_from_bill(saved_abs_path, raw_text_override=raw_text_hint)
    parsed = parse_bill_fields(raw_text, business_id=current_user.business_id, engine_mode=engine_mode)
    parsed["bill_image_path"] = saved_rel_path
    return parsed


@router.post("", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()

    # Always run ML categorizer for confidence tracking & auto-fill if category wasn't explicitly chosen
    ml_pred = categorizer_service.predict(
        description=payload.description,
        supplier_name=payload.supplier_name,
        gst_rate=payload.gst_rate,
        business_id=biz.id,
    )
    chosen_category = payload.category.strip() if payload.category and payload.category.strip() else ml_pred["predicted_category"]

    pos_code = "99" if payload.supply_type == "inter_state" else biz.state_code
    split = compute_gst_split(
        taxable_amount=payload.taxable_amount,
        gst_rate=payload.gst_rate,
        seller_state_code=biz.state_code,
        place_of_supply_code=pos_code,
        explicit_gst_amount=payload.gst_paid,
    )

    expense = Expense(
        business_id=biz.id,
        supplier_id=payload.supplier_id,
        supplier_name=payload.supplier_name.strip(),
        supplier_gstin=payload.supplier_gstin,
        bill_number=payload.bill_number,
        category=chosen_category,
        description=payload.description.strip(),
        expense_date=payload.expense_date,
        due_date=payload.due_date,
        taxable_amount=round(payload.taxable_amount, 2),
        gst_rate=payload.gst_rate,
        gst_paid=split["total_tax"],
        cgst_paid=split["cgst"],
        sgst_paid=split["sgst"],
        igst_paid=split["igst"],
        total_amount=split["total_amount"],
        supply_type=payload.supply_type,
        itc_eligible=payload.itc_eligible,
        payment_status=payload.payment_status,
        bill_image_path=payload.bill_image_path,
        ocr_raw_text=payload.ocr_raw_text,
        ml_predicted_category=ml_pred["predicted_category"],
        ml_confidence=ml_pred["confidence"],
        notes=payload.notes,
        created_by=current_user.id,
    )
    db.add(expense)
    db.commit()

    # Re-evaluate anomalies across business ledger so new entry is checked immediately
    analyze_business_anomalies(db, biz.id, update_db=True)
    db.refresh(expense)
    return expense


@router.patch("/{expense_id}/status", response_model=ExpenseOut)
def update_expense_status(
    expense_id: int,
    payload: StatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exp = db.query(Expense).filter(Expense.id == expense_id, Expense.business_id == current_user.business_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense not found.")
    exp.payment_status = "paid" if payload.payment_status == "paid" else "pending"
    db.commit()
    db.refresh(exp)
    return exp


@router.patch("/{expense_id}/dismiss-anomaly", response_model=ExpenseOut)
def dismiss_anomaly(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exp = db.query(Expense).filter(Expense.id == expense_id, Expense.business_id == current_user.business_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense not found.")
    exp.is_anomaly_flagged = False
    exp.anomaly_reason = None
    db.commit()
    db.refresh(exp)
    return exp


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exp = db.query(Expense).filter(Expense.id == expense_id, Expense.business_id == current_user.business_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense not found.")
    db.delete(exp)
    db.commit()
