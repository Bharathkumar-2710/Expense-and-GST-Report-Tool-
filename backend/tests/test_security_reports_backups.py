from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import time
import pytest
from fastapi import HTTPException
from openpyxl import load_workbook
from pydantic import ValidationError

from app.models import BackupLog, Business, Expense, User
from app.routers.auth import (
    invite_team_member,
    list_team,
    login,
    register_business,
    toggle_team_member,
    update_business,
)
from app.routers.backups import download_backup, list_backups, trigger_manual_backup
from app.routers.parties import create_party, delete_party, list_parties
from app.routers.reports import export_expense_excel, export_expense_pdf
from app.schemas import BusinessUpdate, LoginRequest, PartyCreate, RegisterRequest, TeamInviteRequest
from app.security import decode_access_token, decrypt_text, encrypt_text, require_owner
from app.services.backups import cleanup_old_backups, run_daily_backup_for_all_businesses
from app.services.gst_engine import build_expense_pnl_report, build_gst_report


def test_validation_encryption_auth_and_rbac_edge_cases(db):
    # Invalid GSTIN rejected
    with pytest.raises(ValidationError):
        RegisterRequest(
            full_name="Bad GST",
            email="badgst@test.in",
            password="Password@123",
            business_name="Bad Co",
            gstin="INVALID123",
            address="Delhi",
            state_code="07",
        )

    # Fernet text encryption round-trip
    cipher = encrypt_text("Sensitive PAN/TAN Note")
    assert cipher != "Sensitive PAN/TAN Note"
    assert decrypt_text(cipher) == "Sensitive PAN/TAN Note"

    # Invalid JWT rejected
    with pytest.raises(HTTPException) as jwt_exc:
        decode_access_token("not-a-valid-jwt")
    assert jwt_exc.value.status_code == 401

    biz_a = register_business(
        RegisterRequest(
            full_name="Alice Owner",
            email="alice_v2@bizA.in",
            password="Password@123",
            business_name="Alpha Goods",
            gstin="27AAACA1111A1Z5",
            address="Pune",
            state_code="27",
        ),
        db=db,
    )
    alice = db.query(User).filter(User.id == biz_a.user.id).first()

    # Duplicate email rejected
    with pytest.raises(HTTPException) as dup_email:
        register_business(
            RegisterRequest(
                full_name="Alice 2",
                email="alice_v2@bizA.in",
                password="Password@123",
                business_name="Alpha 2",
                gstin="27AAACA1111A1Z5",
                address="Pune",
                state_code="27",
            ),
            db=db,
        )
    assert dup_email.value.status_code == 400

    # Wrong password rejected
    with pytest.raises(HTTPException) as bad_pw:
        login(LoginRequest(email="alice_v2@bizA.in", password="WrongPassword"), db=db)
    assert bad_pw.value.status_code == 401

    # Business B isolation
    biz_b = register_business(
        RegisterRequest(
            full_name="Bob Owner",
            email="bob_v2@bizB.in",
            password="Password@123",
            business_name="Beta Goods",
            gstin="29AAACB2222B1Z5",
            address="Mysuru",
            state_code="29",
        ),
        db=db,
    )
    bob = db.query(User).filter(User.id == biz_b.user.id).first()

    secret_party = create_party(
        PartyCreate(name="Secret Customer A", party_type="customer", state_code="27"),
        current_user=alice,
        db=db,
    )
    assert all(p.name != "Secret Customer A" for p in list_parties(party_type=None, search=None, current_user=bob, db=db))
    with pytest.raises(HTTPException) as cross_del:
        delete_party(secret_party.id, current_user=bob, db=db)
    assert cross_del.value.status_code == 404

    # Invite accountant, verify RBAC & team deactivation
    acc_out = invite_team_member(
        TeamInviteRequest(full_name="Accountant User", email="acc_v2@bizA.in", password="Password@123", role="accountant"),
        owner=alice,
        db=db,
    )
    assert len(list_team(current_user=alice, db=db)) == 2

    acc_user = db.query(User).filter(User.id == acc_out.id).first()
    with pytest.raises(HTTPException) as rbac_exc:
        require_owner(acc_user)
    assert rbac_exc.value.status_code == 403

    # Owner cannot deactivate self
    with pytest.raises(HTTPException) as self_deact:
        toggle_team_member(alice.id, owner=alice, db=db)
    assert self_deact.value.status_code == 400

    # Deactivate accountant -> login blocked (403)
    toggle_team_member(acc_user.id, owner=alice, db=db)
    with pytest.raises(HTTPException) as disabled_login:
        login(LoginRequest(email="acc_v2@bizA.in", password="Password@123"), db=db)
    assert disabled_login.value.status_code == 403

    # Encrypted business tax notes stored encrypted in DB
    update_business(BusinessUpdate(tax_notes="Confidential CA note"), owner=alice, db=db)
    alice_biz = db.query(Business).filter(Business.id == alice.business_id).first()
    assert alice_biz.encrypted_tax_notes != "Confidential CA note"

    # Manual backup + download encrypted & decrypted + cross-tenant blocked
    bk = trigger_manual_backup(owner=alice, db=db)
    assert len(list_backups(owner=alice, db=db)) >= 1
    enc_res = download_backup(backup_id=bk["id"], decrypt_json=False, owner=alice, db=db)
    assert enc_res.body != b"" and b"Secret Customer A" not in enc_res.body
    dec_res = download_backup(backup_id=bk["id"], decrypt_json=True, owner=alice, db=db)
    assert b"Secret Customer A" in dec_res.body

    with pytest.raises(HTTPException) as cross_bk:
        download_backup(backup_id=bk["id"], decrypt_json=False, owner=bob, db=db)
    assert cross_bk.value.status_code == 404

    # Auto daily backup idempotency & retention cleanup
    created_first = run_daily_backup_for_all_businesses(db)
    assert created_first >= 1
    created_second = run_daily_backup_for_all_businesses(db)
    assert created_second == 0

    old_log = db.query(BackupLog).filter(BackupLog.id == bk["id"]).first()
    old_log.created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=30)
    db.commit()
    assert cleanup_old_backups(db) >= 1

    # Expense Excel & PDF verification
    today = date.today()
    exp_xlsx = export_expense_excel(year=today.year, month=None, current_user=alice, db=db)
    wb = load_workbook(BytesIO(exp_xlsx.body))
    assert set(["P&L Summary", "By Category", "Expense Register"]).issubset(wb.sheetnames)
    assert export_expense_pdf(year=today.year, month=None, current_user=alice, db=db).body.startswith(b"%PDF")

    # Performance benchmark with 2,000 entries (< 2.0s)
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
