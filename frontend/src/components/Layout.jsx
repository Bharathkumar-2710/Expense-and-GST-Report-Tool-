import React, { useState } from "react";
import {
  BarChart3,
  BrainCircuit,
  FileSpreadsheet,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Receipt,
  Settings,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "invoices", label: "Sales Invoices", icon: FileText },
  { id: "expenses", label: "Purchases & Bills", icon: Receipt },
  { id: "gst", label: "GST Reports", icon: FileSpreadsheet },
  { id: "pnl", label: "Expense & P&L", icon: BarChart3 },
  { id: "ml", label: "ML Insights", icon: BrainCircuit },
  { id: "catalog", label: "Parties & Items", icon: Package },
  { id: "settings", label: "Business & Backup", icon: Settings },
];

const MOBILE_TABS = ["dashboard", "invoices", "expenses", "gst", "ml"];

export default function Layout({ activePage, onNavigate, user, business, onLogout, children }) {
  const [drawerOpen, setDrawerOpen] = useState(false);

  const selectPage = (id) => {
    onNavigate(id);
    setDrawerOpen(false);
  };

  return (
    <div className="app-shell">
      <aside className={`sidebar ${drawerOpen ? "open" : ""}`}>
        <div className="brand" style={{ justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 11 }}>
            <div className="brand-icon">VP</div>
            <div>
              <div className="brand-title">VyaparPulse</div>
              <div className="brand-sub">Smart GST &amp; ML Studio</div>
            </div>
          </div>
          <button
            className="btn btn-sm mobile-menu-btn"
            style={{ background: "transparent", color: "#cbd5e1", padding: 4 }}
            onClick={() => setDrawerOpen(false)}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="nav-list">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                className={`nav-item ${activePage === item.id ? "active" : ""}`}
                onClick={() => selectPage(item.id)}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div style={{ fontWeight: 700, color: "#fff", marginBottom: 2 }}>{user?.full_name}</div>
          <div style={{ color: "#94a3b8", fontSize: "0.75rem", marginBottom: 10 }}>
            {user?.role === "owner" ? "Business Owner" : "Accountant"} • {business?.state_code}-{business?.state}
          </div>
          <button
            className="btn btn-sm"
            style={{ width: "100%", background: "rgba(255,255,255,0.08)", color: "#f8fafc" }}
            onClick={onLogout}
          >
            <LogOut size={14} /> Sign Out
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <button
              className="btn btn-secondary btn-sm mobile-menu-btn"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open menu"
            >
              <Menu size={18} />
            </button>
            <div>
              <div style={{ fontWeight: 800, fontSize: "1rem" }}>{business?.name}</div>
              <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                GSTIN: <strong>{business?.gstin}</strong> • {business?.state}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span className="badge badge-green">
              {user?.role === "owner" ? "Owner Access" : "Accountant Access"}
            </span>
          </div>
        </header>

        <main className="page-content">{children}</main>
      </div>

      <nav className="mobile-bottom-nav">
        {NAV_ITEMS.filter((i) => MOBILE_TABS.includes(i.id)).map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              className={`mobile-tab ${activePage === item.id ? "active" : ""}`}
              onClick={() => selectPage(item.id)}
            >
              <Icon size={18} />
              <span>{item.label.split(" ")[0]}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
