"""Rich Indian SME demo data seeder (8 months of sales, expenses, parties, products, and ML edge cases)."""

from datetime import date, timedelta
import random

from sqlalchemy.orm import Session

from ..ml.anomaly import analyze_business_anomalies
from ..ml.categorizer import categorizer_service
from ..models import Business, Expense, Invoice, InvoiceItem, Party, Product, User
from ..security import encrypt_text, hash_password
from .gst_engine import calculate_invoice_totals, compute_gst_split


def seed_demo_workspace(db: Session) -> Business | None:
    """Seed one realistic SME demo business if database is empty."""
    existing = db.query(Business).first()
    if existing:
        return None

    biz = Business(
        name="Sharma Tech & Traders Pvt Ltd",
        gstin="27AABCS1429B1Z5",
        encrypted_tax_notes=encrypt_text("Regular Scheme Monthly GSTR-1 & GSTR-3B Filer - CA: Mehta & Co."),
        address="402, Trade Tower, Andheri East, Mumbai - 400069",
        state="Maharashtra",
        state_code="27",
        phone="+91 98204 55120",
        email="accounts@sharmatech.in",
        invoice_prefix="STT",
    )
    db.add(biz)
    db.flush()

    owner = User(
        business_id=biz.id,
        full_name="Rajesh Sharma",
        email="owner@sharmatech.in",
        password_hash=hash_password("Demo@1234"),
        role="owner",
    )
    accountant = User(
        business_id=biz.id,
        full_name="Priya Nair (CA)",
        email="ca@sharmatech.in",
        password_hash=hash_password("Demo@1234"),
        role="accountant",
    )
    db.add_all([owner, accountant])
    db.flush()

    parties = [
        Party(
            business_id=biz.id, name="Apex Retail Solutions LLP", party_type="customer",
            gstin="27AAACA8821D1Z2", phone="9819011223", email="billing@apexretail.in",
            address="Lower Parel, Mumbai", state="Maharashtra", state_code="27",
        ),
        Party(
            business_id=biz.id, name="Kaveri Digital Systems Pvt Ltd", party_type="customer",
            gstin="29AABCK4420M1Z9", phone="9845099881", email="ap@kaverisys.in",
            address="Indiranagar, Bengaluru", state="Karnataka", state_code="29",
        ),
        Party(
            business_id=biz.id, name="Deshmukh Enterprises", party_type="customer",
            gstin=None, phone="9822044556", email="deshmukh@gmail.com",
            address="Kothrud, Pune", state="Maharashtra", state_code="27",
        ),
        Party(
            business_id=biz.id, name="Jindal Industrial Distributors", party_type="supplier",
            gstin="27AAACJ1102K1Z4", phone="9769011220", email="sales@jindaldist.in",
            address="Bhiwandi, Thane", state="Maharashtra", state_code="27",
        ),
        Party(
            business_id=biz.id, name="CloudScale India Services", party_type="supplier",
            gstin="29AAACC7732P1Z8", phone="8041223344", email="billing@cloudscale.in",
            address="HSR Layout, Bengaluru", state="Karnataka", state_code="29",
        ),
    ]
    db.add_all(parties)
    db.flush()

    products = [
        Product(
            business_id=biz.id, name="GST Billing & Inventory Suite License", item_type="service",
            hsn_sac="998314", unit="YR", price=18500.0, gst_rate=18.0,
            description="Annual SaaS license & support",
        ),
        Product(
            business_id=biz.id, name="Barcode Thermal POS Printer", item_type="goods",
            hsn_sac="8471", unit="PCS", price=6200.0, gst_rate=18.0,
            description="USB + Bluetooth 80mm thermal receipt printer",
        ),
        Product(
            business_id=biz.id, name="Corrugated Packaging Boxes (Pack of 50)", item_type="goods",
            hsn_sac="4820", unit="BOX", price=1450.0, gst_rate=12.0,
            description="3-ply kraft shipping cartons",
        ),
        Product(
            business_id=biz.id, name="IT Support & AMC Retainer", item_type="service",
            hsn_sac="998311", unit="MON", price=12000.0, gst_rate=18.0,
            description="Monthly IT infrastructure maintenance",
        ),
    ]
    db.add_all(products)
    db.flush()

    today = date.today()
    rng = random.Random(42)

    # Create 8 months of realistic invoices
    inv_seq = 1001
    for m_back in range(7, -1, -1):
        month_anchor = (today.replace(day=15) - timedelta(days=30 * m_back))
        for j in range(3):
            cust = parties[j % 3]
            inv_date = month_anchor.replace(day=min(26, 4 + j * 8))
            if inv_date > today:
                inv_date = today - timedelta(days=j + 1)

            p1 = products[(m_back + j) % len(products)]
            p2 = products[(m_back + j + 1) % len(products)]
            items_payload = [
                {
                    "product_id": p1.id, "description": p1.name, "hsn_sac": p1.hsn_sac,
                    "unit": p1.unit, "quantity": float(rng.randint(2, 6)), "rate": p1.price,
                    "discount_pct": 0.0, "gst_rate": p1.gst_rate,
                },
                {
                    "product_id": p2.id, "description": p2.name, "hsn_sac": p2.hsn_sac,
                    "unit": p2.unit, "quantity": float(rng.randint(1, 4)), "rate": p2.price,
                    "discount_pct": 5.0 if j == 0 else 0.0, "gst_rate": p2.gst_rate,
                },
            ]
            calc = calculate_invoice_totals(items_payload, biz.state_code, cust.state_code)
            due = inv_date + timedelta(days=15)
            if m_back == 0 and j == 2:
                status = "pending"
            elif m_back == 1 and j == 1:
                status = "overdue"
            else:
                status = "paid"

            inv = Invoice(
                business_id=biz.id,
                customer_id=cust.id,
                customer_name=cust.name,
                customer_gstin=cust.gstin,
                place_of_supply_state=cust.state,
                place_of_supply_code=cust.state_code,
                invoice_number=f"{biz.invoice_prefix}-{inv_date.year}-{inv_seq}",
                invoice_date=inv_date,
                due_date=due,
                supply_type=calc["supply_type"],
                subtotal=calc["subtotal"],
                cgst_amount=calc["cgst_amount"],
                sgst_amount=calc["sgst_amount"],
                igst_amount=calc["igst_amount"],
                total_tax=calc["total_tax"],
                total_amount=calc["total_amount"],
                payment_status=status,
                notes="Thank you for your business!",
                created_by=owner.id,
            )
            for it in calc["items"]:
                inv.items.append(InvoiceItem(**it))
            db.add(inv)
            inv_seq += 1

    # Create 8 months of realistic expenses + ML categorizer predictions
    monthly_templates = [
        ("Andheri Commercial Estates", "27AABCA9021L1Z1", "Rent & Facilities", "Monthly office & warehouse rent lease", 24000.0, 18.0, "intra_state"),
        ("Airtel Business Fiber", "27AAACA3311M1Z7", "Utilities & Internet", "Airtel fiber broadband internet and landline bill", 2499.0, 18.0, "intra_state"),
        ("CloudScale India Services", "29AAACC7732P1Z8", "Software & Cloud Subscriptions", "AWS cloud hosting server and SaaS backup", 5800.0, 18.0, "inter_state"),
        ("Jindal Industrial Distributors", "27AAACJ1102K1Z4", "Raw Materials & Inventory", "Corrugated packaging cartons & stock inventory", 14500.0, 12.0, "intra_state"),
        ("IndianOil Fuel Station", None, "Travel & Fuel", "Petrol diesel fuel bill for delivery van", 3600.0, 0.0, "intra_state"),
        ("BlueDart Express Courier", "27AAACB1234R1Z9", "Logistics & Freight", "BlueDart parcel shipping and freight charges", 4200.0, 18.0, "intra_state"),
        ("Mehta & Associates CA", "27AAAFM5678H1Z3", "Professional & Legal Fees", "Monthly GST reconciliation & CA retainer fee", 5000.0, 18.0, "intra_state"),
    ]

    for m_back in range(7, -1, -1):
        month_anchor = (today.replace(day=10) - timedelta(days=30 * m_back))
        for idx, (sup, gstin, cat, desc, base_amt, rate, stype) in enumerate(monthly_templates):
            exp_date = month_anchor.replace(day=min(27, 2 + idx * 3))
            if exp_date > today:
                exp_date = today - timedelta(days=idx + 1)

            # Slight realistic month-over-month variation + gentle growth
            factor = (1.0 + 0.025 * (7 - m_back)) * rng.uniform(0.92, 1.09)
            taxable = round(base_amt * factor, 2) if cat != "Rent & Facilities" else base_amt
            pos_code = "29" if stype == "inter_state" else "27"
            split = compute_gst_split(taxable, rate, biz.state_code, pos_code)
            pred = categorizer_service.predict(desc, sup, rate, biz.id)

            db.add(
                Expense(
                    business_id=biz.id,
                    supplier_name=sup,
                    supplier_gstin=gstin,
                    bill_number=f"BILL-{exp_date.strftime('%y%m')}-{idx + 1}",
                    category=cat,
                    description=desc,
                    expense_date=exp_date,
                    taxable_amount=taxable,
                    gst_rate=rate,
                    gst_paid=split["total_tax"],
                    cgst_paid=split["cgst"],
                    sgst_paid=split["sgst"],
                    igst_paid=split["igst"],
                    total_amount=split["total_amount"],
                    supply_type=stype,
                    itc_eligible=(rate > 0),
                    payment_status="pending" if (m_back == 0 and idx == 3) else "paid",
                    ml_predicted_category=pred["predicted_category"],
                    ml_confidence=pred["confidence"],
                    created_by=owner.id,
                )
            )

    # Add 2 intentional anomalies in current month so Anomaly Detector showcases real detections
    db.add(
        Expense(
            business_id=biz.id,
            supplier_name="Uber & Indigo Travel",
            supplier_gstin="27AAACU9910G1Z2",
            bill_number="TRV-991",
            category="Travel & Fuel",
            description="Last-minute outstation flight & cab conference travel",
            expense_date=today - timedelta(days=2),
            taxable_amount=22500.0,
            gst_rate=5.0,
            gst_paid=1125.0,
            cgst_paid=562.5,
            sgst_paid=562.5,
            igst_paid=0.0,
            total_amount=23625.0,
            supply_type="intra_state",
            itc_eligible=True,
            payment_status="paid",
            ml_predicted_category="Travel & Fuel",
            ml_confidence=0.92,
            created_by=owner.id,
        )
    )
    db.add(
        Expense(
            business_id=biz.id,
            supplier_name="Jindal Industrial Distributors",
            supplier_gstin="27AAACJ1102K1Z4",
            bill_number="BILL-DUP-01",
            category="Raw Materials & Inventory",
            description="Corrugated packaging cartons & stock inventory",
            expense_date=today - timedelta(days=1),
            taxable_amount=14500.0,
            gst_rate=12.0,
            gst_paid=1200.0,  # Intentional GST mismatch vs 12% (1740)
            cgst_paid=600.0,
            sgst_paid=600.0,
            igst_paid=0.0,
            total_amount=15700.0,
            supply_type="intra_state",
            itc_eligible=True,
            payment_status="pending",
            ml_predicted_category="Raw Materials & Inventory",
            ml_confidence=0.95,
            created_by=owner.id,
        )
    )

    db.commit()
    analyze_business_anomalies(db, biz.id, update_db=True)
    return biz
