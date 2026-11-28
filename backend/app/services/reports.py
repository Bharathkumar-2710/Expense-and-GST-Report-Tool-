"""Professional PDF (ReportLab) and Excel (openpyxl) export generators for Tax Invoices, GST Reports, and P&L."""

from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..constants import GST_COMPLIANCE_DISCLAIMER
from ..models import Business, Expense, Invoice


def _inr(val: float) -> str:
    return f"Rs. {val:,.2f}"


def _number_to_words_indian(amount: float) -> str:
    ones = [
        "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
        "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
        "Seventeen", "Eighteen", "Nineteen",
    ]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

    def two_digits(n: int) -> str:
        if n < 20:
            return ones[n]
        return (tens[n // 10] + (" " + ones[n % 10] if n % 10 else "")).strip()

    def three_digits(n: int) -> str:
        if n < 100:
            return two_digits(n)
        return (ones[n // 100] + " Hundred" + (" " + two_digits(n % 100) if n % 100 else "")).strip()

    rupees = int(round(amount))
    if rupees == 0:
        return "Rupees Zero Only"

    parts = []
    crores = rupees // 10_000_000
    rupees %= 10_000_000
    lakhs = rupees // 100_000
    rupees %= 100_000
    thousands = rupees // 1_000
    rupees %= 1_000

    if crores:
        parts.append(f"{two_digits(crores)} Crore")
    if lakhs:
        parts.append(f"{two_digits(lakhs)} Lakh")
    if thousands:
        parts.append(f"{two_digits(thousands)} Thousand")
    if rupees:
        parts.append(three_digits(rupees))

    return f"Rupees {' '.join(parts)} Only"


def generate_invoice_pdf(invoice: Invoice, business: Business) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("InvTitle", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#0f172a"), spaceAfter=4)
    sub_style = ParagraphStyle("InvSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#475569"), leading=13)
    bold_style = ParagraphStyle("InvBold", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#0f172a"), leading=13)

    elements: list[Any] = []

    # Header banner
    header_data = [
        [
            Paragraph(f"<b>{escape(business.name)}</b><br/>GSTIN: {escape(business.gstin)}<br/>{escape(business.address)}<br/>State: {escape(business.state)} ({escape(business.state_code)})", bold_style),
            Paragraph(
                f"<b>TAX INVOICE</b><br/>Invoice #: {escape(invoice.invoice_number)}<br/>Date: {invoice.invoice_date.isoformat()}<br/>"
                f"Due Date: {invoice.due_date.isoformat() if invoice.due_date else 'On Receipt'}<br/>Status: {escape(invoice.payment_status.upper())}",
                sub_style,
            ),
        ]
    ]
    header_table = Table(header_data, colWidths=[110 * mm, 72 * mm])
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(header_table)
    elements.append(Spacer(1, 6 * mm))

    # Bill To & Place of Supply
    supply_label = "Intra-State (CGST + SGST)" if invoice.supply_type == "intra_state" else "Inter-State (IGST)"
    bill_to = Table(
        [
            [
                Paragraph(
                    f"<b>Bill To:</b><br/>{escape(invoice.customer_name)}<br/>GSTIN: {escape(invoice.customer_gstin or 'Unregistered (B2C)')}",
                    bold_style,
                ),
                Paragraph(
                    f"<b>Place of Supply:</b> {escape(invoice.place_of_supply_state)} ({escape(invoice.place_of_supply_code)})<br/>"
                    f"<b>Supply Type:</b> {supply_label}",
                    sub_style,
                ),
            ]
        ],
        colWidths=[110 * mm, 72 * mm],
    )
    bill_to.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
                ("PADDING", (0, 0), (-1, -1), 7),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elements.append(bill_to)
    elements.append(Spacer(1, 6 * mm))

    # Line items table
    rows = [["#", "Item / Description", "HSN/SAC", "Qty", "Rate", "Taxable", "GST %", "CGST", "SGST", "IGST", "Total"]]
    for idx, item in enumerate(invoice.items, start=1):
        rows.append(
            [
                str(idx),
                Paragraph(escape(item.description), sub_style),
                item.hsn_sac,
                f"{item.quantity:g} {item.unit}",
                f"{item.rate:,.2f}",
                f"{item.taxable_value:,.2f}",
                f"{item.gst_rate:g}%",
                f"{item.cgst_amount:,.2f}",
                f"{item.sgst_amount:,.2f}",
                f"{item.igst_amount:,.2f}",
                f"{item.line_total:,.2f}",
            ]
        )

    col_widths = [7 * mm, 44 * mm, 16 * mm, 16 * mm, 16 * mm, 18 * mm, 11 * mm, 13 * mm, 13 * mm, 13 * mm, 19 * mm]
    items_tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    items_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(items_tbl)
    elements.append(Spacer(1, 6 * mm))

    # Tax totals summary
    summary_rows = [
        ["Taxable Subtotal", _inr(invoice.subtotal)],
        ["CGST", _inr(invoice.cgst_amount)],
        ["SGST", _inr(invoice.sgst_amount)],
        ["IGST", _inr(invoice.igst_amount)],
        ["Total GST", _inr(invoice.total_tax)],
        ["Grand Total", _inr(invoice.total_amount)],
    ]
    summary_tbl = Table(summary_rows, colWidths=[45 * mm, 35 * mm], hAlign="RIGHT")
    summary_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#ecfdf5")),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(summary_tbl)
    elements.append(Spacer(1, 5 * mm))
    elements.append(Paragraph(f"<b>Amount in Words:</b> {_number_to_words_indian(invoice.total_amount)}", bold_style))
    if invoice.notes:
        elements.append(Spacer(1, 3 * mm))
        elements.append(Paragraph(f"<b>Notes:</b> {escape(invoice.notes)}", sub_style))
    elements.append(Spacer(1, 8 * mm))
    elements.append(Paragraph(f"<i>{GST_COMPLIANCE_DISCLAIMER}</i>", ParagraphStyle("Disc", parent=sub_style, fontSize=7.5)))

    doc.build(elements)
    return buf.getvalue()


def _style_sheet(ws, header_row: int = 1):
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    for cell in ws[header_row]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 42)


def generate_gst_report_excel(report: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "GST Summary"

    s = report["summary"]
    ws.append(["VyaparPulse GST Working Report", report["period"]])
    ws.append(["Business", report["business"]["name"], "GSTIN", report["business"]["gstin"]])
    ws.append([])
    ws.append(["Metric", "Amount (INR)"])
    _style_sheet(ws, header_row=4)

    summary_rows = [
        ("Invoices Count", s["invoice_count"]),
        ("Purchase/Expense Bills Count", s["expense_count"]),
        ("Output Taxable Sales", s["output_taxable_value"]),
        ("Output CGST", s["output_cgst"]),
        ("Output SGST", s["output_sgst"]),
        ("Output IGST", s["output_igst"]),
        ("Total Output GST", s["total_output_gst"]),
        ("Input Taxable Purchases", s["input_taxable_value"]),
        ("Input CGST (ITC)", s["input_cgst"]),
        ("Input SGST (ITC)", s["input_sgst"]),
        ("Input IGST (ITC)", s["input_igst"]),
        ("Total Eligible Input ITC", s["total_input_itc"]),
        ("Net GST Payable", s["net_gst_payable"]),
        ("ITC Credit Carried Forward", s["itc_credit_carry_forward"]),
    ]
    for k, v in summary_rows:
        ws.append([k, v])

    ws.append([])
    ws.append([report["disclaimer"]])

    # GSTR-1 B2B
    ws_b2b = wb.create_sheet("GSTR-1 B2B")
    ws_b2b.append(["Invoice #", "Date", "Recipient", "GSTIN", "Place of Supply", "Supply Type", "Taxable", "CGST", "SGST", "IGST", "Invoice Value"])
    _style_sheet(ws_b2b)
    for row in report["gstr1"]["table_4_b2b"]:
        ws_b2b.append([
            row["invoice_number"], row["invoice_date"], row["recipient_name"], row["recipient_gstin"],
            row["place_of_supply"], row["supply_type"], row["taxable_value"], row["cgst"], row["sgst"],
            row["igst"], row["invoice_value"],
        ])

    # GSTR-1 B2CS
    ws_b2cs = wb.create_sheet("GSTR-1 B2CS")
    ws_b2cs.append(["Place of Supply", "GST Rate %", "Taxable Value", "CGST", "SGST", "IGST"])
    _style_sheet(ws_b2cs)
    for row in report["gstr1"]["table_7_b2cs"]:
        ws_b2cs.append([row["place_of_supply"], row["gst_rate"], row["taxable_value"], row["cgst"], row["sgst"], row["igst"]])

    # HSN Summary
    ws_hsn = wb.create_sheet("GSTR-1 HSN Summary")
    ws_hsn.append(["HSN/SAC", "Description", "UQC", "GST Rate %", "Total Qty", "Taxable Value", "CGST", "SGST", "IGST", "Total Tax"])
    _style_sheet(ws_hsn)
    for row in report["gstr1"]["table_12_hsn"]:
        ws_hsn.append([
            row["hsn_sac"], row["description"], row["uqc"], row["gst_rate"], row["total_quantity"],
            row["taxable_value"], row["cgst"], row["sgst"], row["igst"], row["total_tax"],
        ])

    # GSTR-3B Working
    ws_3b = wb.create_sheet("GSTR-3B Working")
    ws_3b.append(["Section", "Taxable Value", "IGST", "CGST", "SGST"])
    _style_sheet(ws_3b)
    t31 = report["gstr3b"]["table_3_1_outward_taxable"]
    t4 = report["gstr3b"]["table_4_eligible_itc"]["all_other_itc"]
    ws_3b.append(["3.1(a) Outward Taxable Supplies", t31["total_taxable_value"], t31["integrated_tax"], t31["central_tax"], t31["state_ut_tax"]])
    ws_3b.append(["4(A)(5) All Other Eligible ITC", s["input_taxable_value"], t4["igst"], t4["cgst"], t4["sgst"]])

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_gst_report_pdf(report: dict) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    s = report["summary"]
    elements: list[Any] = [
        Paragraph(f"<b>GST Summary Report (GSTR-1 &amp; GSTR-3B Working)</b> — {escape(str(report['period']))}", styles["Title"]),
        Paragraph(f"Business: <b>{escape(report['business']['name'])}</b> | GSTIN: <b>{escape(report['business']['gstin'])}</b> | State: {escape(report['business']['state'])}", styles["Normal"]),
        Spacer(1, 6 * mm),
    ]

    tax_table = Table(
        [
            ["Tax Head", "Output GST (Sales)", "Input ITC (Purchases)", "Net Cash Payable"],
            ["CGST", _inr(s["output_cgst"]), _inr(s["input_cgst"]), _inr(s["net_cgst_payable"])],
            ["SGST", _inr(s["output_sgst"]), _inr(s["input_sgst"]), _inr(s["net_sgst_payable"])],
            ["IGST", _inr(s["output_igst"]), _inr(s["input_igst"]), _inr(s["net_igst_payable"])],
            ["TOTAL", _inr(s["total_output_gst"]), _inr(s["total_input_itc"]), _inr(s["net_gst_payable"])],
        ],
        colWidths=[35 * mm, 48 * mm, 48 * mm, 48 * mm],
    )
    tax_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f1f5f9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(tax_table)
    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph(f"<b>GSTR-1 Summary:</b> {len(report['gstr1']['table_4_b2b'])} B2B invoices, {len(report['gstr1']['table_7_b2cs'])} B2CS groups, {len(report['gstr1']['table_12_hsn'])} HSN/SAC entries.", styles["Normal"]))
    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph(f"<i>{report['disclaimer']}</i>", ParagraphStyle("Disc2", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#475569"))))
    doc.build(elements)
    return buf.getvalue()


def generate_expense_report_excel(pnl_report: dict, expenses: list[Expense]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "P&L Summary"
    pnl = pnl_report["pnl"]
    ws.append(["VyaparPulse Expense & Profit/Loss Report", pnl_report["period"]])
    ws.append([])
    ws.append(["Metric", "Amount / Value"])
    _style_sheet(ws, header_row=3)
    for label, val in [
        ("Revenue (Excl. GST)", pnl["revenue_excl_gst"]),
        ("Revenue (Incl. GST)", pnl["revenue_incl_gst"]),
        ("Expenses (Excl. GST)", pnl["expenses_excl_gst"]),
        ("Expenses (Incl. GST)", pnl["expenses_incl_gst"]),
        ("Net Profit", pnl["net_profit"]),
        ("Profit Margin (%)", pnl["profit_margin_pct"]),
        ("ML Flagged Anomalies", pnl["flagged_anomalies"]),
    ]:
        ws.append([label, val])

    ws_cat = wb.create_sheet("By Category")
    ws_cat.append(["Category", "Bills", "Taxable Amount", "GST Paid", "Total Amount", "Share %"])
    _style_sheet(ws_cat)
    for row in pnl_report["by_category"]:
        ws_cat.append([row["category"], row["count"], row["taxable_amount"], row["gst_paid"], row["total_amount"], row["share_pct"]])

    ws_exp = wb.create_sheet("Expense Register")
    ws_exp.append(["Date", "Supplier", "GSTIN", "Category", "Description", "Taxable", "GST Paid", "Total", "Status", "ML Anomaly"])
    _style_sheet(ws_exp)
    for e in expenses:
        ws_exp.append([
            e.expense_date.isoformat(), e.supplier_name, e.supplier_gstin or "",
            e.category, e.description, e.taxable_amount, e.gst_paid, e.total_amount,
            e.payment_status, e.anomaly_reason or "",
        ])

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_expense_report_pdf(pnl_report: dict) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    pnl = pnl_report["pnl"]

    elements: list[Any] = [
        Paragraph(f"<b>Expense & Profit/Loss Summary</b> — {pnl_report['period']}", styles["Title"]),
        Spacer(1, 4 * mm),
    ]

    pnl_tbl = Table(
        [
            ["Metric", "Value"],
            ["Revenue (Excl. GST)", _inr(pnl["revenue_excl_gst"])],
            ["Expenses (Excl. GST)", _inr(pnl["expenses_excl_gst"])],
            ["Net Profit", _inr(pnl["net_profit"])],
            ["Profit Margin", f"{pnl['profit_margin_pct']:.2f}%"],
            ["ML Anomaly Alerts", str(pnl["flagged_anomalies"])],
        ],
        colWidths=[70 * mm, 60 * mm],
    )
    pnl_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(pnl_tbl)
    elements.append(Spacer(1, 6 * mm))

    cat_rows = [["Category", "Bills", "Taxable", "GST Paid", "Total", "Share %"]]
    for row in pnl_report["by_category"]:
        cat_rows.append([
            row["category"], str(row["count"]), _inr(row["taxable_amount"]),
            _inr(row["gst_paid"]), _inr(row["total_amount"]), f"{row['share_pct']}%",
        ])
    cat_tbl = Table(cat_rows, colWidths=[56 * mm, 16 * mm, 28 * mm, 26 * mm, 30 * mm, 20 * mm])
    cat_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(cat_tbl)
    doc.build(elements)
    return buf.getvalue()
