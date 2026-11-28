"""Bill Photo OCR + Intelligent Receipt Field Extractor + ML Category Predictor."""

from datetime import date, datetime
from pathlib import Path
import re
import shutil

from PIL import Image, ImageEnhance, ImageOps
import pytesseract

from .categorizer import categorizer_service

GSTIN_PATTERN = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
INV_NO_PATTERN = re.compile(r"(?:inv(?:oice)?|bill|receipt)\s*(?:no|#|number)?[:.\-\s]*([A-Z0-9\-\/]{3,24})", re.IGNORECASE)
DATE_PATTERNS = [
    (re.compile(r"\b(\d{4}[-/]\d{2}[-/]\d{2})\b"), ["%Y-%m-%d", "%Y/%m/%d"]),
    (re.compile(r"\b(\d{2}[-/]\d{2}[-/]\d{4})\b"), ["%d-%m-%Y", "%d/%m/%Y"]),
    (re.compile(r"\b(\d{2}\s+[A-Za-z]{3}\s+\d{4})\b"), ["%d %b %Y"]),
]
AMOUNT_LINE_PATTERN = re.compile(
    r"(grand\s*total|total\s*amount|net\s*payable|total|subtotal|taxable\s*value|cgst|sgst|igst|gst)\s*[:=\-]?\s*(?:rs\.?|inr|₹)?\s*([0-9,]+\.?\d{0,2})",
    re.IGNORECASE,
)


def _tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def _preprocess_image(image_path: Path) -> Image.Image:
    img = Image.open(image_path)
    img = ImageOps.exif_transpose(img).convert("L")
    w, h = img.size
    if w < 1200:
        scale = 1200 / max(w, 1)
        img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
    img = ImageOps.autocontrast(img)
    img = ImageEnhance.Contrast(img).enhance(1.6)
    return img


def extract_text_from_bill(image_path: Path | None = None, raw_text_override: str | None = None) -> tuple[str, str]:
    """
    Run Tesseract OCR on preprocessed bill image when system binary is installed.
    If Tesseract is absent or image has embedded hint text, returns gracefully with engine mode tag.
    """
    if raw_text_override and raw_text_override.strip():
        return raw_text_override.strip(), "provided-text"

    if image_path and image_path.exists():
        if _tesseract_available():
            try:
                processed = _preprocess_image(image_path)
                text = pytesseract.image_to_string(processed, config="--psm 6")
                if text and text.strip():
                    return text.strip(), "tesseract-ocr"
            except Exception:
                pass

        # Inspect PNG/JPEG text metadata if embedded (useful for generated test bills & digital receipts)
        try:
            with Image.open(image_path) as img:
                meta_text = img.info.get("bill_text") or img.info.get("Description") or ""
                if meta_text.strip():
                    return meta_text.strip(), "embedded-receipt-layer"
        except Exception:
            pass

        # Filename keyword fallback so user still gets an intelligent starting category
        stem = image_path.stem.replace("_", " ").replace("-", " ")
        return f"Bill upload: {stem}", "filename-heuristic (install Tesseract for full photo OCR)"

    return "", "none"


