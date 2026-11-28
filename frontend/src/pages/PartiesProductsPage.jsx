import React, { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { apiFetch, formatINR } from "../api/client";
import { INDIAN_STATES } from "../constants/indianStates";

export default function PartiesProductsPage() {
  const [tab, setTab] = useState("parties");
  const [parties, setParties] = useState([]);
  const [products, setProducts] = useState([]);
  const [states, setStates] = useState(INDIAN_STATES);
  const [error, setError] = useState("");

  const [partyForm, setPartyForm] = useState({
    name: "", party_type: "customer", gstin: "", phone: "", email: "", address: "", state_code: "27",
  });
  const [prodForm, setProdForm] = useState({
    name: "", item_type: "goods", hsn_sac: "998314", unit: "PCS", price: "", gst_rate: 18, description: "",
  });

  const loadAll = async () => {
    try {
      const [pt, pr, meta] = await Promise.all([
        apiFetch("/api/parties"),
        apiFetch("/api/products"),
        apiFetch("/api/auth/metadata"),
      ]);
      setParties(pt);
      setProducts(pr);
      setStates(meta.states || []);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const addParty = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/parties", {
        method: "POST",
        body: JSON.stringify({ ...partyForm, gstin: partyForm.gstin || null, email: partyForm.email || null }),
      });
      setPartyForm({ name: "", party_type: "customer", gstin: "", phone: "", email: "", address: "", state_code: "27" });
      loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const addProduct = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/products", {
        method: "POST",
        body: JSON.stringify({ ...prodForm, price: Number(prodForm.price), gst_rate: Number(prodForm.gst_rate) }),
      });
      setProdForm({ name: "", item_type: "goods", hsn_sac: "998314", unit: "PCS", price: "", gst_rate: 18, description: "" });
      loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "1.3rem", fontWeight: 800 }}>Customers, Suppliers &amp; Products</h2>
          <p style={{ margin: "2px 0 0", color: "var(--text-muted)", fontSize: "0.85rem" }}>
            Save party GSTINs and HSN/SAC items once for quick 1-click GST invoicing.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className={`btn ${tab === "parties" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("parties")}>
            Customers &amp; Suppliers ({parties.length})
          </button>
          <button className={`btn ${tab === "products" ? "btn-primary" : "btn-secondary"}`} onClick={() => setTab("products")}>
            Products &amp; Services ({products.length})
          </button>
        </div>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      {tab === "parties" ? (
        <div className="grid-2">
          <div className="card">
            <h3 style={{ margin: "0 0 12px", fontSize: "1rem", fontWeight: 700 }}>Add Customer / Supplier</h3>
            <form onSubmit={addParty} style={{ display: "grid", gap: 10 }}>
              <input className="input" required placeholder="Business / Party Name *" value={partyForm.name} onChange={(e) => setPartyForm({ ...partyForm, name: e.target.value })} />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <select className="select" value={partyForm.party_type} onChange={(e) => setPartyForm({ ...partyForm, party_type: e.target.value })}>
                  <option value="customer">Customer</option>
                  <option value="supplier">Supplier</option>
                  <option value="both">Both</option>
                </select>
                <select className="select" value={partyForm.state_code} onChange={(e) => setPartyForm({ ...partyForm, state_code: e.target.value })}>
                  {states.map((s) => <option key={s.code} value={s.code}>{s.code} - {s.name}</option>)}
                </select>
              </div>
              <input className="input" maxLength={15} placeholder="GSTIN (Optional for B2C)" value={partyForm.gstin} onChange={(e) => setPartyForm({ ...partyForm, gstin: e.target.value.toUpperCase() })} />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <input className="input" placeholder="Phone" value={partyForm.phone} onChange={(e) => setPartyForm({ ...partyForm, phone: e.target.value })} />
                <input className="input" type="email" placeholder="Email" value={partyForm.email} onChange={(e) => setPartyForm({ ...partyForm, email: e.target.value })} />
              </div>
              <input className="input" placeholder="Address" value={partyForm.address} onChange={(e) => setPartyForm({ ...partyForm, address: e.target.value })} />
              <button className="btn btn-primary" type="submit"><Plus size={15} /> Save Party</button>
            </form>
          </div>

          <div className="card" style={{ padding: 0 }}>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Name</th><th>Type</th><th>GSTIN</th><th>State</th><th /></tr></thead>
                <tbody>
                  {parties.map((p) => (
                    <tr key={p.id}>
                      <td><strong>{p.name}</strong><div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>{p.phone || p.email || ""}</div></td>
                      <td><span className="badge badge-slate">{p.party_type}</span></td>
                      <td>{p.gstin || "Unregistered"}</td>
                      <td>{p.state_code}-{p.state}</td>
                      <td className="text-right">
                        <button className="btn btn-danger btn-sm" onClick={async () => { await apiFetch(`/api/parties/${p.id}`, { method: "DELETE" }); loadAll(); }}>
                          <Trash2 size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : (
        <div className="grid-2">
          <div className="card">
            <h3 style={{ margin: "0 0 12px", fontSize: "1rem", fontWeight: 700 }}>Add Product / Service</h3>
            <form onSubmit={addProduct} style={{ display: "grid", gap: 10 }}>
              <input className="input" required placeholder="Item / Service Name *" value={prodForm.name} onChange={(e) => setProdForm({ ...prodForm, name: e.target.value })} />
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <select className="select" value={prodForm.item_type} onChange={(e) => setProdForm({ ...prodForm, item_type: e.target.value })}>
                  <option value="goods">Goods (HSN)</option>
                  <option value="service">Service (SAC)</option>
                </select>
                <input className="input" required placeholder="HSN / SAC Code *" value={prodForm.hsn_sac} onChange={(e) => setProdForm({ ...prodForm, hsn_sac: e.target.value })} />
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10 }}>
                <input className="input" type="number" step="0.01" min="0" required placeholder="Unit Price *" value={prodForm.price} onChange={(e) => setProdForm({ ...prodForm, price: e.target.value })} />
                <select className="select" value={prodForm.gst_rate} onChange={(e) => setProdForm({ ...prodForm, gst_rate: Number(e.target.value) })}>
                  {[0, 5, 12, 18, 28].map((r) => <option key={r} value={r}>{r}% GST</option>)}
                </select>
                <input className="input" placeholder="Unit (PCS/HRS)" value={prodForm.unit} onChange={(e) => setProdForm({ ...prodForm, unit: e.target.value.toUpperCase() })} />
              </div>
              <button className="btn btn-primary" type="submit"><Plus size={15} /> Save Item</button>
            </form>
          </div>

          <div className="card" style={{ padding: 0 }}>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Item</th><th>HSN/SAC</th><th>GST</th><th className="text-right">Price</th><th /></tr></thead>
                <tbody>
                  {products.map((pr) => (
                    <tr key={pr.id}>
                      <td><strong>{pr.name}</strong><div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>{pr.item_type} • {pr.unit}</div></td>
                      <td>{pr.hsn_sac}</td>
                      <td><span className="badge badge-blue">{pr.gst_rate}%</span></td>
                      <td className="text-right">{formatINR(pr.price)}</td>
                      <td className="text-right">
                        <button className="btn btn-danger btn-sm" onClick={async () => { await apiFetch(`/api/products/${pr.id}`, { method: "DELETE" }); loadAll(); }}>
                          <Trash2 size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
