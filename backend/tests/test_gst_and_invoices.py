from datetime import date

from app.models import Business, User
from app.routers.auth import get_reference_metadata, register_business
from app.routers.expenses import create_expense
from app.routers.invoices import create_invoice, download_invoice_pdf
from app.routers.reports import export_gst_excel, export_gst_pdf, get_gst_report
from app.schemas import ExpenseCreate, InvoiceCreate, InvoiceItemCreate, RegisterRequest


def test_intra_and_inter_state_gst_invoices_and_gstr_reports(db):
    meta = get_reference_metadata()
    assert len(meta["states"]) == 36

    auth = register_business(
        RegisterRequest(
            full_name="GST Owner",
            email="gst_owner@test.in",
            password="Password@123",
            business_name="Mumbai Traders",
            gstin="27AABCU9603R1ZM",
            address="101 MG Road, Mumbai",
            state_code="27",
        ),
        db=db,
    )
    owner = db.query(User).filter(User.id == auth.user.id).first()

    # 1. Intra-state invoice (Maharashtra -> Maharashtra: CGST + SGST)
    inv1 = create_invoice(
        InvoiceCreate(
            customer_name="Local Buyer",
            customer_gstin="27AAACA8821D1Z2",
            place_of_supply_code="27",
            invoice_date=date.today(),
            payment_status="paid",
            items=[
                InvoiceItemCreate(description="Software License", hsn_sac="998314", unit="YR", quantity=2, rate=5000, gst_rate=18)
            ],
        ),
        current_user=owner,
        db=db,
    )
    assert inv1.supply_type == "intra_state"
    assert inv1.subtotal == 10000.0
    assert inv1.cgst_amount == 900.0
    assert inv1.sgst_amount == 900.0
    assert inv1.igst_amount == 0.0
    assert inv1.total_amount == 11800.0

    # 2. Inter-state invoice (Maharashtra -> Karnataka: IGST only)
    inv2 = create_invoice(
        InvoiceCreate(
            customer_name="Bangalore Client",
            customer_gstin="29AABCK4420M1Z9",
            place_of_supply_code="29",
            invoice_date=date.today(),
            payment_status="pending",
            items=[
                InvoiceItemCreate(description="POS Printer", hsn_sac="8471", unit="PCS", quantity=1, rate=10000, gst_rate=18)
            ],
        ),
        current_user=owner,
        db=db,
    )
    assert inv2.supply_type == "inter_state"
    assert inv2.cgst_amount == 0.0 and inv2.sgst_amount == 0.0 and inv2.igst_amount == 1800.0

    # 3. Record purchase expense with ITC
    exp = create_expense(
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
    assert exp.gst_paid == 900.0

    # 4. GSTR-1 / GSTR-3B reconciliation + PDF & Excel exports
    today = date.today()
    gst_rep = get_gst_report(year=today.year, month=today.month, current_user=owner, db=db)
    assert gst_rep["summary"]["total_output_gst"] == 3600.0
    assert gst_rep["summary"]["total_input_itc"] == 900.0
    assert gst_rep["summary"]["net_gst_payable"] == 2700.0
    assert len(gst_rep["gstr1"]["table_4_b2b"]) == 2

    pdf_inv = download_invoice_pdf(invoice_id=inv1.id, current_user=owner, db=db)
    assert pdf_inv.body.startswith(b"%PDF")

    xlsx_gst = export_gst_excel(year=today.year, month=today.month, current_user=owner, db=db)
    assert len(xlsx_gst.body) > 500

    pdf_gst = export_gst_pdf(year=today.year, month=today.month, current_user=owner, db=db)
    assert pdf_gst.body.startswith(b"%PDF")
