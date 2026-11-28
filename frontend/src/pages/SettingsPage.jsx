import React, { useEffect, useState } from "react";
import { Download, HardDriveDownload, ShieldCheck, UserPlus } from "lucide-react";
import { apiFetch, downloadFile } from "../api/client";

export default function SettingsPage({ user, business, onBusinessUpdated }) {
  const [team, setTeam] = useState([]);
  const [backups, setBackups] = useState([]);
  const [bizForm, setBizForm] = useState({
    name: business?.name || "",
    gstin: business?.gstin || "",
    address: business?.address || "",
    invoice_prefix: business?.invoice_prefix || "INV",
    tax_notes: business?.tax_notes || "",
  });
  const [invite, setInvite] = useState({ full_name: "", email: "", password: "", role: "accountant" });
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const isOwner = user?.role === "owner";

  const loadAll = async () => {
    try {
      const members = await apiFetch("/api/auth/team");
      setTeam(members);
      if (isOwner) {
        const bks = await apiFetch("/api/backups");
        setBackups(bks);
      }
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const saveBusiness = async (e) => {
    e.preventDefault();
    setMsg("");
    setError("");
    try {
      const updated = await apiFetch("/api/auth/business", {
        method: "PUT",
        body: JSON.stringify(bizForm),
      });
      onBusinessUpdated(updated);
      setMsg("Business profile & encrypted tax notes saved.");
    } catch (err) {
      setError(err.message);
    }
  };

  const inviteMember = async (e) => {
    e.preventDefault();
    setMsg("");
    setError("");
    try {
      await apiFetch("/api/auth/team", { method: "POST", body: JSON.stringify(invite) });
      setInvite({ full_name: "", email: "", password: "", role: "accountant" });
      setMsg("Team member added.");
      loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const runBackup = async () => {
    setMsg("");
    try {
      await apiFetch("/api/backups/run", { method: "POST" });
      setMsg("Encrypted backup created successfully.");
      loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div>
        <h2 style={{ margin: 0, fontSize: "1.3rem", fontWeight: 800 }}>Business Settings, Team Roles &amp; Daily Backups</h2>
        <p style={{ margin: "2px 0 0", color: "var(--text-muted)", fontSize: "0.85rem" }}>
          Manage GSTIN profile, multi-user accountant access, and encrypted automated daily backups.
        </p>
      </div>

      {msg && <div className="alert alert-success">{msg}</div>}
      {error && <div className="alert alert-danger">{error}</div>}

      <div className="grid-2">
        <div className="card">
          <h3 style={{ margin: "0 0 12px", fontSize: "1rem", fontWeight: 700, display: "flex", alignItems: "center", gap: 7 }}>
            <ShieldCheck size={18} color="#0f766e" /> Business Profile (Encrypted Notes)
          </h3>
          <form onSubmit={saveBusiness} style={{ display: "grid", gap: 10 }}>
            <div>
              <label className="label">Business Name</label>
              <input className="input" disabled={!isOwner} value={bizForm.name} onChange={(e) => setBizForm({ ...bizForm, name: e.target.value })} />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div>
                <label className="label">GSTIN</label>
                <input className="input" disabled={!isOwner} value={bizForm.gstin} onChange={(e) => setBizForm({ ...bizForm, gstin: e.target.value.toUpperCase() })} />
              </div>
              <div>
                <label className="label">Invoice Prefix</label>
                <input className="input" disabled={!isOwner} value={bizForm.invoice_prefix} onChange={(e) => setBizForm({ ...bizForm, invoice_prefix: e.target.value.toUpperCase() })} />
              </div>
            </div>
            <div>
              <label className="label">Address</label>
              <input className="input" disabled={!isOwner} value={bizForm.address} onChange={(e) => setBizForm({ ...bizForm, address: e.target.value })} />
            </div>
            <div>
              <label className="label">CA / Tax Notes (Fernet Encrypted at Rest)</label>
              <textarea className="textarea" rows={2} disabled={!isOwner} value={bizForm.tax_notes} onChange={(e) => setBizForm({ ...bizForm, tax_notes: e.target.value })} />
            </div>
            {isOwner ? (
              <button className="btn btn-primary" type="submit">Save Business Settings</button>
            ) : (
              <div className="alert alert-info">Only the business owner can modify business profile or backups.</div>
            )}
          </form>
        </div>

        <div className="card" style={{ display: "grid", gap: 12 }}>
          <h3 style={{ margin: 0, fontSize: "1rem", fontWeight: 700, display: "flex", alignItems: "center", gap: 7 }}>
            <UserPlus size={18} color="#0f766e" /> Team Access (Owner &amp; Accountant Roles)
          </h3>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Name</th><th>Role</th><th>Status</th></tr></thead>
              <tbody>
                {team.map((m) => (
                  <tr key={m.id}>
                    <td><strong>{m.full_name}</strong><div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>{m.email}</div></td>
                    <td><span className="badge badge-blue">{m.role}</span></td>
                    <td>
                      <span className={`badge ${m.is_active ? "badge-green" : "badge-red"}`}>
                        {m.is_active ? "Active" : "Disabled"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {isOwner && (
            <form onSubmit={inviteMember} style={{ display: "grid", gap: 8, borderTop: "1px solid var(--border)", paddingTop: 12 }}>
              <div style={{ fontWeight: 700, fontSize: "0.86rem" }}>Add Accountant / Co-Owner</div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <input className="input" required placeholder="Full Name" value={invite.full_name} onChange={(e) => setInvite({ ...invite, full_name: e.target.value })} />
                <select className="select" value={invite.role} onChange={(e) => setInvite({ ...invite, role: e.target.value })}>
                  <option value="accountant">Accountant</option>
                  <option value="owner">Co-Owner</option>
                </select>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <input className="input" type="email" required placeholder="Email" value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} />
                <input className="input" type="password" minLength={6} required placeholder="Password" value={invite.password} onChange={(e) => setInvite({ ...invite, password: e.target.value })} />
              </div>
              <button className="btn btn-secondary" type="submit">Add Team Member</button>
            </form>
          )}
        </div>
      </div>

      {isOwner && (
        <div className="card" style={{ display: "grid", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
            <div>
              <h3 style={{ margin: 0, fontSize: "1rem", fontWeight: 700, display: "flex", alignItems: "center", gap: 7 }}>
                <HardDriveDownload size={18} color="#0f766e" /> Automated Daily Encrypted Backups
              </h3>
              <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                Gzipped &amp; Fernet-encrypted full workspace snapshots retained automatically every 24 hours.
              </div>
            </div>
            <button className="btn btn-primary" onClick={runBackup}>Run Backup Now</button>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Backup File</th><th>Type</th><th>Size</th><th>Created</th><th className="text-right">Download</th></tr></thead>
              <tbody>
                {backups.map((b) => (
                  <tr key={b.id}>
                    <td><strong>{b.filename}</strong></td>
                    <td><span className="badge badge-slate">{b.backup_type}</span></td>
                    <td>{(b.file_size_bytes / 1024).toFixed(1)} KB</td>
                    <td>{new Date(b.created_at).toLocaleString()}</td>
                    <td className="text-right">
                      <div style={{ display: "inline-flex", gap: 6 }}>
                        <button className="btn btn-secondary btn-sm" onClick={() => downloadFile(`/api/backups/${b.id}/download`, b.filename)}>
                          <Download size={13} /> Encrypted
                        </button>
                        <button className="btn btn-secondary btn-sm" onClick={() => downloadFile(`/api/backups/${b.id}/download?decrypt_json=true`, `${b.filename}.json`)}>
                          JSON
                        </button>
                      </div>
                    </td>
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
