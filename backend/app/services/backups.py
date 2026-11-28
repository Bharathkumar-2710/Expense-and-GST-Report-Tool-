"""Encrypted daily backup manager with retention cleanup."""

from datetime import datetime, timedelta, timezone
import gzip
import json
from pathlib import Path

from sqlalchemy.orm import Session, selectinload

from ..config import get_settings
from ..models import BackupLog, Business, Expense, Invoice, Party, Product
from ..security import decrypt_bytes, encrypt_bytes


def create_business_backup(db: Session, business_id: int, backup_type: str = "manual") -> BackupLog:
    settings = get_settings()
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise ValueError("Business not found.")

    parties = db.query(Party).filter(Party.business_id == business_id).all()
    products = db.query(Product).filter(Product.business_id == business_id).all()
    invoices = (
        db.query(Invoice)
        .options(selectinload(Invoice.items))
        .filter(Invoice.business_id == business_id)
        .all()
    )
    expenses = db.query(Expense).filter(Expense.business_id == business_id).all()

    snapshot = {
        "schema_version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "business": {
            "id": biz.id,
            "name": biz.name,
            "gstin": biz.gstin,
            "state": biz.state,
            "state_code": biz.state_code,
            "address": biz.address,
        },
        "parties": [
            {
                "id": p.id, "name": p.name, "party_type": p.party_type, "gstin": p.gstin,
                "phone": p.phone, "email": p.email, "state_code": p.state_code,
            }
            for p in parties
        ],
        "products": [
            {
                "id": pr.id, "name": pr.name, "item_type": pr.item_type, "hsn_sac": pr.hsn_sac,
                "unit": pr.unit, "price": pr.price, "gst_rate": pr.gst_rate,
            }
            for pr in products
        ],
        "invoices": [
            {
                "id": inv.id, "invoice_number": inv.invoice_number, "invoice_date": inv.invoice_date.isoformat(),
                "customer_name": inv.customer_name, "customer_gstin": inv.customer_gstin,
                "subtotal": inv.subtotal, "total_tax": inv.total_tax, "total_amount": inv.total_amount,
                "payment_status": inv.payment_status,
                "items": [
                    {
                        "description": it.description, "hsn_sac": it.hsn_sac, "quantity": it.quantity,
                        "rate": it.rate, "gst_rate": it.gst_rate, "line_total": it.line_total,
                    }
                    for it in inv.items
                ],
            }
            for inv in invoices
        ],
        "expenses": [
            {
                "id": e.id, "expense_date": e.expense_date.isoformat(), "supplier_name": e.supplier_name,
                "supplier_gstin": e.supplier_gstin, "category": e.category, "description": e.description,
                "taxable_amount": e.taxable_amount, "gst_paid": e.gst_paid, "total_amount": e.total_amount,
                "payment_status": e.payment_status,
            }
            for e in expenses
        ],
    }

    compressed = gzip.compress(json.dumps(snapshot, indent=2).encode("utf-8"))
    encrypted_payload = encrypt_bytes(compressed)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"biz_{business_id}_{stamp}.vpbackup.enc"
    out_path = settings.BACKUP_DIR / filename
    out_path.write_bytes(encrypted_payload)

    log = BackupLog(
        business_id=business_id,
        filename=filename,
        file_size_bytes=len(encrypted_payload),
        encrypted=True,
        backup_type=backup_type,
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    cleanup_old_backups(db)
    return log


def run_daily_backup_for_all_businesses(db: Session) -> int:
    """Create one automatic encrypted backup per business if none exists in the last 20 hours."""
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=20)
    businesses = db.query(Business).all()
    created = 0
    for biz in businesses:
        recent = (
            db.query(BackupLog)
            .filter(
                BackupLog.business_id == biz.id,
                BackupLog.backup_type == "auto",
                BackupLog.created_at >= cutoff,
            )
            .first()
        )
        if not recent:
            create_business_backup(db, biz.id, backup_type="auto")
            created += 1
    return created


def cleanup_old_backups(db: Session) -> int:
    settings = get_settings()
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=settings.BACKUP_RETENTION_DAYS)
    old_logs = db.query(BackupLog).filter(BackupLog.created_at < cutoff).all()
    removed = 0
    for log in old_logs:
        file_path = settings.BACKUP_DIR / log.filename
        if file_path.exists():
            file_path.unlink(missing_ok=True)
        db.delete(log)
        removed += 1
    if removed:
        db.commit()
    return removed


def read_backup_bytes(filename: str, decrypt: bool = False) -> bytes:
    settings = get_settings()
    path: Path = settings.BACKUP_DIR / filename
    if not path.exists():
        raise FileNotFoundError("Backup file not found on disk.")
    raw = path.read_bytes()
    if decrypt:
        return gzip.decompress(decrypt_bytes(raw))
    return raw
