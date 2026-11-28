# VyaparPulse — Smart Expense & GST Studio (ML-Powered)

A full-stack, mobile-friendly, multi-tenant Indian **GST Invoicing, Purchase & Expense Management, GSTR-1/GSTR-3B Reporting, and Machine Learning Intelligence** platform built for small and medium businesses.

> **Compliance Notice:** VyaparPulse prepares GSTR-1 & GSTR-3B working summaries and Tax Invoice PDFs. It does **not** directly file returns with the official GSTN portal. Always confirm tax classifications, HSN/SAC codes, and ITC eligibility with a Chartered Accountant before filing or commercial rollout.

---

## Key Features

### Core Business & GST Engine
- **Multi-Tenant Accounts & RBAC:** Business registration with GSTIN validation, encrypted tax notes (Fernet), and role-based access (`owner` vs `accountant`). Every query is strictly isolated by `business_id`.
- **Smart GST Sales Invoices:** Multi-item GST invoices with HSN/SAC codes, discounts, automatic **CGST + SGST** (intra-state) vs **IGST** (inter-state) calculation, payment status (`paid`, `pending`, `overdue`), reminders, and **Tax Invoice PDF** export.
- **Purchases & Expenses:** Track supplier bills, Input Tax Credit (ITC) eligibility, payment status, and bill photo uploads.
- **Customers, Suppliers & Products:** Reusable party directory with GSTIN/state codes and HSN/SAC product/service catalog (`0%`, `5%`, `12%`, `18%`, `28%`).
- **GSTR-1 & GSTR-3B Working Reports:** Monthly and annual summaries of Output GST vs Input ITC, Net GST Payable / ITC Carry Forward, B2B, B2CS, HSN summary, and GSTR-3B Tables 3.1, 3.2, 4, and 6.1.
- **Expense & P&L Reports:** Category breakdown, Revenue vs Expense charts, Profit & Loss summary, and **Excel (`.xlsx`) & PDF** exports.
- **Automated Daily Encrypted Backups:** Scheduled 24-hour gzipped + Fernet-encrypted JSON snapshots with retention pruning and owner-only manual backup & download.

### Built-in Machine Learning Suite (`scikit-learn` + `Pillow`/`pytesseract`)
1. **ML Expense Auto-Categorizer (`TF-IDF + LogisticRegression`):** Predicts expense categories with confidence scores, explains top trigger keywords, and supports **per-business online retraining** from historical bills.
2. **Bill Photo OCR & Extraction:** Preprocesses uploaded bill images (`Pillow`), runs `Tesseract OCR` when available (with graceful fallback), extracts GSTIN, bill number, date, taxable/GST amounts, and auto-predicts the category.
3. **Time-Series Expense & GST Forecasting (`GradientBoostingRegressor + Ridge` Ensemble):** Engineers lag, rolling average, and cyclical month seasonality features to forecast the next 3 months of expenses and ITC with 90% confidence intervals and MAE/RMSE metrics.
4. **Expense Anomaly & GST Mismatch Detector (`IsolationForest` + Modified Z-Score):** Flags unusually high expenses per category, potential duplicate bills within 3 days, and GST slab calculation mismatches.

---

## Tech Stack
- **Backend:** Python, FastAPI, SQLAlchemy 2.0, PostgreSQL (`psycopg2-binary`) / SQLite WAL (zero-config local default)
- **ML & Data:** `scikit-learn`, `pandas`, `numpy`, `joblib`, `Pillow`, `pytesseract`
- **Reports & Security:** `ReportLab` (PDF), `openpyxl` (Excel), `PyJWT`, `bcrypt`, `cryptography` (Fernet)
- **Frontend:** React 19, Vite, Lucide Icons, Responsive Mobile-First UI + SVG Charts

---

## Quick Start (Local Development)

### Option A: One-Command Launcher (Recommended on Windows)
```powershell
.\start.ps1
```
(Or double-click `start.bat` in Windows Explorer.) This starts both the FastAPI backend (`http://127.0.0.1:8000`) and React frontend (`http://localhost:5173`) and opens your browser automatically.

### Option B: Manual Terminal Commands
**1. Backend**
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --port 8000
```
API docs are available at `http://127.0.0.1:8000/docs`.

On first boot, VyaparPulse automatically trains the bootstrap ML model and seeds an 8-month demo workspace:
- **Owner Demo:** `owner@sharmatech.in` / `Demo@1234`
- **Accountant Demo:** `ca@sharmatech.in` / `Demo@1234`

### 2. Frontend
```powershell
cd frontend
npm run dev
```
Open `http://localhost:5173` on desktop or mobile viewport.

### 3. Run Automated Tests
```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```

### 4. PostgreSQL + Docker Deployment
```bash
docker compose up --build
```
