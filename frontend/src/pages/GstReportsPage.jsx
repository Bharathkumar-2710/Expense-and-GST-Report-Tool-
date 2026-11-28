import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet, Info } from "lucide-react";
import { apiFetch, downloadFile, formatINR } from "../api/client";

export default function GstReportsPage() {
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState(String(new Date().getMonth() + 1));
  const [tab, setTab] = useState("summary");
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const qs = month ? `?year=${year}&month=${month}` : `?year=${year}`;
    apiFetch(`/api/reports/gst${qs}`)
      .then((res) => {
        setReport(res);
        setError("");
      })
      .catch((err) => setError(err.message));
  }, [year, month]);

  const qs = month ? `?year=${year}&month=${month}` : `?year=${year}`;

  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!report) return <div className="card">Building GSTR-1 &amp; GSTR-3B working report...</div>;

  const s = report.summary;

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem", fontWeight: 800 }}>GST Reports (GSTR-1 &amp; GSTR-3B Ready)</h2>
          <p style={{ margin: "2px 0 0", color: "var(--text-muted)", fontSize: "0.85rem" }}>
            Output GST collected vs Input ITC paid, organised for monthly GST return preparation.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <select className="select" style={{ width: 105 }} value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {[2024, 2025, 2026, 2027].map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
          <select className="select" style={{ width: 145 }} value={month} onChange={(e) => setMonth(e.target.value)}>
            <option value="">Full Year</option>
            {["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].map((m, idx) => (
              <option key={m} value={idx + 1}>{m}</option>
            ))}
          </select>
          <button className="btn btn-secondary" onClick={() => downloadFile(`/api/reports/gst/export/excel${qs}`, `GST_${report.period}.xlsx`)}>
            <FileSpreadsheet size={15} /> Excel
          </button>
          <button className="btn btn-primary" onClick={() => downloadFile(`/api/reports/gst/export/pdf${qs}`, `GST_${report.period}.pdf`)}>
            <Download size={15} /> PDF
          </button>
        </div>
      </div>

      <div className="alert alert-warn">
        <Info size={18} style={{ flexShrink: 0 }} />
        <span>{report.disclaimer}</span>
      </div>

      {/* Output vs Input Summary */}
      <div className="grid-4">
        <div className="card stat-card">
          <div className="stat-label">Output GST (Collected)</div>
          <div className="stat-value">{formatINR(s.total_output_gst)}</div>
          <div className="stat-sub">On {s.invoice_count} sales invoices ({formatINR(s.output_taxable_value)} taxable)</div>
        </div>
        <div className="card stat-card">
          <div className="stat-label">Input GST / Eligible ITC</div>
          <div className="stat-value" style={{ color: "#0f766e" }}>{formatINR(s.total_input_itc)}</div>
          <div className="stat-sub">From {s.expense_count} bills ({formatINR(s.ineligible_itc)} ineligible)</div>
        </div>
        <div className="card stat-card">
          <div className="stat-label">Net GST Payable (Cash)</div>
          <div className="stat-value" style={{ color: "#1d4ed8" }}>{formatINR(s.net_gst_payable)}</div>
          <div className="stat-sub">CGST {formatINR(s.net_cgst_payable)} • SGST {formatINR(s.net_sgst_payable)} • IGST {formatINR(s.net_igst_payable)}</div>
        </div>
        <div className="card stat-card">
          <div className="stat-label">ITC Credit Carry Forward</div>
          <div className="stat-value" style={{ color: "#047857" }}>{formatINR(s.itc_credit_carry_forward)}</div>
          <div className="stat-sub">Available when Input ITC exceeds Output GST</div>
        </div>
      </div>

      {/* Tabs for GSTR-3B / GSTR-1 */}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {[
          { id: "summary", label: "GSTR-3B Summary" },
          { id: "b2b", label: `GSTR-1 B2B (${report.gstr1.table_4_b2b.length})` },
          { id: "b2cs", label: `GSTR-1 B2CS (${report.gstr1.table_7_b2cs.length})` },
          { id: "hsn", label: `HSN Summary (${report.gstr1.table_12_hsn.length})` },
        ].map((t) => (
          <button key={t.id} className={`btn ${tab === t.id ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab(t.id)}>
            {t.label}
          </button>
        ))}
      </div>

      {tab === "summary" && (
        <div className="card" style={{ display: "grid", gap: 14 }}>
          <h3 style={{ margin: 0, fontSize: "1rem", fontWeight: 700 }}>GSTR-3B Tax Reconciliation Table</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Tax Head</th><th className="text-right">Output Tax (3.1)</th><th className="text-right">Eligible ITC (4A)</th><th className="text-right">Paid via ITC</th><th className="text-right">Net Cash Payable (6.1)</th></tr>
              </thead>
              <tbody>
                {["igst", "cgst", "sgst"].map((head) => {
                  const row = report.gstr3b.table_6_1_tax_payable[head];
                  const itc = report.gstr3b.table_4_eligible_itc.all_other_itc[head];
                  return (
                    <tr key={head}>
                      <td><strong>{head.toUpperCase()}</strong></td>
                      <td className="text-right">{formatINR(row.tax_payable)}</td>
                      <td className="text-right">{formatINR(itc)}</td>
                      <td className="text-right">{formatINR(row.paid_through_itc)}</td>
                      <td className="text-right"><strong>{formatINR(row.cash_payable)}</strong></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "b2b" && (
        <div className="card" style={{ padding: 0 }}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Invoice #</th><th>Date</th><th>Recipient</th><th>GSTIN</th><th>Place of Supply</th><th className="text-right">Taxable</th><th className="text-right">CGST</th><th className="text-right">SGST</th><th className="text-right">IGST</th></tr>
              </thead>
              <tbody>
                {report.gstr1.table_4_b2b.length === 0 ? (
                  <tr><td colSpan={9} style={{ textAlign: "center", padding: 24, color: "var(--text-muted)" }}>No B2B invoices in this period.</td></tr>
                ) : report.gstr1.table_4_b2b.map((r) => (
                  <tr key={r.invoice_number}>
                    <td><strong>{r.invoice_number}</strong></td><td>{r.invoice_date}</td><td>{r.recipient_name}</td><td>{r.recipient_gstin}</td>
                    <td>{r.place_of_supply}</td><td className="text-right">{formatINR(r.taxable_value)}</td>
                    <td className="text-right">{formatINR(r.cgst)}</td><td className="text-right">{formatINR(r.sgst)}</td><td className="text-right">{formatINR(r.igst)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "b2cs" && (
        <div className="card" style={{ padding: 0 }}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Place of Supply</th><th>Rate %</th><th className="text-right">Taxable Value</th><th className="text-right">CGST</th><th className="text-right">SGST</th><th className="text-right">IGST</th></tr>
              </thead>
              <tbody>
                {report.gstr1.table_7_b2cs.length === 0 ? (
                  <tr><td colSpan={6} style={{ textAlign: "center", padding: 24, color: "var(--text-muted)" }}>No B2CS sales in this period.</td></tr>
                ) : report.gstr1.table_7_b2cs.map((r, i) => (
                  <tr key={i}>
                    <td>{r.place_of_supply}</td><td>{r.gst_rate}%</td><td className="text-right">{formatINR(r.taxable_value)}</td>
                    <td className="text-right">{formatINR(r.cgst)}</td><td className="text-right">{formatINR(r.sgst)}</td><td className="text-right">{formatINR(r.igst)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "hsn" && (
        <div className="card" style={{ padding: 0 }}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>HSN/SAC</th><th>Description</th><th>Qty</th><th>Rate %</th><th className="text-right">Taxable</th><th className="text-right">Total Tax</th></tr>
              </thead>
              <tbody>
                {report.gstr1.table_12_hsn.map((r, i) => (
                  <tr key={i}>
                    <td><strong>{r.hsn_sac}</strong></td><td>{r.description}</td><td>{r.total_quantity} {r.uqc}</td><td>{r.gst_rate}%</td>
                    <td className="text-right">{formatINR(r.taxable_value)}</td><td className="text-right">{formatINR(r.total_tax)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
