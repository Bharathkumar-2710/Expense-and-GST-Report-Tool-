import React, { useEffect, useState } from "react";
import { AlertTriangle, ArrowUpRight, BellRing, BrainCircuit, IndianRupee, Receipt, TrendingUp } from "lucide-react";
import { apiFetch, formatINR } from "../api/client";
import { RevenueExpenseChart } from "../components/Charts";

export default function DashboardPage({ onNavigate }) {
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    const qs = month ? `?year=${year}&month=${month}` : `?year=${year}`;
    apiFetch(`/api/reports/dashboard${qs}`)
      .then((res) => {
        setData(res);
        setError("");
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [year, month]);

  if (loading && !data) return <div className="card">Loading business pulse...</div>;
  if (error) return <div className="alert alert-danger">{error}</div>;

  const k = data.kpis;

  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.35rem", fontWeight: 800 }}>Business Overview</h2>
          <p style={{ margin: "2px 0 0", color: "var(--text-muted)", fontSize: "0.86rem" }}>
            Sales, expenses, profit, GST liability &amp; ML alerts at a glance ({data.period})
          </p>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <select className="select" style={{ width: 110 }} value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {[2024, 2025, 2026, 2027].map((y) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
          <select className="select" style={{ width: 145 }} value={month} onChange={(e) => setMonth(e.target.value)}>
            <option value="">Full Year</option>
            {["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].map((m, idx) => (
              <option key={m} value={idx + 1}>{m}</option>
            ))}
          </select>
          <button className="btn btn-primary" onClick={() => onNavigate("invoices")}>+ New Invoice</button>
          <button className="btn btn-secondary" onClick={() => onNavigate("expenses")}>+ Add Expense</button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid-4">
        <div className="card stat-card">
          <div className="stat-label">
            <span>Total Sales (Incl. GST)</span>
            <IndianRupee size={16} color="#0f766e" />
          </div>
          <div className="stat-value" style={{ color: "#0f766e" }}>{formatINR(k.total_sales)}</div>
          <div className="stat-sub">Output GST collected: {formatINR(k.output_gst)}</div>
        </div>

        <div className="card stat-card">
          <div className="stat-label">
            <span>Total Expenses (Incl. GST)</span>
            <Receipt size={16} color="#d97706" />
          </div>
          <div className="stat-value" style={{ color: "#b45309" }}>{formatINR(k.total_expenses)}</div>
          <div className="stat-sub">Eligible Input ITC: {formatINR(k.input_itc)}</div>
        </div>

        <div className="card stat-card">
          <div className="stat-label">
            <span>Net Profit (Excl. GST)</span>
            <TrendingUp size={16} color={k.net_profit >= 0 ? "#0f766e" : "#dc2626"} />
          </div>
          <div className="stat-value" style={{ color: k.net_profit >= 0 ? "#0f172a" : "#dc2626" }}>
            {formatINR(k.net_profit)}
          </div>
          <div className="stat-sub">Profit margin: {k.profit_margin_pct}%</div>
        </div>

        <div className="card stat-card">
          <div className="stat-label">
            <span>Net GST Payable</span>
            <ArrowUpRight size={16} color="#2563eb" />
          </div>
          <div className="stat-value" style={{ color: "#1d4ed8" }}>{formatINR(k.net_gst_payable)}</div>
          <div className="stat-sub">
            {k.itc_carry_forward > 0 ? `ITC credit carried: ${formatINR(k.itc_carry_forward)}` : "Output GST minus Input ITC"}
          </div>
        </div>
      </div>

      {/* Charts + ML Snapshot */}
      <div className="grid-2">
        <div className="card">
          <h3 style={{ margin: "0 0 12px", fontSize: "1rem", fontWeight: 700 }}>Monthly Sales vs Expenses ({year})</h3>
          <RevenueExpenseChart data={data.monthly_trend} />
        </div>

        <div className="card" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 12 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 }}>
              <h3 style={{ margin: 0, fontSize: "1rem", fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
                <BrainCircuit size={18} color="#0f766e" /> ML Smart Insights
              </h3>
              <button className="btn btn-secondary btn-sm" onClick={() => onNavigate("ml")}>Open ML Studio</button>
            </div>

            {data.ml_snapshot?.next_month_forecast ? (
              <div className="alert alert-info" style={{ marginBottom: 10 }}>
                <div>
                  <strong>Next Month Expense Forecast ({data.ml_snapshot.next_month_forecast.period}):</strong>{" "}
                  {formatINR(data.ml_snapshot.next_month_forecast.predicted_expense)}
                  <div style={{ fontSize: "0.78rem", marginTop: 2 }}>
                    Range: {formatINR(data.ml_snapshot.next_month_forecast.lower_bound)} – {formatINR(data.ml_snapshot.next_month_forecast.upper_bound)} • Est. Net GST: {formatINR(data.ml_snapshot.projected_net_gst || 0)}
                  </div>
                </div>
              </div>
            ) : (
              <div className="alert alert-info">Record more expenses to unlock ML forecasts.</div>
            )}

            {k.anomaly_alerts > 0 ? (
              <div className="alert alert-warn">
                <AlertTriangle size={18} style={{ flexShrink: 0 }} />
                <div>
                  <strong>{k.anomaly_alerts} expense anomaly alert(s)</strong> flagged by IsolationForest (unusual spikes, duplicate bills, or GST mismatches).
                </div>
              </div>
            ) : (
              <div className="alert alert-success">All recorded expenses look normal with no ML anomaly flags.</div>
            )}
          </div>

          <div>
            <h4 style={{ margin: "6px 0 8px", fontSize: "0.86rem", color: "var(--text-muted)" }}>Top Spend Categories</h4>
            <div style={{ display: "grid", gap: 8 }}>
              {data.expense_by_category.slice(0, 4).map((cat) => (
                <div key={cat.category}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem", marginBottom: 3 }}>
                    <span style={{ fontWeight: 600 }}>{cat.category}</span>
                    <span>{formatINR(cat.total_amount)} ({cat.share_pct}%)</span>
                  </div>
                  <div style={{ height: 7, background: "var(--surface-alt)", borderRadius: 99, overflow: "hidden" }}>
                    <div style={{ width: `${Math.min(100, cat.share_pct)}%`, height: "100%", background: "#0f766e" }} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Payment Reminders */}
      <div className="grid-2">
        <div className="card">
          <h3 style={{ margin: "0 0 12px", fontSize: "1rem", fontWeight: 700, display: "flex", alignItems: "center", gap: 7 }}>
            <BellRing size={17} color="#d97706" /> Customer Payment Reminders
          </h3>
          {data.reminders.receivables.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: "0.86rem" }}>All customer invoices are paid!</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Invoice</th><th>Customer</th><th>Due</th><th className="text-right">Amount</th><th>Status</th></tr>
                </thead>
                <tbody>
                  {data.reminders.receivables.map((r) => (
                    <tr key={r.id}>
                      <td><strong>{r.invoice_number}</strong></td>
                      <td>{r.customer_name}</td>
                      <td>{r.due_date || "—"}</td>
                      <td className="text-right">{formatINR(r.amount)}</td>
                      <td><span className={`badge ${r.status === "overdue" ? "badge-red" : "badge-amber"}`}>{r.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          <h3 style={{ margin: "0 0 12px", fontSize: "1rem", fontWeight: 700 }}>Pending Supplier Bills</h3>
          {data.reminders.payables.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: "0.86rem" }}>No unpaid supplier bills.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Date</th><th>Supplier</th><th>Category</th><th className="text-right">Amount</th></tr>
                </thead>
                <tbody>
                  {data.reminders.payables.map((p) => (
                    <tr key={p.id}>
                      <td>{p.expense_date}</td>
                      <td><strong>{p.supplier_name}</strong></td>
                      <td>{p.category}</td>
                      <td className="text-right">{formatINR(p.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
