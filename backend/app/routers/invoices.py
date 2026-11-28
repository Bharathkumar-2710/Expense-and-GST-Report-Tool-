from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session, selectinload

from ..constants import STATE_BY_CODE
from ..database import get_db
from ..models import Business, Invoice, InvoiceItem, Party, User
from ..schemas import InvoiceCreate, InvoiceOut, StatusUpdate
from ..security import get_current_user
from ..services.gst_engine import calculate_invoice_totals
from ..services.reports import generate_invoice_pdf

router = APIRouter(prefix="/api/invoices", tags=["Sales Invoices"])


@router.get("", response_model=list[InvoiceOut])
def list_invoices(
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Invoice)
        .options(selectinload(Invoice.items))
        .filter(Invoice.business_id == current_user.business_id)
    )
    if status_filter in ("paid", "pending", "overdue"):
        q = q.filter(Invoice.payment_status == status_filter)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Invoice.invoice_number.ilike(like)) | (Invoice.customer_name.ilike(like)))
    return q.order_by(Invoice.invoice_date.desc(), Invoice.id.desc()).limit(limit).all()


@router.post("", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: InvoiceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()

    customer_name = payload.customer_name
    customer_gstin = payload.customer_gstin
    pos_code = payload.place_of_supply_code

    if payload.customer_id:
        party = (
            db.query(Party)
            .filter(Party.id == payload.customer_id, Party.business_id == biz.id)
            .first()
        )
        if not party:
            raise HTTPException(status_code=404, detail="Selected customer not found.")
        customer_name = customer_name or party.name
        customer_gstin = customer_gstin or party.gstin
        pos_code = pos_code or party.state_code

    if not customer_name:
        raise HTTPException(status_code=400, detail="Customer name or customer_id is required.")
    if not pos_code:
        pos_code = biz.state_code

    inv_num = payload.invoice_number
    if not inv_num:
        seq = 1001 + db.query(Invoice).filter(Invoice.business_id == biz.id).count()
        while True:
            candidate = f"{biz.invoice_prefix}-{payload.invoice_date.year}-{seq}"
            if not db.query(Invoice.id).filter(Invoice.business_id == biz.id, Invoice.invoice_number == candidate).first():
                inv_num = candidate
                break
            seq += 1

    existing = (
        db.query(Invoice)
        .filter(Invoice.business_id == biz.id, Invoice.invoice_number == inv_num)
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail=f"Invoice number '{inv_num}' already exists.")

    calc = calculate_invoice_totals(
        [item.model_dump() for item in payload.items],
        seller_state_code=biz.state_code,
        pos_code=pos_code,
    )

    eff_status = payload.payment_status
    if eff_status == "pending" and payload.due_date and payload.due_date < date.today():
        eff_status = "overdue"

    invoice = Invoice(
        business_id=biz.id,
        customer_id=payload.customer_id,
        customer_name=customer_name.strip(),
        customer_gstin=customer_gstin,
        place_of_supply_state=STATE_BY_CODE[pos_code],
        place_of_supply_code=pos_code,
        invoice_number=inv_num,
        invoice_date=payload.invoice_date,
        due_date=payload.due_date,
        supply_type=calc["supply_type"],
        subtotal=calc["subtotal"],
        cgst_amount=calc["cgst_amount"],
        sgst_amount=calc["sgst_amount"],
        igst_amount=calc["igst_amount"],
        total_tax=calc["total_tax"],
        total_amount=calc["total_amount"],
        payment_status=eff_status,
        notes=payload.notes,
        created_by=current_user.id,
    )
    for it in calc["items"]:
        invoice.items.append(InvoiceItem(**it))

    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


@router.patch("/{invoice_id}/status", response_model=InvoiceOut)
def update_invoice_status(
    invoice_id: int,
    payload: StatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = (
        db.query(Invoice)
        .options(selectinload(Invoice.items))
        .filter(Invoice.id == invoice_id, Invoice.business_id == current_user.business_id)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    inv.payment_status = payload.payment_status
    db.commit()
    db.refresh(inv)
    return inv


@router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice(
    invoice_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.business_id == current_user.business_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    db.delete(inv)
    db.commit()


@router.get("/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = (
        db.query(Invoice)
        .options(selectinload(Invoice.items))
        .filter(Invoice.id == invoice_id, Invoice.business_id == current_user.business_id)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()
    pdf_bytes = generate_invoice_pdf(inv, biz)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv.invoice_number}.pdf"'},
    )