def parse_bill_fields(raw_text: str, business_id: int | None = None, engine_mode: str = "unknown") -> dict:
    """Parse supplier, GSTIN, invoice number, date, taxable/GST/total amounts and run ML categorizer."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]

    # GSTIN
    gstin_match = GSTIN_PATTERN.search(raw_text.upper())
    supplier_gstin = gstin_match.group(1) if gstin_match else None

    # Bill/Invoice number
    inv_match = INV_NO_PATTERN.search(raw_text)
    bill_number = inv_match.group(1).strip() if inv_match else None

    # Date
    parsed_date: str = date.today().isoformat()
    for pat, fmts in DATE_PATTERNS:
        m = pat.search(raw_text)
        if m:
            raw_d = m.group(1)
            for fmt in fmts:
                try:
                    parsed_date = datetime.strptime(raw_d, fmt).date().isoformat()
                    break
                except ValueError:
                    continue
            break

    # Amounts
    totals_found = {"grand": None, "taxable": None, "cgst": 0.0, "sgst": 0.0, "igst": 0.0, "gst": 0.0}
    for m in AMOUNT_LINE_PATTERN.finditer(raw_text):
        key = m.group(1).lower()
        val_str = m.group(2).replace(",", "")
        try:
            val = float(val_str)
        except ValueError:
            continue
        if "grand" in key or "net" in key or key == "total":
            totals_found["grand"] = max(totals_found["grand"] or 0.0, val)
        elif "taxable" in key or "subtotal" in key:
            totals_found["taxable"] = val
        elif "cgst" in key:
            totals_found["cgst"] = val
        elif "sgst" in key:
            totals_found["sgst"] = val
        elif "igst" in key:
            totals_found["igst"] = val
        elif "gst" in key:
            totals_found["gst"] = val

    # Fallback: pick largest monetary number as total if labels didn't match
    if totals_found["grand"] is None:
        all_nums = []
        for num_str in re.findall(r"(?:₹|rs\.?|inr)?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.\d{1,2})?|\d+\.\d{2})", raw_text, re.I):
            try:
                n_val = float(num_str.replace(",", ""))
                if 10.0 <= n_val <= 10_000_000.0:
                    all_nums.append(n_val)
            except ValueError:
                pass
        if all_nums:
            totals_found["grand"] = max(all_nums)

    gst_paid = round(totals_found["cgst"] + totals_found["sgst"] + totals_found["igst"] + totals_found["gst"], 2)
    taxable_amount = totals_found["taxable"]
    grand_total = totals_found["grand"]

    if taxable_amount is None and grand_total is not None:
        if gst_paid > 0 and grand_total > gst_paid:
            taxable_amount = round(grand_total - gst_paid, 2)
        else:
            # Estimate standard 18% GST inclusive split
            taxable_amount = round(grand_total / 1.18, 2)
            gst_paid = round(grand_total - taxable_amount, 2)
    elif taxable_amount is not None and gst_paid == 0 and grand_total and grand_total > taxable_amount:
        gst_paid = round(grand_total - taxable_amount, 2)

    taxable_amount = round(taxable_amount or 0.0, 2)
    gst_paid = round(gst_paid, 2)
    eff_rate = (gst_paid / taxable_amount * 100.0) if taxable_amount > 0 else 18.0
    nearest_slab = min([0.0, 5.0, 12.0, 18.0, 28.0], key=lambda s: abs(s - eff_rate))

    # Supplier name heuristic: first clean alphabetic line not containing "tax invoice"
    supplier_name = "Scanned Vendor"
    for ln in lines[:5]:
        low = ln.lower()
        if any(skip in low for skip in ("tax invoice", "gstin", "receipt", "bill no", "date", "bill upload")):
            continue
        if len(re.sub(r"[^a-zA-Z]", "", ln)) >= 3:
            supplier_name = ln[:100]
            break

    description = " ".join(lines[:4])[:220] if lines else "Uploaded vendor bill"
    ml_pred = categorizer_service.predict(
        description=description,
        supplier_name=supplier_name,
        gst_rate=nearest_slab,
        business_id=business_id,
    )

    return {
        "ocr_engine": engine_mode,
        "tesseract_installed": _tesseract_available(),
        "raw_text": raw_text,
        "extracted": {
            "supplier_name": supplier_name,
            "supplier_gstin": supplier_gstin,
            "bill_number": bill_number,
            "expense_date": parsed_date,
            "taxable_amount": taxable_amount,
            "gst_paid": gst_paid,
            "gst_rate": nearest_slab,
            "total_amount": round(taxable_amount + gst_paid, 2),
            "supply_type": "inter_state" if totals_found["igst"] > 0 else "intra_state",
            "description": description,
        },
        "ml_category": ml_pred,
    }
