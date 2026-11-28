"""Indian GST state codes, tax slabs, and standard SME expense categories."""

INDIAN_STATES: list[dict[str, str]] = [
    {"code": "01", "name": "Jammu & Kashmir"},
    {"code": "02", "name": "Himachal Pradesh"},
    {"code": "03", "name": "Punjab"},
    {"code": "04", "name": "Chandigarh"},
    {"code": "05", "name": "Uttarakhand"},
    {"code": "06", "name": "Haryana"},
    {"code": "07", "name": "Delhi"},
    {"code": "08", "name": "Rajasthan"},
    {"code": "09", "name": "Uttar Pradesh"},
    {"code": "10", "name": "Bihar"},
    {"code": "11", "name": "Sikkim"},
    {"code": "12", "name": "Arunachal Pradesh"},
    {"code": "13", "name": "Nagaland"},
    {"code": "14", "name": "Manipur"},
    {"code": "15", "name": "Mizoram"},
    {"code": "16", "name": "Tripura"},
    {"code": "17", "name": "Meghalaya"},
    {"code": "18", "name": "Assam"},
    {"code": "19", "name": "West Bengal"},
    {"code": "20", "name": "Jharkhand"},
    {"code": "21", "name": "Odisha"},
    {"code": "22", "name": "Chhattisgarh"},
    {"code": "23", "name": "Madhya Pradesh"},
    {"code": "24", "name": "Gujarat"},
    {"code": "26", "name": "Dadra & Nagar Haveli and Daman & Diu"},
    {"code": "27", "name": "Maharashtra"},
    {"code": "29", "name": "Karnataka"},
    {"code": "30", "name": "Goa"},
    {"code": "31", "name": "Lakshadweep"},
    {"code": "32", "name": "Kerala"},
    {"code": "33", "name": "Tamil Nadu"},
    {"code": "34", "name": "Puducherry"},
    {"code": "35", "name": "Andaman & Nicobar Islands"},
    {"code": "36", "name": "Telangana"},
    {"code": "37", "name": "Andhra Pradesh"},
    {"code": "38", "name": "Ladakh"},
]

STATE_BY_CODE = {s["code"]: s["name"] for s in INDIAN_STATES}
CODE_BY_STATE = {s["name"].lower(): s["code"] for s in INDIAN_STATES}

ALLOWED_GST_RATES = [0.0, 5.0, 12.0, 18.0, 28.0]

EXPENSE_CATEGORIES = [
    "Raw Materials & Inventory",
    "Office Supplies & Stationery",
    "Rent & Facilities",
    "Utilities & Internet",
    "Travel & Fuel",
    "Meals & Client Hospitality",
    "Software & Cloud Subscriptions",
    "Marketing & Advertising",
    "Logistics & Freight",
    "Professional & Legal Fees",
    "Repairs & Maintenance",
    "Equipment & Hardware",
]

COMMON_HSN_PRESETS = [
    {"code": "998314", "desc": "IT Design & Software Development Services", "rate": 18.0, "type": "service"},
    {"code": "998311", "desc": "Management & Business Consulting", "rate": 18.0, "type": "service"},
    {"code": "998361", "desc": "Advertising & Digital Marketing Services", "rate": 18.0, "type": "service"},
    {"code": "996511", "desc": "Road Freight & Goods Transport", "rate": 5.0, "type": "service"},
    {"code": "8471", "desc": "Computers, Laptops & Hardware", "rate": 18.0, "type": "goods"},
    {"code": "4820", "desc": "Stationery, Notebooks & Paper Goods", "rate": 12.0, "type": "goods"},
    {"code": "6205", "desc": "Apparel & Textiles", "rate": 5.0, "type": "goods"},
    {"code": "8504", "desc": "Electrical Transformers & Chargers", "rate": 18.0, "type": "goods"},
    {"code": "8708", "desc": "Auto Parts & Accessories", "rate": 28.0, "type": "goods"},
    {"code": "9403", "desc": "Office Furniture", "rate": 18.0, "type": "goods"},
]

GST_COMPLIANCE_DISCLAIMER = (
    "Working summary prepared for GSTR-1 & GSTR-3B reconciliation only. "
    "This tool does not file returns directly with the GSTN portal. "
    "Please verify tax classifications, HSN/SAC codes, and ITC eligibility with a Chartered Accountant before filing."
)
