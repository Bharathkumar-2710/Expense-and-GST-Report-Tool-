import React, { useEffect, useRef, useState } from "react";
import { Building2, CheckCircle2, Lock, RefreshCw, Sparkles, WifiOff } from "lucide-react";
import { apiFetch } from "../api/client";
import { INDIAN_STATES } from "../constants/indianStates";

export default function AuthPage({ onAuthSuccess }) {
  const [mode, setMode] = useState("login");
  const [states, setStates] = useState(INDIAN_STATES);
  const [backendStatus, setBackendStatus] = useState("checking"); // checking | online | offline
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const retryTimerRef = useRef(null);

  const [loginForm, setLoginForm] = useState({ email: "", password: "" });
  const [regForm, setRegForm] = useState({
    full_name: "",
    email: "",
    password: "",
    business_name: "",
    gstin: "",
    address: "",
    state_code: "27",
    phone: "",
  });

  const checkBackendAndMetadata = async (attempt = 0) => {
    if (retryTimerRef.current) {
      clearTimeout(retryTimerRef.current);
      retryTimerRef.current = null;
    }
    if (attempt === 0) setBackendStatus("checking");
    try {
      const res = await apiFetch("/api/auth/metadata");
      if (res?.states?.length) {
        setStates(res.states);
      }
      setBackendStatus("online");
    } catch {
      // Auto-retry up to 10 times (20s) while Python/ML engine finishes cold boot
      if (attempt < 10) {
        setBackendStatus("checking");
        retryTimerRef.current = setTimeout(() => checkBackendAndMetadata(attempt + 1), 2000);
      } else {
        setBackendStatus("offline");
      }
    }
  };

  useEffect(() => {
    checkBackendAndMetadata(0);
    return () => {
      if (retryTimerRef.current) clearTimeout(retryTimerRef.current);
    };
  }, []);

  const handleLogin = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const data = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify(loginForm),
      });
      onAuthSuccess(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const quickDemoLogin = async (email) => {
    setError("");
    setLoading(true);
    try {
      const data = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password: "Demo@1234" }),
      });
      onAuthSuccess(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const data = await apiFetch("/api/auth/register", {
        method: "POST",
        body: JSON.stringify(regForm),
      });
      onAuthSuccess(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 18, background: "linear-gradient(135deg, #0f172a 0%, #134e4a 100%)" }}>
      <div className="card" style={{ width: "100%", maxWidth: 520, padding: 28 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div className="brand-icon" style={{ width: 44, height: 44, fontSize: "1.05rem" }}>VP</div>
            <div>
              <h1 style={{ margin: 0, fontSize: "1.35rem", fontWeight: 800 }}>VyaparPulse</h1>
              <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>
                Simple GST Invoicing, Bill OCR &amp; ML Expense Studio
              </p>
            </div>
          </div>

          {backendStatus === "online" ? (
            <span className="badge badge-green" title="FastAPI server connected">
              <CheckCircle2 size={12} /> API Ready
            </span>
          ) : backendStatus === "checking" ? (
            <span className="badge badge-blue">Starting API...</span>
          ) : (
            <button type="button" className="btn btn-sm btn-secondary" onClick={() => checkBackendAndMetadata(0)} title="Retry backend connection">
              <WifiOff size={12} color="#dc2626" /> Retry API
            </button>
          )}
        </div>

        {backendStatus === "offline" && (
          <div className="alert alert-warn" style={{ marginBottom: 14, fontSize: "0.8rem" }}>
            <div style={{ flex: 1 }}>
              <strong>Backend API is not running on port 8000.</strong> Run{" "}
              <code>.\start.ps1</code> (or{" "}
              <code>.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000</code>), then click{" "}
              <strong>Retry API</strong>.
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => checkBackendAndMetadata(0)}>
              <RefreshCw size={12} />
            </button>
          </div>
        )}

        <div style={{ display: "flex", gap: 8, marginBottom: 18, background: "var(--surface-alt)", padding: 4, borderRadius: 10 }}>
          <button
            type="button"
            className="btn"
            style={{
              flex: 1,
              background: mode === "login" ? "#fff" : "transparent",
              boxShadow: mode === "login" ? "var(--shadow)" : "none",
            }}
            onClick={() => { setMode("login"); setError(""); }}
          >
            Sign In
          </button>
          <button
            type="button"
            className="btn"
            style={{
              flex: 1,
              background: mode === "register" ? "#fff" : "transparent",
              boxShadow: mode === "register" ? "var(--shadow)" : "none",
            }}
            onClick={() => { setMode("register"); setError(""); }}
          >
            Register Business
          </button>
        </div>

        {error && <div className="alert alert-danger" style={{ marginBottom: 14 }}>{error}</div>}

        {mode === "login" ? (
          <form onSubmit={handleLogin} style={{ display: "grid", gap: 13 }}>
            <div>
              <label className="label">Email Address</label>
              <input
                className="input"
                type="email"
                required
                placeholder="you@yourbusiness.in"
                value={loginForm.email}
                onChange={(e) => setLoginForm({ ...loginForm, email: e.target.value })}
              />
            </div>
            <div>
              <label className="label">Password</label>
              <input
                className="input"
                type="password"
                required
                placeholder="Enter password"
                value={loginForm.password}
                onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })}
              />
            </div>
            <button className="btn btn-primary" type="submit" disabled={loading || backendStatus === "offline"}>
              <Lock size={15} /> {loading ? "Signing in..." : "Sign In"}
            </button>

            <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14, marginTop: 4 }}>
              <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", fontWeight: 600, marginBottom: 8, display: "flex", alignItems: "center", gap: 5 }}>
                <Sparkles size={14} color="#0f766e" /> Try Instant Demo Workspace (8 months GST &amp; ML data)
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => quickDemoLogin("owner@sharmatech.in")} disabled={loading || backendStatus === "offline"}>
                  Demo Owner
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => quickDemoLogin("ca@sharmatech.in")} disabled={loading || backendStatus === "offline"}>
                  Demo Accountant
                </button>
              </div>
            </div>
          </form>
        ) : (
          <form onSubmit={handleRegister} style={{ display: "grid", gap: 11 }}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div>
                <label className="label">Your Full Name *</label>
                <input className="input" required placeholder="e.g. Amit Verma" value={regForm.full_name} onChange={(e) => setRegForm({ ...regForm, full_name: e.target.value })} />
              </div>
              <div>
                <label className="label">Phone (Optional)</label>
                <input className="input" placeholder="+91 98XXXXXXXX" value={regForm.phone} onChange={(e) => setRegForm({ ...regForm, phone: e.target.value })} />
              </div>
            </div>
            <div>
              <label className="label">Business / Legal Name *</label>
              <input className="input" required placeholder="e.g. Verma Traders Pvt Ltd" value={regForm.business_name} onChange={(e) => setRegForm({ ...regForm, business_name: e.target.value })} />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div>
                <label className="label">GSTIN (15-character) *</label>
                <input
                  className="input"
                  required
                  maxLength={15}
                  placeholder="27AABCU9603R1ZM"
                  value={regForm.gstin}
                  onChange={(e) => {
                    const g = e.target.value.toUpperCase();
                    const prefix = g.slice(0, 2);
                    const matched = states.find((s) => s.code === prefix);
                    setRegForm({ ...regForm, gstin: g, state_code: matched ? prefix : regForm.state_code });
                  }}
                />
              </div>
              <div>
                <label className="label">Business State (GST Code) *</label>
                <select className="select" required value={regForm.state_code} onChange={(e) => setRegForm({ ...regForm, state_code: e.target.value })}>
                  {states.map((s) => (
                    <option key={s.code} value={s.code}>{s.code} - {s.name}</option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className="label">Business Address *</label>
              <input className="input" required placeholder="Shop / Office No, Street, City, PIN" value={regForm.address} onChange={(e) => setRegForm({ ...regForm, address: e.target.value })} />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div>
                <label className="label">Work Email *</label>
                <input className="input" type="email" required placeholder="owner@company.in" value={regForm.email} onChange={(e) => setRegForm({ ...regForm, email: e.target.value })} />
              </div>
              <div>
                <label className="label">Password (min 6 chars) *</label>
                <input className="input" type="password" minLength={6} required placeholder="••••••" value={regForm.password} onChange={(e) => setRegForm({ ...regForm, password: e.target.value })} />
              </div>
            </div>
            <button className="btn btn-primary" type="submit" disabled={loading || backendStatus === "offline"}>
              <Building2 size={15} /> {loading ? "Creating workspace..." : "Create Business Account"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
