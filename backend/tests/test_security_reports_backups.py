from datetime import date, timedelta
import time
import pytest
from fastapi import HTTPException

from app.models import Business, Expense, User
from app.routers.auth import invite_team_member, login, register_business, update_business
from app.routers.backups import download_backup, trigger_manual_backup
from app.routers.parties import create_party, list_parties
from app.routers.reports import export_expense_excel, export_expense_pdf
from app.schemas import BusinessUpdate, PartyCreate, RegisterRequest, TeamInviteRequest
from app.security import require_owner
from app.services.gst_engine import build_expense_pnl_report, build_gst_report


def test_tenant_isolation_rbac_backups_and_benchmark(db):
    biz_a = register_business(
        RegisterRequest(
            full_name="Alice Owner",
            email="alice@bizA.in",
            password="Password@123",
            business_name="Alpha Goods",
            gstin="27AAACA1111A1Z5",
            address="Pune",
            state_code="27",
        ),
        db=db,
    )
    alice = db.query(User).filter(User.id == biz_a.user.id).first()

    biz_b = register_business(
        RegisterRequest(
            full_name="Bob Owner",
            email="bob@bizB.in",
            password="Password@123",
            business_name="Beta Goods",
            gstin="29AAACB2222B1Z5",
            address="Mysuru",
            state_code="29",
        ),
        db=db,
    )
    bob = db.query(User).filter(User.id == biz_b.user.id).first()

    # Alice creates a customer -> Bob must never see it
    create_party(PartyCreate(name="Secret Customer A", party_type="customer", state_code="27"), current_user=alice, db=db)
    bob_parties = list_parties(party_type=None, search=None, current_user=bob, db=db)
    assert all(p.name != "Secret Customer A" for p in bob_parties)

    # Alice invites an accountant -> RBAC prevents accountant from owner-only actions
    acc_out = invite_team_member(
        TeamInviteRequest(full_name="Accountant User", email="acc@bizA.in", password="Password@123", role="accountant"),
        owner=alice,
        db=db,
    )
    acc_user = db.query(User).filter(User.id == acc_out.id).first()
    with pytest.raises(HTTPException) as exc_info:
        require_owner(acc_user)
    assert exc_info.value.status_code == 403

    # Owner updates encrypted notes & triggers encrypted backup
    update_business(BusinessUpdate(tax_notes="Confidential CA note"), owner=alice, db=db)
    bk = trigger_manual_backup(owner=alice, db=db)
    dec = download_backup(backup_id=bk["id"], decrypt_json=True, owner=alice, db=db)
    assert b"Secret Customer A" in dec.body

    # Expense Excel & PDF exports
    today = date.today()
    assert len(export_expense_excel(year=today.year, month=None, current_user=alice, db=db).body) > 500
    assert export_expense_pdf(year=today.year, month=None, current_user=alice, db=db).body.startswith(b"%PDF")

    # Fast reports benchmark with 2,000 records (< 2s)
    alice_biz = db.query(Business).filter(Business.id == alice.business_id).first()
    bulk = [
        Expense(
            business_id=alice.business_id,
            supplier_name=f"Vendor {i % 20}",
            category="Raw Materials & Inventory",
            description="Benchmark supply item",
            expense_date=today - timedelta(days=i % 250),
            taxable_amount=1000.0,
            gst_rate=18.0,
            gst_paid=180.0,
            cgst_paid=90.0,
            sgst_paid=90.0,
            igst_paid=0.0,
            total_amount=1180.0,
            supply_type="intra_state",
            itc_eligible=True,
            payment_status="paid",
        )
        for i in range(2000)
    ]
    db.bulk_save_objects(bulk)
    db.commit()

    t0 = time.perf_counter()
    gst_fast = build_gst_report(db, alice_biz, today.year, None)
    pnl_fast = build_expense_pnl_report(db, alice_biz, today.year, None)
    elapsed = time.perf_counter() - t0
    assert gst_fast["summary"]["expense_count"] == 2000
    assert pnl_fast["pnl"]["expenses_excl_gst"] == 2_000_000.0
    assert elapsed < 2.0
