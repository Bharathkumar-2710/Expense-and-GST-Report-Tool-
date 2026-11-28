from datetime import date, timedelta

from app.models import User
from app.routers.auth import register_business
from app.routers.expenses import create_expense
from app.routers.invoices import create_invoice
from app.routers.parties import create_party, delete_party, list_parties, update_party
from app.routers.products import create_product, delete_product, list_products, update_product
from app.routers.reports import get_dashboard_summary
from app.schemas import (
    ExpenseCreate,
    InvoiceCreate,
    InvoiceItemCreate,
    PartyCreate,
    PartyUpdate,
    ProductCreate,
    ProductUpdate,
    RegisterRequest,
)


def test_parties_products_crud_and_dashboard_kpis(db):
    auth = register_business(
        RegisterRequest(
            full_name="Dash Owner",
            email="dash_owner@test.in",
            password="Password@123",
            business_name="Dash Enterprise",
            gstin="24AAACD1234D1Z5",
            address="Surat",
            state_code="24",
        ),
        db=db,
    )
    owner = db.query(User).filter(User.id == auth.user.id).first()

    # Parties CRUD
    c1 = create_party(
        PartyCreate(name="Gujarat Retail", party_type="customer", gstin="24AAACG1111G1Z5", state_code="24"),
        current_user=owner,
        db=db,
    )
    s1 = create_party(
        PartyCreate(name="Metro Logistics", party_type="supplier", state_code="27"),
        current_user=owner,
        db=db,
    )
    assert len(list_parties(party_type="customer", search=None, current_user=owner, db=db)) == 1
    assert len(list_parties(party_type=None, search="Metro", current_user=owner, db=db)) == 1

    c1_upd = update_party(c1.id, PartyUpdate(phone="9898012345"), current_user=owner, db=db)
    assert c1_upd.phone == "9898012345"

    # Products CRUD
    p1 = create_product(
        ProductCreate(name="Accounting Suite", item_type="service", hsn_sac="998314", unit="YR", price=15000, gst_rate=18),
        current_user=owner,
        db=db,
    )
    p2 = create_product(
        ProductCreate(name="Temp Item", item_type="goods", hsn_sac="4820", unit="PCS", price=200, gst_rate=12),
        current_user=owner,
        db=db,
    )
    assert len(list_products(search="Accounting", current_user=owner, db=db)) == 1
    p1_upd = update_product(p1.id, ProductUpdate(price=16000), current_user=owner, db=db)
    assert p1_upd.price == 16000.0
    delete_product(p2.id, current_user=owner, db=db)
    assert len(list_products(search=None, current_user=owner, db=db)) == 1

    # Invoice + Expense for Dashboard KPIs & Reminders
    today = date.today()
    create_invoice(
        InvoiceCreate(
            customer_id=c1.id,
            invoice_date=today,
            due_date=today + timedelta(days=10),
            payment_status="pending",
            items=[InvoiceItemCreate(product_id=p1.id, description=p1.name, hsn_sac=p1.hsn_sac, quantity=1, rate=16000, gst_rate=18)],
        ),
        current_user=owner,
        db=db,
    )
    create_expense(
        ExpenseCreate(
            supplier_id=s1.id,
            supplier_name=s1.name,
            description="Freight consignment",
            expense_date=today,
            taxable_amount=4000,
            gst_rate=18,
            payment_status="pending",
        ),
        current_user=owner,
        db=db,
    )

    dash = get_dashboard_summary(year=today.year, month=today.month, current_user=owner, db=db)
    assert dash["kpis"]["total_sales"] == 18880.0
    assert dash["kpis"]["total_expenses"] == 4720.0
    assert dash["kpis"]["net_profit"] == 12000.0
    assert dash["kpis"]["net_gst_payable"] == 2160.0
    assert len(dash["reminders"]["receivables"]) == 1
    assert len(dash["reminders"]["payables"]) == 1

    delete_party(s1.id, current_user=owner, db=db)
