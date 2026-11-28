from datetime import date, timedelta
from io import BytesIO
import pytest
from fastapi import HTTPException
from openpyxl import load_workbook
from pydantic import ValidationError

from app.models import Business, Invoice, User
from app.routers.auth import get_reference_metadata, register_business
from app.routers.expenses import create_expense
from app.routers.invoices import (
    create_invoice,
    delete_invoice,
    download_invoice_pdf,
    list_invoices,
    update_invoice_status,
)
from app.routers.reports import export_gst_excel, export_gst_pdf, get_gst_report
from app.schemas import ExpenseCreate, InvoiceCreate, InvoiceItemCreate, RegisterRequest, StatusUpdate
from app.services.gst_engine import compute_gst_split


def test_gst_slabs_rounding_and_validation():
    # Invalid GST slab rejected
    with pytest.raises(ValidationError):
        InvoiceItemCreate(description="Invalid Tax", hsn_sac="9983", quantity=1, rate=100, gst_rate=15)

    # Odd-paisa intra-state split keeps cgst + sgst == total_tax
    split = compute_gst_split(taxable_amount=101.0, gst_rate=5.0, seller_state_code="27", place_of_supply_code="27")
    assert split["supply_type"] == "intra_state"
    assert split["total_tax"] == 5.05
    assert round(split["cgst"] + split["sgst"], 2) == 5.05

    # Inter-state 28% slab
    inter = compute_gst_split(taxable_amount=1000.0, gst_rate=28.0, seller_state_code="27", place_of_supply_code="07")
    assert inter["supply_type"] == "inter_state"
    assert inter["igst"] == 280.0 and inter["cgst"] == 0.0 and inter["sgst"] == 0.0


