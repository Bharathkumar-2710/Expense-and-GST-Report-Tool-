import React, { useEffect, useState } from "react";
import { apiFetch, getToken, setToken } from "./api/client";
import Layout from "./components/Layout";
import AuthPage from "./pages/AuthPage";
import DashboardPage from "./pages/DashboardPage";
import InvoicesPage from "./pages/InvoicesPage";
import ExpensesPage from "./pages/ExpensesPage";
import GstReportsPage from "./pages/GstReportsPage";
import ExpenseReportsPage from "./pages/ExpenseReportsPage";
import MlInsightsPage from "./pages/MlInsightsPage";
import PartiesProductsPage from "./pages/PartiesProductsPage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  const [session, setSession] = useState(null);
  const [checking, setChecking] = useState(true);
  const [activePage, setActivePage] = useState("dashboard");

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setChecking(false);
      return;
    }
    apiFetch("/api/auth/me")
      .then((res) => setSession(res))
      .catch(() => setToken(null))
      .finally(() => setChecking(false));
  }, []);

  const handleAuthSuccess = (data) => {
    setToken(data.access_token);
    setSession({ user: data.user, business: data.business });
    setActivePage("dashboard");
  };

  const handleLogout = () => {
    setToken(null);
    setSession(null);
  };

  if (checking) {
    return (
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", fontWeight: 700 }}>
        Loading VyaparPulse...
      </div>
    );
  }

  if (!session) {
    return <AuthPage onAuthSuccess={handleAuthSuccess} />;
  }

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      user={session.user}
      business={session.business}
      onLogout={handleLogout}
    >
      {activePage === "dashboard" && <DashboardPage onNavigate={setActivePage} />}
      {activePage === "invoices" && <InvoicesPage business={session.business} />}
      {activePage === "expenses" && <ExpensesPage />}
      {activePage === "gst" && <GstReportsPage />}
      {activePage === "pnl" && <ExpenseReportsPage />}
      {activePage === "ml" && <MlInsightsPage />}
      {activePage === "catalog" && <PartiesProductsPage />}
      {activePage === "settings" && (
        <SettingsPage
          user={session.user}
          business={session.business}
          onBusinessUpdated={(biz) => setSession((s) => ({ ...s, business: biz }))}
        />
      )}
    </Layout>
  );
}
