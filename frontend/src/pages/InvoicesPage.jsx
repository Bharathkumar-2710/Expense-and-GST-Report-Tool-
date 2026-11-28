import React, { useEffect, useState } from "react";
import { CheckCircle2, Download, Plus, Trash2, X } from "lucide-react";
import { apiFetch, downloadFile, formatINR } from "../api/client";
import { INDIAN_STATES } from "../constants/indianStates";

const emptyItem = () => ({
  product_id: "",
  description: "",
  hsn_sac: "998314",
  unit: "PCS",
  quantity: 1,
  rate: 0,
  discount_pct: 0,
  gst_rate: 18,
});

export default function InvoicesPage({ business }) {
  const [invoices, setInvoices] = useState([]);
  const [parties, setParties] = useState([]);
  const [products, setProducts] = useState([]);
  const [states, setStates] = useState(INDIAN_STATES);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [showModal, setShowModal] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    customer_id: "",
    customer_name: "",
    customer_gstin: "",
    place_of_supply_code: business?.state_code || "27",
    invoice_date: new Date().toISOString().slice(0, 10),
    due_date: "",
    payment_status: "pending",
    notes: "Thank you for your business!",
    items: [emptyItem()],
  });

  const loadAll = async () => {
    try {
      const qs = new URLSearchParams();
      if (statusFilter) qs.set("status", statusFilter);
      if (search) qs.set("search", search);
      const [invs, custs, prods, meta] = await Promise.all([
        apiFetch(`/api/invoices?${qs.toString()}`),
        apiFetch("/api/parties?party_type=customer"),
        apiFetch("/api/products"),
        apiFetch("/api/auth/metadata"),
      ]);
      setInvoices(invs);
      setParties(custs);
      setProducts(prods);
      setStates(meta.states || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, [statusFilter, search]);

  const handleSelectCustomer = (partyId) => {
    const p = parties.find((x) => String(x.id) === String(partyId));
    if (p) {
      setForm((f) => ({
        ...f,
        customer_id: p.id,
        customer_name: p.name,
        customer_gstin: p.gstin || "",
        place_of_supply_code: p.state_code,
      }));
    } else {
      setForm((f) => ({ ...f, customer_id: "" }));
    }
  };

  const handleItemProduct = (idx, productId) => {
    const prod = products.find((p) => String(p.id) === String(productId));
    setForm((f) => {
      const items = [...f.items];
      if (prod) {
        items[idx] = {
          ...items[idx],
          product_id: prod.id,
          description: prod.name,
          hsn_sac: prod.hsn_sac,
          unit: prod.unit,
          rate: prod.price,
          gst_rate: prod.gst_rate,
        };
      }
      return { ...f, items };
    });
  };

  const updateItem = (idx, key, val) => {
    setForm((f) => {
      const items = [...f.items];
      items[idx] = { ...items[idx], [key]: val };
      return { ...f, items };
    });
  };

  // Live GST Preview (CGST+SGST vs IGST)
  const isIntra = String(form.place_of_supply_code) === String(business?.state_code);
  const preview = form.items.reduce(
    (acc, it) => {
      const taxable = Number(it.quantity || 0) * Number(it.rate || 0) * (1 - Number(it.discount_pct || 0) / 100);
      const tax = taxable * (Number(it.gst_rate || 0) / 100);
      acc.subtotal += taxable;
      acc.tax += tax;
      return acc;
    },
    { subtotal: 0, tax: 0 }
  );

  const handleCreate = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await apiFetch("/api/invoices", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          customer_id: form.customer_id ? Number(form.customer_id) : null,
          customer_gstin: form.customer_gstin || null,
          due_date: form.due_date || null,
          items: form.items.map((it) => ({
            ...it,
            product_id: it.product_id ? Number(it.product_id) : null,
            quantity: Number(it.quantity),
            rate: Number(it.rate),
            discount_pct: Number(it.discount_pct || 0),
            gst_rate: Number(it.gst_rate),
          })),
        }),
      });
      setShowModal(false);
      setForm({ ...form, customer_id: "", customer_name: "", customer_gstin: "", items: [emptyItem()] });
      loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const togglePaid = async (inv) => {
    const next = inv.payment_status === "paid" ? "pending" : "paid";
    await apiFetch(`/api/invoices/${inv.id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ payment_status: next }),
    });
    loadAll();
  };

  const deleteInvoice = async (id) => {
    if (!window.confirm("Delete this invoice?")) return;
    await apiFetch(`/api/invoices/${id}`, { method: "DELETE" });
    loadAll();
  };

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem", fontWeight: 800 }}>Sales GST Invoices</h2>
          <p style={{ margin: "2px 0 0", color: "var(--text-muted)", fontSize: "0.85rem" }}>
            Auto-calculates CGST+SGST (intra-state) or IGST (inter-state) and exports Tax Invoice PDFs.
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowModal(true)}>
          <Plus size={16} /> Create GST Invoice
        </button>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      <div className="card" style={{ display: "flex", gap: 10, flexWrap: "wrap", padding: 14 }}>
        <input
          className="input"
          style={{ maxWidth: 280 }}
          placeholder="Search invoice # or customer..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select className="select" style={{ maxWidth: 180 }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All Statuses</option>
          <option value="paid">Paid</option>
          <option value="pending">Pending</option>
          <option value="overdue">Overdue</option>
        </select>
      </div>

      <div className="card" style={{ padding: 0 }}>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Invoice #</th>
                <th>Date</th>
                <th>Customer</th>
                <th>Supply Type</th>
                <th className="text-right">Taxable</th>
                <th className="text-right">GST</th>
                <th className="text-right">Total</th>
                <th>Status</th>
                <th className="text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {invoices.length === 0 ? (
                <tr><td colSpan={9} style={{ textAlign: "center", padding: 28, color: "var(--text-muted)" }}>No invoices found.</td></tr>
              ) : (
                invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td><strong>{inv.invoice_number}</strong></td>
                    <td>{inv.invoice_date}</td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{inv.customer_name}</div>
                      <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                        {inv.customer_gstin || "B2C Unregistered"} • {inv.place_of_supply_state}
                      </div>
                    </td>
                    <td>
                      <span className="badge badge-slate">
                        {inv.supply_type === "intra_state" ? "CGST + SGST" : "IGST"}
                      </span>
                    </td>
                    <td className="text-right">{formatINR(inv.subtotal)}</td>
                    <td className="text-right">{formatINR(inv.total_tax)}</td>
                    <td className="text-right"><strong>{formatINR(inv.total_amount)}</strong></td>
                    <td>
                      <span className={`badge ${inv.payment_status === "paid" ? "badge-green" : inv.payment_status === "overdue" ? "badge-red" : "badge-amber"}`}>
                        {inv.payment_status}
                      </span>
                    </td>
                    <td className="text-right">
                      <div style={{ display: "inline-flex", gap: 6 }}>
                        <button className="btn btn-secondary btn-sm" onClick={() => togglePaid(inv)} title="Toggle Paid/Pending">
                          <CheckCircle2 size={14} /> {inv.payment_status === "paid" ? "Mark Pending" : "Mark Paid"}
                        </button>
                        <button className="btn btn-secondary btn-sm" onClick={() => downloadFile(`/api/invoices/${inv.id}/pdf`, `${inv.invoice_number}.pdf`)} title="Download Tax Invoice PDF">
                          <Download size={14} /> PDF
                        </button>
                        <button className="btn btn-danger btn-sm" onClick={() => deleteInvoice(inv.id)} title="Delete">
                          <Trash2 size={14} />
                        </button>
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
              <h3 style={{ margin: 0, fontWeight: 800 }}>New GST Sales Invoice</h3>
              <button className="btn btn-secondary btn-sm" onClick={() => setShowModal(false)}><X size={16} /></button>
            </div>

            <form onSubmit={handleCreate} style={{ display: "grid", gap: 14 }}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div>
                  <label className="label">Select Saved Customer (Optional)</label>
                  <select className="select" value={form.customer_id} onChange={(e) => handleSelectCustomer(e.target.value)}>
                    <option value="">-- Walk-in / Custom Customer --</option>
                    {parties.map((p) => (
                      <option key={p.id} value={p.id}>{p.name} ({p.state_code}-{p.state})</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="label">Customer Name *</label>
                  <input className="input" required value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} />
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10 }}>
                <div>
                  <label className="label">Customer GSTIN (Blank for B2C)</label>
                  <input className="input" maxLength={15} placeholder="27AAACA8821D1Z2" value={form.customer_gstin} onChange={(e) => setForm({ ...form, customer_gstin: e.target.value.toUpperCase() })} />
                </div>
                <div>
                  <label className="label">Place of Supply State</label>
                  <select className="select" value={form.place_of_supply_code} onChange={(e) => setForm({ ...form, place_of_supply_code: e.target.value })}>
                    {states.map((s) => (
                      <option key={s.code} value={s.code}>{s.code} - {s.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="label">Payment Status</label>
                  <select className="select" value={form.payment_status} onChange={(e) => setForm({ ...form, payment_status: e.target.value })}>
                    <option value="pending">Pending</option>
                    <option value="paid">Paid</option>
                  </select>
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div>
                  <label className="label">Invoice Date</label>
                  <input className="input" type="date" required value={form.invoice_date} onChange={(e) => setForm({ ...form, invoice_date: e.target.value })} />
                </div>
                <div>
                  <label className="label">Due Date (for Reminders)</label>
                  <input className="input" type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
                </div>
              </div>

              <div className="alert alert-info" style={{ padding: "8px 12px" }}>
                <strong>Tax Rule Applied:</strong>{" "}
                {isIntra
                  ? `Same State (${business?.state}) -> Splits GST equally into CGST + SGST`
                  : `Different State -> Applies full IGST`}
              </div>

              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <span style={{ fontWeight: 700, fontSize: "0.9rem" }}>Line Items</span>
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => setForm({ ...form, items: [...form.items, emptyItem()] })}>
                    + Add Line Item
                  </button>
                </div>

                <div style={{ display: "grid", gap: 10 }}>
                  {form.items.map((it, idx) => (
                    <div key={idx} style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 10, background: "#f8fafc", display: "grid", gap: 8 }}>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                        <select className="select" value={it.product_id} onChange={(e) => handleItemProduct(idx, e.target.value)}>
                          <option value="">-- Pick Product/Service (or type below) --</option>
                          {products.map((p) => (
                            <option key={p.id} value={p.id}>{p.name} (₹{p.price}, {p.gst_rate}%)</option>
                          ))}
                        </select>
                        <input className="input" required placeholder="Item description" value={it.description} onChange={(e) => updateItem(idx, "description", e.target.value)} />
                      </div>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 0.7fr 0.8fr 0.7fr 0.8fr auto", gap: 8, alignItems: "center" }}>
                        <input className="input" required placeholder="HSN/SAC" value={it.hsn_sac} onChange={(e) => updateItem(idx, "hsn_sac", e.target.value)} />
                        <input className="input" type="number" min="0.01" step="0.01" required placeholder="Qty" value={it.quantity} onChange={(e) => updateItem(idx, "quantity", e.target.value)} />
                        <input className="input" type="number" min="0" step="0.01" required placeholder="Rate" value={it.rate} onChange={(e) => updateItem(idx, "rate", e.target.value)} />
                        <select className="select" value={it.gst_rate} onChange={(e) => updateItem(idx, "gst_rate", Number(e.target.value))}>
                          {[0, 5, 12, 18, 28].map((r) => <option key={r} value={r}>{r}% GST</option>)}
                        </select>
                        <input className="input" type="number" min="0" max="100" step="0.5" placeholder="Disc %" value={it.discount_pct} onChange={(e) => updateItem(idx, "discount_pct", e.target.value)} />
                        {form.items.length > 1 && (
                          <button type="button" className="btn btn-danger btn-sm" onClick={() => setForm({ ...form, items: form.items.filter((_, i) => i !== idx) })}>
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", background: "var(--surface-alt)", padding: 12, borderRadius: 10 }}>
                <div style={{ fontSize: "0.85rem" }}>
                  Taxable: <strong>{formatINR(preview.subtotal)}</strong> •{" "}
                  {isIntra ? `CGST ${formatINR(preview.tax / 2)} + SGST ${formatINR(preview.tax / 2)}` : `IGST ${formatINR(preview.tax)}`}
                </div>
                <div style={{ fontSize: "1.05rem", fontWeight: 800 }}>
                  Total: {formatINR(preview.subtotal + preview.tax)}
                </div>
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? "Saving..." : "Save Tax Invoice"}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
