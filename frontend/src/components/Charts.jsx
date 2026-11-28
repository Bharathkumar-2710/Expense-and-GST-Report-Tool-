import React from "react";
import { formatINR } from "../api/client";

export function RevenueExpenseChart({ data = [] }) {
  if (!data.length) {
    return <p style={{ color: "var(--text-muted)", fontSize: "0.88rem" }}>No monthly trend data yet.</p>;
  }
  const maxVal = Math.max(
    1,
    ...data.flatMap((d) => [Number(d.revenue || 0), Number(d.expenses || 0)])
  );

  return (
    <div style={{ width: "100%", overflowX: "auto" }}>
      <div style={{ display: "flex", gap: 16, marginBottom: 12, fontSize: "0.8rem", fontWeight: 600 }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 10, height: 10, borderRadius: 3, background: "#0f766e" }} /> Sales (Excl. GST)
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 10, height: 10, borderRadius: 3, background: "#f59e0b" }} /> Expenses (Excl. GST)
        </span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${data.length}, minmax(36px, 1fr))`, gap: 8, alignItems: "end", height: 180, paddingTop: 12 }}>
        {data.map((d) => {
          const revH = Math.max(3, Math.round((Number(d.revenue || 0) / maxVal) * 140));
          const expH = Math.max(3, Math.round((Number(d.expenses || 0) / maxVal) * 140));
          return (
            <div key={d.label} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }} title={`${d.label}: Sales ${formatINR(d.revenue)} | Expenses ${formatINR(d.expenses)}`}>
              <div style={{ display: "flex", alignItems: "flex-end", gap: 3, height: 145 }}>
                <div style={{ width: 11, height: revH, background: "#0f766e", borderRadius: "4px 4px 0 0" }} />
                <div style={{ width: 11, height: expH, background: "#f59e0b", borderRadius: "4px 4px 0 0" }} />
              </div>
              <span style={{ fontSize: "0.7rem", color: "var(--text-muted)", fontWeight: 600 }}>
                {d.label.split(" ")[0]}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ForecastChart({ history = [], forecast = [] }) {
  const combined = [
    ...history.map((h) => ({ label: h.period, actual: h.actual_expense, pred: null, low: null, high: null })),
    ...forecast.map((f) => ({
      label: f.period,
      actual: null,
      pred: f.predicted_expense,
      low: f.lower_bound,
      high: f.upper_bound,
    })),
  ];

  if (!combined.length) {
    return <p style={{ color: "var(--text-muted)", fontSize: "0.88rem" }}>Not enough expense history to plot forecast.</p>;
  }

  const width = 680;
  const height = 220;
  const padL = 56;
  const padR = 20;
  const padT = 18;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxY = Math.max(
    1,
    ...combined.map((c) => Math.max(c.actual || 0, c.high || 0, c.pred || 0))
  ) * 1.1;

  const xAt = (i) => padL + (combined.length === 1 ? plotW / 2 : (i / (combined.length - 1)) * plotW);
  const yAt = (v) => padT + plotH - (v / maxY) * plotH;

  const actualPts = combined
    .map((c, i) => (c.actual !== null ? `${xAt(i)},${yAt(c.actual)}` : null))
    .filter(Boolean);

  const lastActualIdx = combined.reduce((acc, c, i) => (c.actual !== null ? i : acc), -1);
  const predPts = combined
    .map((c, i) => {
      if (i === lastActualIdx && c.actual !== null) return `${xAt(i)},${yAt(c.actual)}`;
      if (c.pred !== null) return `${xAt(i)},${yAt(c.pred)}`;
      return null;
    })
    .filter(Boolean);

  const forecastIndices = combined
    .map((c, i) => (c.pred !== null ? i : -1))
    .filter((i) => i >= 0);

  let bandPolygon = "";
  if (forecastIndices.length) {
    const upper = forecastIndices.map((i) => `${xAt(i)},${yAt(combined[i].high)}`);
    const lower = [...forecastIndices].reverse().map((i) => `${xAt(i)},${yAt(combined[i].low)}`);
    bandPolygon = [...upper, ...lower].join(" ");
  }

  return (
    <div style={{ width: "100%", overflowX: "auto" }}>
      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: "100%", minWidth: 480, height: "auto" }}>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const val = maxY * t;
          const y = yAt(val);
          return (
            <g key={t}>
              <line x1={padL} y1={y} x2={width - padR} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" />
              <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="#64748b">
                ₹{Math.round(val / 1000)}k
              </text>
            </g>
          );
        })}

        {bandPolygon && <polygon points={bandPolygon} fill="rgba(217, 119, 6, 0.16)" />}
        {actualPts.length > 1 && (
          <polyline fill="none" stroke="#0f766e" strokeWidth="2.8" points={actualPts.join(" ")} />
        )}
        {predPts.length > 1 && (
          <polyline fill="none" stroke="#d97706" strokeWidth="2.8" strokeDasharray="6 4" points={predPts.join(" ")} />
        )}

        {combined.map((c, i) => {
          const val = c.actual !== null ? c.actual : c.pred;
          const color = c.actual !== null ? "#0f766e" : "#d97706";
          return (
            <g key={c.label}>
              <circle cx={xAt(i)} cy={yAt(val)} r="4" fill={color}>
                <title>{`${c.label}: ${formatINR(val)}`}</title>
              </circle>
              <text x={xAt(i)} y={height - 10} textAnchor="middle" fontSize="9.5" fill="#64748b">
                {c.label.split(" ")[0]}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