def test_intra_and_inter_state_invoices_gstr1_3b_and_exports(db):
    meta = get_reference_metadata()
    assert len(meta["states"]) == 36

    auth = register_business(
        RegisterRequest(
            full_name="GST Owner",
            email="gst_owner_v2@test.in",
            password="Password@123",
            business_name="Mumbai & Co Traders",
            gstin="27AABCU9603R1ZM",
            address="101 MG Road, Mumbai",
            state_code="27",
        ),
        db=db,
    )
    owner = db.query(User).filter(User.id == auth.user.id).first()

    # 1. Intra-state B2B invoice with discount (10% off 10000 = 9000 taxable, 18% GST = 1620 -> 810 CGST + 810 SGST)
    inv1 = create_invoice(
        InvoiceCreate(
            customer_name="Local & Sons Buyer",
            customer_gstin="27AAACA8821D1Z2",
            place_of_supply_code="27",
            invoice_date=date.today(),
            payment_status="paid",
            notes="Terms & Conditions <GST>",
            items=[
                InvoiceItemCreate(
                    description="Software & Cloud License", hsn_sac="998314", unit="YR",
                    quantity=2, rate=5000, discount_pct=10.0, gst_rate=18,
                )
            ],
        ),
        current_user=owner,
        db=db,
    )
    assert inv1.supply_type == "intra_state"
    assert inv1.subtotal == 9000.0
    assert inv1.cgst_amount == 810.0 and inv1.sgst_amount == 810.0 and inv1.igst_amount == 0.0
    assert inv1.total_amount == 10620.0

    # 2. Inter-state B2CL (> 2,50,000 unregistered) + overdue auto-detection
    inv_b2cl = create_invoice(
        InvoiceCreate(
            customer_name="Delhi Bulk Unregistered",
            customer_gstin=None,
            place_of_supply_code="07",
            invoice_date=date.today() - timedelta(days=20),
            due_date=date.today() - timedelta(days=5),
            payment_status="pending",
            items=[
                InvoiceItemCreate(description="Industrial Hardware", hsn_sac="8471", unit="PCS", quantity=1, rate=300000, gst_rate=18)
            ],
        ),
        current_user=owner,
        db=db,
    )
    assert inv_b2cl.supply_type == "inter_state"
    assert inv_b2cl.igst_amount == 54000.0
    assert inv_b2cl.payment_status == "overdue"

    # 3. B2CS (small unregistered) + collision-proof auto-numbering after deleting an earlier invoice
    inv_temp_a = create_invoice(
        InvoiceCreate(
            customer_name="Walk-in Temp A",
            place_of_supply_code="27",
            invoice_date=date.today(),
            items=[InvoiceItemCreate(description="Temp Pack", hsn_sac="4820", quantity=1, rate=100, gst_rate=12)],
        ),
        current_user=owner,
        db=db,
    )
    inv_temp_b = create_invoice(
        InvoiceCreate(
            customer_name="Walk-in Temp B",
            place_of_supply_code="27",
            invoice_date=date.today(),
            items=[InvoiceItemCreate(description="Stationery Pack", hsn_sac="4820", quantity=1, rate=500, gst_rate=12)],
        ),
        current_user=owner,
        db=db,
    )
    delete_invoice(inv_temp_a.id, current_user=owner, db=db)

    inv_b2cs = create_invoice(
        InvoiceCreate(
            customer_name="Walk-in Buyer 2",
            place_of_supply_code="27",
            invoice_date=date.today(),
            items=[InvoiceItemCreate(description="Stationery Pack", hsn_sac="4820", quantity=1, rate=500, gst_rate=12)],
        ),
        current_user=owner,
        db=db,
    )
    assert inv_b2cs.invoice_number != inv_temp_b.invoice_number
    delete_invoice(inv_temp_b.id, current_user=owner, db=db)

    # Toggle status & reject duplicate manual invoice number
    updated = update_invoice_status(inv_b2cs.id, StatusUpdate(payment_status="paid"), current_user=owner, db=db)
    assert updated.payment_status == "paid"
    with pytest.raises(HTTPException) as dup_exc:
        create_invoice(
            InvoiceCreate(
                invoice_number=inv1.invoice_number,
                customer_name="Dup",
                invoice_date=date.today(),
                items=[InvoiceItemCreate(description="X", hsn_sac="8471", quantity=1, rate=100, gst_rate=18)],
            ),
            current_user=owner,
            db=db,
        )
    assert dup_exc.value.status_code == 400

    assert len(list_invoices(status_filter="overdue", search=None, limit=50, current_user=owner, db=db)) == 1

    # 4. Record ITC-eligible & ineligible expenses
    create_expense(
        ExpenseCreate(
            supplier_name="AWS Cloud",
            description="Amazon Web Services cloud server",
            expense_date=date.today(),
            taxable_amount=5000,
            gst_rate=18,
            supply_type="intra_state",
            itc_eligible=True,
        ),
        current_user=owner,
        db=db,
    )
    create_expense(
        ExpenseCreate(
            supplier_name="Cafe Lunch",
            description="Team lunch restaurant meal",
            expense_date=date.today(),
            taxable_amount=2000,
            gst_rate=5,
            itc_eligible=False,
        ),
        current_user=owner,
        db=db,
    )

    # 5. GSTR-1 & GSTR-3B verification
    today = date.today()
    gst_rep = get_gst_report(year=today.year, month=None, current_user=owner, db=db)
    assert len(gst_rep["gstr1"]["table_4_b2b"]) == 1
    assert len(gst_rep["gstr1"]["table_5_b2cl"]) == 1
    assert len(gst_rep["gstr1"]["table_7_b2cs"]) == 1
    assert len(gst_rep["gstr1"]["table_12_hsn"]) == 3
    assert gst_rep["summary"]["total_input_itc"] == 900.0
    assert gst_rep["summary"]["ineligible_itc"] == 100.0

    # 6. Verify PDF & Excel integrity (including XML-escaped '&' and '<')
    pdf_inv = download_invoice_pdf(invoice_id=inv1.id, current_user=owner, db=db)
    assert pdf_inv.body.startswith(b"%PDF")

    pdf_gst = export_gst_pdf(year=today.year, month=None, current_user=owner, db=db)
    assert pdf_gst.body.startswith(b"%PDF")

    xlsx_gst = export_gst_excel(year=today.year, month=None, current_user=owner, db=db)
    wb = load_workbook(BytesIO(xlsx_gst.body))
    assert set(["GST Summary", "GSTR-1 B2B", "GSTR-1 B2CS", "GSTR-1 HSN Summary", "GSTR-3B Working"]).issubset(wb.sheetnames)
    assert wb["GSTR-1 B2B"].max_row == 2
