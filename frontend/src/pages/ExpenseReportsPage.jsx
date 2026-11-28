import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet } from "lucide-react";
import { apiFetch, downloadFile, formatINR } from "../api/client";
import { RevenueExpenseChart } from "../components/Charts";

export default function ExpenseReportsPage() {
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState("");
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const qs = month ? `?year=${year}&month=${month}` : `?year=${year}`;
    apiFetch(`/api/reports/expenses${qs}`)
      .then((res) => {
        setReport(res);
        setError("");
      })
      .catch((err) => setError(err.message));
  }, [year, month]);

  const qs = month ? `?year=${year}&month=${month}` : `?year=${year}`;

  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!report) return <div className="card">Loading Expense &amp; Profit/Loss report...</div>;

  const p = report.pnl;

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem", fontWeight: 800 }}>Expense Reports &amp; Profit/Loss</h2>
          <p style={{ margin: "2px 0 0", color: "var(--text-muted)", fontSize: "0.85rem" }}>
            Monthly &amp; yearly spend by category, P&amp;L summary, and Excel/PDF exports.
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
          <button className="btn btn-secondary" onClick={() => downloadFile(`/api/reports/expenses/export/excel${qs}`, `Expense_PnL_${report.period}.xlsx`)}>
            <FileSpreadsheet size={15} /> Excel
          </button>
          <button className="btn btn-primary" onClick={() => downloadFile(`/api/reports/expenses/export/pdf${qs}`, `Expense_PnL_${report.period}.pdf`)}>
            <Download size={15} /> PDF
          </button>
        </div>
      </div>

      <div className="grid-4">
        <div className="card stat-card">
          <div className="stat-label">Revenue (Excl. GST)</div>
          <div className="stat-value" style={{ color: "#0f766e" }}>{formatINR(p.revenue_excl_gst)}</div>
          <div className="stat-sub">Gross billed: {formatINR(p.revenue_incl_gst)}</div>
        </div>
        <div className="card stat-card">
          <div className="stat-label">Expenses (Excl. GST)</div>
          <div className="stat-value" style={{ color: "#b45309" }}>{formatINR(p.expenses_excl_gst)}</div>
          <div className="stat-sub">Gross paid: {formatINR(p.expenses_incl_gst)}</div>
        </div>
        <div className="card stat-card">
          <div className="stat-label">Net Profit / Loss</div>
          <div className="stat-value" style={{ color: p.net_profit >= 0 ? "#0f766e" : "#dc2626" }}>{formatINR(p.net_profit)}</div>
          <div className="stat-sub">Margin: {p.profit_margin_pct}%</div>
        </div>
        <div className="card stat-card">
          <div className="stat-label">ML Flagged Bills</div>
          <div className="stat-value">{p.flagged_anomalies}</div>
          <div className="stat-sub">Outliers or GST discrepancies</div>
        </div>
      </div>

      {report.monthly_trend?.length > 0 && (
        <div className="card">
          <h3 style={{ margin: "0 0 12px", fontSize: "1rem", fontWeight: 700 }}>Monthly Revenue vs Expense Trend ({year})</h3>
          <RevenueExpenseChart data={report.monthly_trend} />
        </div>
      )}

      <div className="card" style={{ padding: 0 }}>
        <div style={{ padding: "16px 20px", borderBottom: "1px solid var(--border)" }}>
          <h3 style={{ margin: 0, fontSize: "1rem", fontWeight: 700 }}>Category-Wise Expense Breakdown ({report.period})</h3>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Category</th><th className="text-right">Bills</th><th className="text-right">Taxable</th><th className="text-right">GST Paid</th><th className="text-right">Total</th><th className="text-right">Share</th></tr>
            </thead>
            <tbody>
              {report.by_category.length === 0 ? (
                <tr><td colSpan={6} style={{ textAlign: "center", padding: 24, color: "var(--text-muted)" }}>No expenses in this period.</td></tr>
              ) : report.by_category.map((row) => (
                <tr key={row.category}>
                  <td><strong>{row.category}</strong></td>
                  <td className="text-right">{row.count}</td>
                  <td className="text-right">{formatINR(row.taxable_amount)}</td>
                  <td className="text-right">{formatINR(row.gst_paid)}</td>
                  <td className="text-right"><strong>{formatINR(row.total_amount)}</strong></td>
                  <td className="text-right"><span className="badge badge-slate">{row.share_pct}%</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
