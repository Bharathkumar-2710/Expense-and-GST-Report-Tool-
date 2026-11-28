import React, { useEffect, useState } from "react";
import { AlertTriangle, BrainCircuit, RefreshCw, Sparkles } from "lucide-react";
import { apiFetch, formatINR } from "../api/client";
import { ForecastChart } from "../components/Charts";

export default function MlInsightsPage() {
  const [forecast, setForecast] = useState(null);
  const [anomalies, setAnomalies] = useState(null);
  const [metrics, setMetrics] = useState(null);
  const [retrainMsg, setRetrainMsg] = useState("");
  const [testText, setTestText] = useState("AWS cloud hosting monthly server renewal");
  const [testResult, setTestResult] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadAll = async (rescan = false) => {
    setLoading(true);
    try {
      const [fc, an, mt] = await Promise.all([
        apiFetch("/api/ml/forecast?horizon_months=3"),
        apiFetch(`/api/ml/anomalies?rescan=${rescan}`),
        apiFetch("/api/ml/categorizer-metrics"),
      ]);
      setForecast(fc);
      setAnomalies(an);
      setMetrics(mt);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll(false);
  }, []);

  const handleRetrain = async () => {
    const res = await apiFetch("/api/ml/retrain-categorizer", { method: "POST" });
    setRetrainMsg(res.message);
    setMetrics(res.metrics);
  };

  const handleTestPredict = async (e) => {
    e.preventDefault();
    if (!testText.trim()) return;
    const res = await apiFetch("/api/ml/categorize", {
      method: "POST",
      body: JSON.stringify({ description: testText }),
    });
    setTestResult(res);
  };

  if (loading && !forecast) return <div className="card">Running scikit-learn ML pipelines...</div>;

  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem", fontWeight: 800, display: "flex", alignItems: "center", gap: 8 }}>
            <BrainCircuit size={22} color="#0f766e" /> Machine Learning Intelligence Studio
          </h2>
          <p style={{ margin: "2px 0 0", color: "var(--text-muted)", fontSize: "0.85rem" }}>
            Time-series expense forecasting, IsolationForest anomaly detection &amp; TF-IDF auto-categorizer.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className="btn btn-secondary" onClick={() => loadAll(true)}>
            <RefreshCw size={14} /> Re-scan Anomalies
          </button>
          <button className="btn btn-primary" onClick={handleRetrain}>
            <Sparkles size={14} /> Personalize ML Model
          </button>
        </div>
      </div>

      {retrainMsg && <div className="alert alert-success">{retrainMsg}</div>}

      {/* Forecast Card */}
      <div className="card" style={{ display: "grid", gap: 14 }}>
        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
          <div>
            <h3 style={{ margin: 0, fontSize: "1.02rem", fontWeight: 700 }}>3-Month Expense &amp; ITC Cashflow Forecast</h3>
            <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
              Model: <strong>{forecast?.model || "Ensemble"}</strong> • Backtest MAE: {formatINR(forecast?.metrics?.mae || 0)} • RMSE: {formatINR(forecast?.metrics?.rmse || 0)}
            </div>
          </div>
          {forecast?.projected_next_month_net_gst !== undefined && (
            <span className="badge badge-blue">Est. Next Month Net GST: {formatINR(forecast.projected_next_month_net_gst)}</span>
          )}
        </div>

        <ForecastChart history={forecast?.history || []} forecast={forecast?.forecast || []} />

        {forecast?.forecast?.length > 0 && (
          <div className="grid-3">
            {forecast.forecast.map((f) => (
              <div key={f.period} style={{ padding: 12, borderRadius: 10, background: "var(--surface-alt)" }}>
                <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", fontWeight: 700 }}>{f.period} Forecast</div>
                <div style={{ fontSize: "1.2rem", fontWeight: 800, margin: "4px 0" }}>{formatINR(f.predicted_expense)}</div>
                <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>
                  90% CI: {formatINR(f.lower_bound)} – {formatINR(f.upper_bound)}<br />
                  Est. Input ITC: {formatINR(f.projected_itc)}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="grid-2">
        {/* Anomaly Detector */}
        <div className="card" style={{ display: "grid", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h3 style={{ margin: 0, fontSize: "1rem", fontWeight: 700, display: "flex", alignItems: "center", gap: 7 }}>
              <AlertTriangle size={18} color="#d97706" /> IsolationForest Anomaly Alerts
            </h3>
            <span className="badge badge-amber">{anomalies?.flagged_count || 0} of {anomalies?.total_checked || 0} flagged</span>
          </div>

          {!anomalies?.anomalies?.length ? (
            <div className="alert alert-success">No unusual spend spikes, duplicates, or GST mismatches detected.</div>
          ) : (
            <div style={{ display: "grid", gap: 9 }}>
              {anomalies.anomalies.map((a) => (
                <div key={a.expense_id} style={{ border: "1px solid #fde68a", background: "#fffbeb", borderRadius: 10, padding: 11 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700, fontSize: "0.88rem" }}>
                    <span>{a.supplier_name} • {a.category}</span>
                    <span>{formatINR(a.total_amount)}</span>
                  </div>
                  <div style={{ fontSize: "0.78rem", color: "#92400e", marginTop: 4 }}>{a.reason_summary}</div>
                  <div style={{ fontSize: "0.72rem", color: "var(--text-muted)", marginTop: 3 }}>
                    Date: {a.expense_date} • Severity: {a.severity.toUpperCase()}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Live ML Categorizer Sandbox + Model Metrics */}
        <div className="card" style={{ display: "grid", gap: 12 }}>
          <div>
            <h3 style={{ margin: 0, fontSize: "1rem", fontWeight: 700 }}>ML Expense Auto-Categorizer</h3>
            <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: 3 }}>
              TF-IDF + LogisticRegression • CV Accuracy: <strong>{Math.round((metrics?.cv_accuracy || 0) * 100)}%</strong> • Macro F1: <strong>{Math.round((metrics?.cv_f1_macro || 0) * 100)}%</strong> • Samples: {metrics?.training_samples}
            </div>
          </div>

          <form onSubmit={handleTestPredict} style={{ display: "flex", gap: 8 }}>
            <input className="input" value={testText} onChange={(e) => setTestText(e.target.value)} placeholder="Type any bill item or vendor..." />
            <button className="btn btn-primary" type="submit">Test ML</button>
          </form>

          {testResult && (
            <div style={{ background: "var(--surface-alt)", padding: 12, borderRadius: 10, display: "grid", gap: 6 }}>
              <div style={{ fontWeight: 700 }}>
                Predicted: <span style={{ color: "#0f766e" }}>{testResult.predicted_category}</span> ({Math.round(testResult.confidence * 100)}%)
              </div>
              {testResult.trigger_keywords?.length > 0 && (
                <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  Trigger keywords: {testResult.trigger_keywords.join(", ")}
                </div>
              )}
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 2 }}>
                {testResult.top_predictions.map((tp) => (
                  <span key={tp.category} className="badge badge-slate">
                    {tp.category}: {Math.round(tp.confidence * 100)}%
                  </span>
                ))}
              </div>
            </div>
          )}

          {forecast?.category_forecasts?.length > 0 && (
            <div>
              <h4 style={{ margin: "6px 0 8px", fontSize: "0.86rem", color: "var(--text-muted)" }}>Next-Month Category Projections</h4>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Category</th><th className="text-right">Monthly Avg</th><th className="text-right">Forecast</th><th className="text-right">Trend</th></tr>
                  </thead>
                  <tbody>
                    {forecast.category_forecasts.map((cf) => (
                      <tr key={cf.category}>
                        <td>{cf.category}</td>
                        <td className="text-right">{formatINR(cf.monthly_avg)}</td>
                        <td className="text-right"><strong>{formatINR(cf.next_month_forecast)}</strong></td>
                        <td className="text-right">
                          <span className={`badge ${cf.trend_pct > 8 ? "badge-amber" : "badge-green"}`}>
                            {cf.trend_pct >= 0 ? "+" : ""}{cf.trend_pct}%
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
