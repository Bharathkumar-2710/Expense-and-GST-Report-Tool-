import React, { useEffect, useState } from "react";
import { AlertTriangle, Camera, CheckCircle2, Plus, Sparkles, Trash2, Upload, X } from "lucide-react";
import { apiFetch, formatINR } from "../api/client";

export default function ExpensesPage() {
  const [expenses, setExpenses] = useState([]);
  const [categories, setCategories] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [catFilter, setCatFilter] = useState("");
  const [anomalyOnly, setAnomalyOnly] = useState(false);
  const [showModal, setShowModal] = useState(false);
  const [ocrStatus, setOcrStatus] = useState("");
  const [mlSuggestion, setMlSuggestion] = useState(null);
  const [rawPasteText, setRawPasteText] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    supplier_name: "",
    supplier_gstin: "",
    bill_number: "",
    category: "",
    description: "",
    expense_date: new Date().toISOString().slice(0, 10),
    taxable_amount: "",
    gst_rate: 18,
    gst_paid: "",
    supply_type: "intra_state",
    itc_eligible: true,
    payment_status: "paid",
    bill_image_path: "",
    ocr_raw_text: "",
  });

  const loadAll = async () => {
    try {
      const qs = new URLSearchParams();
      if (catFilter) qs.set("category", catFilter);
      if (anomalyOnly) qs.set("anomalies_only", "true");
      const [exps, meta, sups] = await Promise.all([
        apiFetch(`/api/expenses?${qs.toString()}`),
        apiFetch("/api/auth/metadata"),
        apiFetch("/api/parties?party_type=supplier"),
      ]);
      setExpenses(exps);
      setCategories(meta.expense_categories || []);
      setSuppliers(sups);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, [catFilter, anomalyOnly]);

  const runMlPredict = async (desc, sup, rate) => {
    if (!desc || desc.trim().length < 3) return;
    try {
      const pred = await apiFetch("/api/ml/categorize", {
        method: "POST",
        body: JSON.stringify({ description: desc, supplier_name: sup, gst_rate: Number(rate) }),
      });
      setMlSuggestion(pred);
      setForm((f) => ({ ...f, category: f.category || pred.predicted_category }));
    } catch {
      // ignore transient error while typing
    }
  };

  const handleBillUpload = async (file, textHint = "") => {
    setOcrStatus("Scanning bill & predicting category with ML...");
    setError("");
    try {
      const fd = new FormData();
      if (file) fd.append("file", file);
      if (textHint) fd.append("raw_text_hint", textHint);
      const res = await apiFetch("/api/expenses/ocr-scan", { method: "POST", body: fd });
      const ext = res.extracted;
      setMlSuggestion(res.ml_category);
      setForm((f) => ({
        ...f,
        supplier_name: ext.supplier_name || f.supplier_name,
        supplier_gstin: ext.supplier_gstin || f.supplier_gstin,
        bill_number: ext.bill_number || f.bill_number,
        expense_date: ext.expense_date || f.expense_date,
        taxable_amount: ext.taxable_amount > 0 ? String(ext.taxable_amount) : f.taxable_amount,
        gst_rate: ext.gst_rate ?? f.gst_rate,
        gst_paid: ext.gst_paid > 0 ? String(ext.gst_paid) : "",
        supply_type: ext.supply_type || "intra_state",
        description: ext.description || f.description,
        category: res.ml_category?.predicted_category || f.category,
        bill_image_path: res.bill_image_path || f.bill_image_path,
        ocr_raw_text: res.raw_text || "",
      }));
      setOcrStatus(`Scanned (${res.ocr_engine}) • ML suggested "${res.ml_category?.predicted_category}" (${Math.round((res.ml_category?.confidence || 0) * 100)}% confidence)`);
    } catch (err) {
      setOcrStatus("");
      setError(err.message);
    }
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await apiFetch("/api/expenses", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          supplier_gstin: form.supplier_gstin || null,
          taxable_amount: Number(form.taxable_amount),
          gst_rate: Number(form.gst_rate),
          gst_paid: form.gst_paid !== "" ? Number(form.gst_paid) : null,
          category: form.category || null,
          bill_image_path: form.bill_image_path || null,
          ocr_raw_text: form.ocr_raw_text || null,
        }),
      });
      setShowModal(false);
      setOcrStatus("");
      setMlSuggestion(null);
      setRawPasteText("");
      setForm({
        supplier_name: "", supplier_gstin: "", bill_number: "", category: "", description: "",
        expense_date: new Date().toISOString().slice(0, 10), taxable_amount: "", gst_rate: 18,
        gst_paid: "", supply_type: "intra_state", itc_eligible: true, payment_status: "paid",
        bill_image_path: "", ocr_raw_text: "",
      });
      loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const toggleStatus = async (exp) => {
    const next = exp.payment_status === "paid" ? "pending" : "paid";
    await apiFetch(`/api/expenses/${exp.id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ payment_status: next }),
    });
    loadAll();
  };

  const dismissAnomaly = async (id) => {
    await apiFetch(`/api/expenses/${id}/dismiss-anomaly`, { method: "PATCH" });
    loadAll();
  };

  const deleteExpense = async (id) => {
    if (!window.confirm("Delete this expense record?")) return;
    await apiFetch(`/api/expenses/${id}`, { method: "DELETE" });
    loadAll();
  };

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem", fontWeight: 800 }}>Purchases &amp; Expenses</h2>
          <p style={{ margin: "2px 0 0", color: "var(--text-muted)", fontSize: "0.85rem" }}>
            Upload bill photos for OCR extraction, auto-categorize with ML &amp; track Input Tax Credit (ITC).
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowModal(true)}>
          <Plus size={16} /> Record Purchase / Expense
        </button>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      <div className="card" style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center", padding: 14 }}>
        <select className="select" style={{ maxWidth: 250 }} value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
          <option value="">All Expense Categories</option>
          {categories.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <label style={{ display: "inline-flex", alignItems: "center", gap: 7, fontSize: "0.86rem", fontWeight: 600, cursor: "pointer" }}>
          <input type="checkbox" checked={anomalyOnly} onChange={(e) => setAnomalyOnly(e.target.checked)} />
          Show ML Anomaly Alerts Only
        </label>
      </div>

      <div className="card" style={{ padding: 0 }}>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Supplier &amp; Description</th>
                <th>Category (ML)</th>
                <th className="text-right">Taxable</th>
                <th className="text-right">GST Paid</th>
                <th className="text-right">Total</th>
                <th>Status / Alerts</th>
                <th className="text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {expenses.length === 0 ? (
                <tr><td colSpan={8} style={{ textAlign: "center", padding: 28, color: "var(--text-muted)" }}>No expenses found.</td></tr>
              ) : (
                expenses.map((exp) => (
                  <tr key={exp.id}>
                    <td>{exp.expense_date}</td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{exp.supplier_name}</div>
                      <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>{exp.description}</div>
                      {exp.is_anomaly_flagged && (
                        <div style={{ marginTop: 4, fontSize: "0.75rem", color: "#b45309", display: "flex", alignItems: "center", gap: 5 }}>
                          <AlertTriangle size={13} /> {exp.anomaly_reason}
                        </div>
                      )}
                    </td>
                    <td>
                      <span className="badge badge-blue">{exp.category}</span>
                      {exp.ml_confidence && (
                        <div style={{ fontSize: "0.7rem", color: "var(--text-muted)", marginTop: 3 }}>
                          ML: {Math.round(exp.ml_confidence * 100)}%
                        </div>
                      )}
                    </td>
                    <td className="text-right">{formatINR(exp.taxable_amount)}</td>
                    <td className="text-right">
                      {formatINR(exp.gst_paid)}
                      <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>{exp.gst_rate}% {exp.itc_eligible ? "ITC" : "No ITC"}</div>
                    </td>
                    <td className="text-right"><strong>{formatINR(exp.total_amount)}</strong></td>
                    <td>
                      <span className={`badge ${exp.payment_status === "paid" ? "badge-green" : "badge-amber"}`}>
                        {exp.payment_status}
                      </span>
                    </td>
                    <td className="text-right">
                      <div style={{ display: "inline-flex", gap: 6 }}>
                        <button className="btn btn-secondary btn-sm" onClick={() => toggleStatus(exp)}>
                          <CheckCircle2 size={14} /> {exp.payment_status === "paid" ? "Pending" : "Paid"}
                        </button>
                        {exp.is_anomaly_flagged && (
                          <button className="btn btn-secondary btn-sm" onClick={() => dismissAnomaly(exp.id)}>Dismiss Alert</button>
                        )}
                        <button className="btn btn-danger btn-sm" onClick={() => deleteExpense(exp.id)}><Trash2 size={14} /></button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {showModal && (
        <div className="modal-backdrop">
          <div className="modal-panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
              <h3 style={{ margin: 0, fontWeight: 800 }}>Record Bill / Expense (OCR + ML)</h3>
              <button className="btn btn-secondary btn-sm" onClick={() => setShowModal(false)}><X size={16} /></button>
            </div>

            {/* Bill OCR Upload Panel */}
            <div style={{ border: "1.5px dashed #0f766e", borderRadius: 12, padding: 14, background: "#f0fdfa", marginBottom: 14 }}>
              <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                <div>
                  <div style={{ fontWeight: 700, fontSize: "0.9rem", display: "flex", alignItems: "center", gap: 6 }}>
                    <Camera size={16} color="#0f766e" /> Smart Bill Scanner (OCR + Auto-Categorizer)
                  </div>
                  <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                    Upload a bill photo or paste bill text to auto-fill vendor, GSTIN, amounts &amp; category.
                  </div>
                </div>
                <label className="btn btn-primary btn-sm" style={{ cursor: "pointer" }}>
                  <Upload size={14} /> Upload Bill Photo
                  <input type="file" accept="image/*" style={{ display: "none" }} onChange={(e) => e.target.files[0] && handleBillUpload(e.target.files[0])} />
                </label>
              </div>
              <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                <input
                  className="input"
                  placeholder="Or paste SMS/receipt text (e.g. 'Amazon Web Services GSTIN 29AAACC7732P1Z8 Taxable 5000 CGST 450 SGST 450 Total 5900')"
                  value={rawPasteText}
                  onChange={(e) => setRawPasteText(e.target.value)}
                />
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => rawPasteText && handleBillUpload(null, rawPasteText)}>
                  Parse Text
                </button>
              </div>
              {ocrStatus && <div style={{ marginTop: 8, fontSize: "0.8rem", fontWeight: 600, color: "#065f46" }}>{ocrStatus}</div>}
            </div>

            <form onSubmit={handleCreate} style={{ display: "grid", gap: 11 }}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div>
                  <label className="label">Supplier / Vendor Name *</label>
                  <input
                    className="input"
                    required
                    list="supplier-list"
                    value={form.supplier_name}
                    onChange={(e) => setForm({ ...form, supplier_name: e.target.value })}
                  />
                  <datalist id="supplier-list">
                    {suppliers.map((s) => <option key={s.id} value={s.name} />)}
                  </datalist>
                </div>
                <div>
                  <label className="label">Supplier GSTIN (for ITC)</label>
                  <input className="input" maxLength={15} placeholder="27AAACJ1102K1Z4" value={form.supplier_gstin} onChange={(e) => setForm({ ...form, supplier_gstin: e.target.value.toUpperCase() })} />
                </div>
              </div>

              <div>
                <label className="label">Expense Description *</label>
                <input
                  className="input"
                  required
                  placeholder="e.g. Airtel fiber internet monthly bill or BlueDart courier shipping"
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  onBlur={() => runMlPredict(form.description, form.supplier_name, form.gst_rate)}
                />
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1.2fr 1fr", gap: 10 }}>
                <div>
                  <label className="label" style={{ display: "flex", justifyContent: "space-between" }}>
                    <span>Category (Leave auto or pick)</span>
                    <button type="button" style={{ border: "none", background: "none", color: "#0f766e", fontWeight: 700, cursor: "pointer", fontSize: "0.75rem" }} onClick={() => runMlPredict(form.description, form.supplier_name, form.gst_rate)}>
                      <Sparkles size={12} /> Predict via ML
                    </button>
                  </label>
                  <select className="select" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                    <option value="">Auto-Assign via ML Model</option>
                    {categories.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                  {mlSuggestion && (
                    <div style={{ fontSize: "0.74rem", color: "#0f766e", marginTop: 4 }}>
                      ML top guess: <strong>{mlSuggestion.predicted_category}</strong> ({Math.round(mlSuggestion.confidence * 100)}%)
                    </div>
                  )}
                </div>
                <div>
                  <label className="label">Bill Date *</label>
                  <input className="input" type="date" required value={form.expense_date} onChange={(e) => setForm({ ...form, expense_date: e.target.value })} />
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 0.8fr 1fr 1fr", gap: 10 }}>
                <div>
                  <label className="label">Taxable Amount *</label>
                  <input className="input" type="number" step="0.01" min="0.01" required value={form.taxable_amount} onChange={(e) => setForm({ ...form, taxable_amount: e.target.value })} />
                </div>
                <div>
                  <label className="label">GST Rate</label>
                  <select className="select" value={form.gst_rate} onChange={(e) => setForm({ ...form, gst_rate: Number(e.target.value) })}>
                    {[0, 5, 12, 18, 28].map((r) => <option key={r} value={r}>{r}%</option>)}
                  </select>
                </div>
                <div>
                  <label className="label">GST Paid (Auto if blank)</label>
                  <input className="input" type="number" step="0.01" min="0" placeholder="Auto" value={form.gst_paid} onChange={(e) => setForm({ ...form, gst_paid: e.target.value })} />
                </div>
                <div>
                  <label className="label">Payment Status</label>
                  <select className="select" value={form.payment_status} onChange={(e) => setForm({ ...form, payment_status: e.target.value })}>
                    <option value="paid">Paid</option>
                    <option value="pending">Pending</option>
                  </select>
                </div>
              </div>

              <div style={{ display: "flex", gap: 16, alignItems: "center", fontSize: "0.85rem" }}>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <input type="checkbox" checked={form.itc_eligible} onChange={(e) => setForm({ ...form, itc_eligible: e.target.checked })} />
                  Eligible for Input Tax Credit (ITC)
                </label>
                <select className="select" style={{ width: 200 }} value={form.supply_type} onChange={(e) => setForm({ ...form, supply_type: e.target.value })}>
                  <option value="intra_state">Intra-State (CGST+SGST)</option>
                  <option value="inter_state">Inter-State (IGST)</option>
                </select>
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 6 }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? "Saving..." : "Save Expense"}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
