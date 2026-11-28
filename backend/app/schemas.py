import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from .constants import ALLOWED_GST_RATES, STATE_BY_CODE

GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")


def validate_gstin_value(value: str | None) -> str | None:
    if value is None or value.strip() == "":
        return None
    cleaned = value.strip().upper()
    if not GSTIN_REGEX.match(cleaned):
        raise ValueError("Invalid GSTIN format. Expected 15 characters like 27AABCU9603R1ZM.")
    state_code = cleaned[:2]
    if state_code not in STATE_BY_CODE:
        raise ValueError(f"Unknown GST state code '{state_code}' in GSTIN.")
    return cleaned


def validate_state_code_value(code: str) -> str:
    cleaned = code.strip().zfill(2)
    if cleaned not in STATE_BY_CODE:
        raise ValueError(f"Invalid Indian GST state code '{code}'.")
    return cleaned


# --- Auth & Business ---
class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    business_name: str = Field(min_length=2, max_length=160)
    gstin: str
    address: str = Field(min_length=4, max_length=500)
    state_code: str
    phone: str | None = None

    @field_validator("gstin")
    @classmethod
    def check_gstin(cls, v: str) -> str:
        res = validate_gstin_value(v)
        if not res:
            raise ValueError("Business GSTIN is required.")
        return res

    @field_validator("state_code")
    @classmethod
    def check_state_code(cls, v: str) -> str:
        return validate_state_code_value(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class BusinessUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    gstin: str | None = None
    address: str | None = None
    state_code: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    invoice_prefix: str | None = Field(default=None, min_length=1, max_length=20)
    tax_notes: str | None = None

    @field_validator("gstin")
    @classmethod
    def check_gstin(cls, v: str | None) -> str | None:
        return validate_gstin_value(v)

    @field_validator("state_code")
    @classmethod
    def check_state_code(cls, v: str | None) -> str | None:
        return validate_state_code_value(v) if v is not None else None


class BusinessOut(BaseModel):
    id: int
    name: str
    gstin: str
    address: str
    state: str
    state_code: str
    phone: str | None = None
    email: str | None = None
    invoice_prefix: str
    tax_notes: str | None = None


class UserOut(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    business_id: int
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    business: BusinessOut


class TeamInviteRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    role: Literal["accountant", "owner"] = "accountant"


# --- Parties (Customers & Suppliers) ---
class PartyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    party_type: Literal["customer", "supplier", "both"] = "customer"
    gstin: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    address: str | None = None
    state_code: str

    @field_validator("gstin")
    @classmethod
    def check_gstin(cls, v: str | None) -> str | None:
        return validate_gstin_value(v)

    @field_validator("state_code")
    @classmethod
    def check_state(cls, v: str) -> str:
        return validate_state_code_value(v)


class PartyUpdate(BaseModel):
    name: str | None = None
    party_type: Literal["customer", "supplier", "both"] | None = None
    gstin: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    address: str | None = None
    state_code: str | None = None

    @field_validator("gstin")
    @classmethod
    def check_gstin(cls, v: str | None) -> str | None:
        return validate_gstin_value(v)

    @field_validator("state_code")
    @classmethod
    def check_state(cls, v: str | None) -> str | None:
        return validate_state_code_value(v) if v is not None else None


class PartyOut(BaseModel):
    id: int
    name: str
    party_type: str
    gstin: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    state: str
    state_code: str
    created_at: datetime


# --- Products & Services ---
class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    item_type: Literal["goods", "service"] = "goods"
    hsn_sac: str = Field(min_length=2, max_length=16)
    unit: str = Field(default="PCS", max_length=16)
    price: float = Field(ge=0)
    gst_rate: float = 18.0
    description: str | None = None

    @field_validator("gst_rate")
    @classmethod
    def check_rate(cls, v: float) -> float:
        if float(v) not in ALLOWED_GST_RATES:
            raise ValueError(f"GST rate must be one of {ALLOWED_GST_RATES}")
        return float(v)


class ProductUpdate(BaseModel):
    name: str | None = None
    item_type: Literal["goods", "service"] | None = None
    hsn_sac: str | None = None
    unit: str | None = None
    price: float | None = Field(default=None, ge=0)
    gst_rate: float | None = None
    description: str | None = None

    @field_validator("gst_rate")
    @classmethod
    def check_rate(cls, v: float | None) -> float | None:
        if v is not None and float(v) not in ALLOWED_GST_RATES:
            raise ValueError(f"GST rate must be one of {ALLOWED_GST_RATES}")
        return float(v) if v is not None else None


class ProductOut(BaseModel):
    id: int
    name: str
    item_type: str
    hsn_sac: str
    unit: str
    price: float
    gst_rate: float
    description: str | None = None
    created_at: datetime


# --- Sales Invoices ---
class InvoiceItemCreate(BaseModel):
    product_id: int | None = None
    description: str = Field(min_length=1, max_length=200)
    hsn_sac: str = Field(min_length=2, max_length=16)
    unit: str = Field(default="PCS", max_length=16)
    quantity: float = Field(gt=0)
    rate: float = Field(ge=0)
    discount_pct: float = Field(default=0.0, ge=0, le=100)
    gst_rate: float = 18.0

    @field_validator("gst_rate")
    @classmethod
    def check_rate(cls, v: float) -> float:
        if float(v) not in ALLOWED_GST_RATES:
            raise ValueError(f"GST rate must be one of {ALLOWED_GST_RATES}")
        return float(v)


class InvoiceCreate(BaseModel):
    customer_id: int | None = None
    customer_name: str | None = None
    customer_gstin: str | None = None
    place_of_supply_code: str | None = None
    invoice_number: str | None = None
    invoice_date: date
    due_date: date | None = None
    payment_status: Literal["paid", "pending", "overdue"] = "pending"
    notes: str | None = None
    items: list[InvoiceItemCreate] = Field(min_length=1)

    @field_validator("customer_gstin")
    @classmethod
    def check_gstin(cls, v: str | None) -> str | None:
        return validate_gstin_value(v)

    @field_validator("place_of_supply_code")
    @classmethod
    def check_pos(cls, v: str | None) -> str | None:
        return validate_state_code_value(v) if v is not None else None


class InvoiceItemOut(BaseModel):
    id: int
    product_id: int | None = None
    description: str
    hsn_sac: str
    unit: str
    quantity: float
    rate: float
    discount_pct: float
    gst_rate: float
    taxable_value: float
    cgst_amount: float
    sgst_amount: float
    igst_amount: float
    line_total: float


class InvoiceOut(BaseModel):
    id: int
    customer_id: int | None = None
    customer_name: str
    customer_gstin: str | None = None
    place_of_supply_state: str
    place_of_supply_code: str
    invoice_number: str
    invoice_date: date
    due_date: date | None = None
    supply_type: str
    subtotal: float
    cgst_amount: float
    sgst_amount: float
    igst_amount: float
    total_tax: float
    total_amount: float
    payment_status: str
    notes: str | None = None
    items: list[InvoiceItemOut] = []
    created_at: datetime


class StatusUpdate(BaseModel):
    payment_status: Literal["paid", "pending", "overdue"]


# --- Purchases & Expenses ---
class ExpenseCreate(BaseModel):
    supplier_id: int | None = None
    supplier_name: str = Field(min_length=1, max_length=160)
    supplier_gstin: str | None = None
    bill_number: str | None = None
    category: str | None = None  # If omitted, ML categorizer assigns automatically
    description: str = Field(min_length=2, max_length=255)
    expense_date: date
    due_date: date | None = None
    taxable_amount: float = Field(gt=0)
    gst_rate: float = 18.0
    gst_paid: float | None = Field(default=None, ge=0)
    supply_type: Literal["intra_state", "inter_state"] = "intra_state"
    itc_eligible: bool = True
    payment_status: Literal["paid", "pending"] = "paid"
    bill_image_path: str | None = None
    ocr_raw_text: str | None = None
    notes: str | None = None

    @field_validator("supplier_gstin")
    @classmethod
    def check_gstin(cls, v: str | None) -> str | None:
        return validate_gstin_value(v)


class ExpenseOut(BaseModel):
    id: int
    supplier_id: int | None = None
    supplier_name: str
    supplier_gstin: str | None = None
    bill_number: str | None = None
    category: str
    description: str
    expense_date: date
    due_date: date | None = None
    taxable_amount: float
    gst_rate: float
    gst_paid: float
    cgst_paid: float
    sgst_paid: float
    igst_paid: float
    total_amount: float
    supply_type: str
    itc_eligible: bool
    payment_status: str
    bill_image_path: str | None = None
    ml_predicted_category: str | None = None
    ml_confidence: float | None = None
    is_anomaly_flagged: bool
    anomaly_reason: str | None = None
    notes: str | None = None
    created_at: datetime


# --- ML Endpoints ---
class CategorizeRequest(BaseModel):
    description: str = Field(min_length=2)
    supplier_name: str = ""
    amount: float | None = None
    gst_rate: float | None = None


class CategoryPrediction(BaseModel):
    category: str
    confidence: float


class CategorizeResponse(BaseModel):
    predicted_category: str
    confidence: float
    top_predictions: list[CategoryPrediction]
    trigger_keywords: list[str]
    model_source: str
