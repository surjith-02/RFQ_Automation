import { useState, useEffect } from "react";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

interface RFQSummary {
  id: number;
  sender: string;
  subject: string;
  received_at: string;
  status: string;
  vessel_name?: string;
  rfq_reference?: string;
  attachment_count: number;
  item_count: number;
}

interface Attachment {
  id: number;
  filename: string;
  file_size: number;
}

interface RFQItem {
  id?: number;
  line_number: number;
  part_number?: string;
  description: string;
  quantity: number;
  unit?: string;
  comments?: string;
  matched_part_id?: number;
  match_type?: string;
  match_score?: number;
  price?: number;
  supplier?: string;
}

interface Quotation {
  id: number;
  quote_number: string;
  total_amount: number;
  status: string;
  created_at: string;
}

interface RFQDetail {
  id: number;
  sender: string;
  subject: string;
  body: string;
  received_at: string;
  status: string;
  vessel_name?: string;
  imo_number?: string;
  delivery_port?: string;
  deadline?: string;
  rfq_reference?: string;
  attachments: Attachment[];
  items: RFQItem[];
  quotations: Quotation[];
}

export default function App() {
  const [apiKey, setApiKey] = useState<string>(localStorage.getItem("rfq_api_key") || "");
  const [rfqs, setRfqs] = useState<RFQSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<RFQDetail | null>(null);
  const [activeTab, setActiveTab] = useState<"items" | "quotes" | "email">("items");
  
  // Edit states
  const [isEditingMetadata, setIsEditingMetadata] = useState(false);
  const [metadataForm, setMetadataForm] = useState({
    vessel_name: "",
    imo_number: "",
    delivery_port: "",
    deadline: "",
    rfq_reference: ""
  });
  
  const [isEditingItems, setIsEditingItems] = useState(false);
  const [itemsForm, setItemsForm] = useState<RFQItem[]>([]);
  
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(false);

  // Fetch RFQs when authenticated
  useEffect(() => {
    if (apiKey) {
      fetchRfqs();
    }
  }, [apiKey]);

  // Fetch detail when selected RFQ changes
  useEffect(() => {
    if (selectedId !== null && apiKey) {
      fetchRfqDetail(selectedId);
    } else {
      setDetail(null);
    }
  }, [selectedId, apiKey]);

  const fetchRfqs = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/rfqs`, {
        headers: { "X-API-KEY": apiKey }
      });
      if (res.status === 403) {
        handleLogout();
        alert("Session expired or invalid API key.");
        return;
      }
      const data = await res.json();
      setRfqs(Array.isArray(data) ? data : []);
    } catch (e) {
      console.error("Failed fetching RFQs:", e);
    }
  };

  const fetchRfqDetail = async (id: number) => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/rfqs/${id}`, {
        headers: { "X-API-KEY": apiKey }
      });
      if (res.status === 403) {
        handleLogout();
        alert("Session expired or invalid API key.");
        return;
      }
      const data = await res.json();
      setDetail(data);
      setMetadataForm({
        vessel_name: data.vessel_name || "",
        imo_number: data.imo_number || "",
        delivery_port: data.delivery_port || "",
        deadline: data.deadline || "",
        rfq_reference: data.rfq_reference || ""
      });
      setItemsForm(data.items || []);
      setIsEditingMetadata(false);
      setIsEditingItems(false);
    } catch (e) {
      console.error("Failed fetching RFQ detail:", e);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveMetadata = async () => {
    if (!selectedId) return;
    try {
      const res = await fetch(`${API_BASE}/api/rfqs/${selectedId}`, {
        method: "PUT",
        headers: { 
          "X-API-KEY": apiKey,
          "Content-Type": "application/json" 
        },
        body: JSON.stringify(metadataForm)
      });
      if (res.ok) {
        setIsEditingMetadata(false);
        fetchRfqs();
        fetchRfqDetail(selectedId);
      } else {
        alert("Failed to save metadata");
      }
    } catch (e) {
      console.error(e);
    }
  };

  const handleSaveItems = async () => {
    if (!selectedId) return;
    try {
      const sanitized = itemsForm.map(item => ({
        ...item,
        quantity: parseFloat(String(item.quantity)) || 0
      }));
      
      const res = await fetch(`${API_BASE}/api/rfqs/${selectedId}/items`, {
        method: "PUT",
        headers: { 
          "X-API-KEY": apiKey,
          "Content-Type": "application/json" 
        },
        body: JSON.stringify(sanitized)
      });
      if (res.ok) {
        setIsEditingItems(false);
        fetchRfqDetail(selectedId);
      } else {
        alert("Failed to save items");
      }
    } catch (e) {
      console.error(e);
    }
  };

  const handleItemChange = (index: number, field: keyof RFQItem, value: any) => {
    const updated = [...itemsForm];
    updated[index] = { ...updated[index], [field]: value };
    setItemsForm(updated);
  };

  const handleAddItem = () => {
    setItemsForm([
      ...itemsForm,
      {
        line_number: itemsForm.length + 1,
        description: "",
        quantity: 1,
        unit: "PCS",
        part_number: "",
        comments: ""
      }
    ]);
  };

  const handleRemoveItem = (index: number) => {
    const updated = itemsForm.filter((_, idx) => idx !== index);
    const reindexed = updated.map((item, idx) => ({ ...item, line_number: idx + 1 }));
    setItemsForm(reindexed);
  };

  const handleGenerateQuote = async () => {
    if (!selectedId) return;
    try {
      const res = await fetch(`${API_BASE}/api/rfqs/${selectedId}/quote`, { 
        method: "POST",
        headers: { "X-API-KEY": apiKey }
      });
      if (res.ok) {
        const data = await res.json();
        alert(`Quotation ${data.quote_number} generated successfully!`);
        fetchRfqDetail(selectedId);
      } else {
        const err = await res.json();
        alert(`Error: ${err.detail}`);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const handleUpdateQuoteStatus = async (quoteId: number, status: string) => {
    try {
      const res = await fetch(`${API_BASE}/api/quotes/${quoteId}/status`, {
        method: "POST",
        headers: { 
          "X-API-KEY": apiKey,
          "Content-Type": "application/json" 
        },
        body: JSON.stringify({ status })
      });
      if (res.ok) {
        if (selectedId) fetchRfqDetail(selectedId);
      } else {
        alert("Failed to update status");
      }
    } catch (e) {
      console.error(e);
    }
  };

  const handleDownloadPdf = (quoteId: number) => {
    // Direct link triggers browser tab opening, passing key in query string
    window.open(`${API_BASE}/api/quotes/${quoteId}/pdf?api_key=${apiKey}`, "_blank");
  };

  const handleLogout = () => {
    localStorage.removeItem("rfq_api_key");
    setApiKey("");
    setRfqs([]);
    setSelectedId(null);
    setDetail(null);
  };

  // Filter RFQs
  const filteredRfqs = rfqs.filter(r => 
    r.subject.toLowerCase().includes(search.toLowerCase()) ||
    (r.vessel_name && r.vessel_name.toLowerCase().includes(search.toLowerCase())) ||
    (r.rfq_reference && r.rfq_reference.toLowerCase().includes(search.toLowerCase()))
  );

  // Render Authentication Gatekeeper overlay if key is missing
  if (!apiKey) {
    return (
      <div style={{ display: "flex", height: "100vh", width: "100vw", justifyContent: "center", alignItems: "center", background: "radial-gradient(circle at 10% 20%, #0d1b2a 0%, #080d1a 90%)" }}>
        <div className="glass-panel" style={{ padding: "30px", width: "360px", display: "flex", flexDirection: "column", gap: "15px", textAlign: "center" }}>
          <div style={{ fontSize: "2.5rem" }}>⚓</div>
          <h3 style={{ fontSize: "1.3rem", fontWeight: "700", color: "var(--accent)" }}>CONSOLE LOCK</h3>
          <p style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>Please enter your administrative API key to access the RFQ panel.</p>
          <input
            type="password"
            placeholder="API Authentication Key..."
            style={{ width: "100%", textAlign: "center" }}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                const val = (e.target as HTMLInputElement).value.trim();
                if (val) {
                  localStorage.setItem("rfq_api_key", val);
                  setApiKey(val);
                }
              }
            }}
          />
          <button className="btn-primary" style={{ justifyContent: "center" }} onClick={(e) => {
            const inputEl = e.currentTarget.previousElementSibling as HTMLInputElement;
            const val = inputEl.value.trim();
            if (val) {
              localStorage.setItem("rfq_api_key", val);
              setApiKey(val);
            }
          }}>
            Authorize Access
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="dashboard-container">
      {/* 1. Left List Panel */}
      <div className="rfq-list-panel">
        <div style={{ padding: "16px", borderBottom: "1px solid var(--border-color)", background: "rgba(0,0,0,0.2)" }}>
          <h2 style={{ fontSize: "1.2rem", fontWeight: "700", color: "var(--accent)", marginBottom: "12px", letterSpacing: "0.05em" }}>
            RFQ INTAKE
          </h2>
          <input
            type="text"
            placeholder="Search Vessel / Ref / Subj..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ width: "100%" }}
          />
        </div>
        
        <div style={{ flex: 1, overflowY: "auto" }}>
          {filteredRfqs.length === 0 ? (
            <p style={{ padding: "20px", color: "var(--text-muted)", fontSize: "0.9rem", textAlign: "center" }}>
              No RFQs found.
            </p>
          ) : (
            filteredRfqs.map((r) => (
              <div
                key={r.id}
                className={`rfq-card ${selectedId === r.id ? "active" : ""}`}
                onClick={() => setSelectedId(r.id)}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "6px" }}>
                  <span className={`badge badge-${r.status}`}>{r.status}</span>
                  <span style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                    {new Date(r.received_at).toLocaleDateString()}
                  </span>
                </div>
                <h4 style={{ fontSize: "0.9rem", fontWeight: "600", marginBottom: "4px", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {r.subject}
                </h4>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.8rem", color: "var(--text-muted)" }}>
                  <span>{r.vessel_name || "Unknown Vessel"}</span>
                  <span>{r.item_count} items</span>
                </div>
              </div>
            ))
          )}
        </div>
        
        <div style={{ padding: "12px", borderTop: "1px solid var(--border-color)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <button className="btn-secondary" style={{ padding: "6px 12px", fontSize: "0.8rem" }} onClick={handleLogout}>
            Lock Console
          </button>
          <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
            Total: {rfqs.length}
          </span>
        </div>
      </div>

      {/* 2. Right Detail Panel */}
      <div className="rfq-detail-panel">
        {loading ? (
          <div style={{ display: "flex", flex: 1, justifyContent: "center", alignItems: "center", flexDirection: "column", gap: "10px" }}>
            <div style={{ width: "30px", height: "30px", border: "3px solid var(--border-color)", borderTopColor: "var(--accent)", borderRadius: "50%", animation: "spin 1s linear infinite" }} />
            <p style={{ color: "var(--text-muted)" }}>Loading RFQ data...</p>
          </div>
        ) : detail ? (
          <div style={{ padding: "24px" }}>
            {/* RFQ Detail Header / Metadata Form */}
            <div className="glass-panel" style={{ padding: "20px", marginBottom: "20px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "15px" }}>
                <div>
                  <h3 style={{ fontSize: "1.3rem", fontWeight: "700" }}>{detail.subject}</h3>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", marginTop: "2px" }}>
                    From: {detail.sender} | Received: {new Date(detail.received_at).toLocaleString()}
                  </p>
                </div>
                {!isEditingMetadata ? (
                  <button className="btn-secondary" onClick={() => setIsEditingMetadata(true)}>
                    Edit Metadata
                  </button>
                ) : (
                  <div style={{ display: "flex", gap: "8px" }}>
                    <button className="btn-secondary" onClick={() => setIsEditingMetadata(false)}>Cancel</button>
                    <button className="btn-primary" onClick={handleSaveMetadata}>Save</button>
                  </div>
                )}
              </div>
              
              <div className="grid-3" style={{ borderTop: "1px solid var(--border-color)", paddingTop: "15px" }}>
                <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
                  <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", fontWeight: "500" }}>Vessel Name</span>
                  {isEditingMetadata ? (
                    <input
                      type="text"
                      value={metadataForm.vessel_name}
                      onChange={(e) => setMetadataForm({ ...metadataForm, vessel_name: e.target.value })}
                    />
                  ) : (
                    <span style={{ fontWeight: "600" }}>{detail.vessel_name || "N/A"}</span>
                  )}
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
                  <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", fontWeight: "500" }}>IMO Number</span>
                  {isEditingMetadata ? (
                    <input
                      type="text"
                      value={metadataForm.imo_number}
                      onChange={(e) => setMetadataForm({ ...metadataForm, imo_number: e.target.value })}
                    />
                  ) : (
                    <span style={{ fontWeight: "600" }}>{detail.imo_number || "N/A"}</span>
                  )}
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
                  <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", fontWeight: "500" }}>RFQ Reference</span>
                  {isEditingMetadata ? (
                    <input
                      type="text"
                      value={metadataForm.rfq_reference}
                      onChange={(e) => setMetadataForm({ ...metadataForm, rfq_reference: e.target.value })}
                    />
                  ) : (
                    <span style={{ fontWeight: "600" }}>{detail.rfq_reference || "N/A"}</span>
                  )}
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "4px", marginTop: "10px" }}>
                  <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", fontWeight: "500" }}>Delivery Port</span>
                  {isEditingMetadata ? (
                    <input
                      type="text"
                      value={metadataForm.delivery_port}
                      onChange={(e) => setMetadataForm({ ...metadataForm, delivery_port: e.target.value })}
                    />
                  ) : (
                    <span>{detail.delivery_port || "N/A"}</span>
                  )}
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "4px", marginTop: "10px" }}>
                  <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", fontWeight: "500" }}>Deadline</span>
                  {isEditingMetadata ? (
                    <input
                      type="text"
                      value={metadataForm.deadline}
                      onChange={(e) => setMetadataForm({ ...metadataForm, deadline: e.target.value })}
                    />
                  ) : (
                    <span>{detail.deadline || "N/A"}</span>
                  )}
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: "4px", marginTop: "10px" }}>
                  <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", fontWeight: "500" }}>Pipeline Status</span>
                  <div>
                    <span className={`badge badge-${detail.status}`}>{detail.status}</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Navigation Tabs */}
            <div style={{ display: "flex", borderBottom: "1px solid var(--border-color)", marginBottom: "20px", gap: "10px" }}>
              <button
                className="btn-secondary"
                style={{
                  border: "none",
                  background: "transparent",
                  color: activeTab === "items" ? "var(--accent)" : "var(--text-muted)",
                  borderBottom: activeTab === "items" ? "2px solid var(--accent)" : "2px solid transparent",
                  borderRadius: "0",
                  padding: "10px 4px",
                  fontWeight: activeTab === "items" ? "600" : "400"
                }}
                onClick={() => setActiveTab("items")}
              >
                Extracted Parts ({detail.items.length})
              </button>
              <button
                className="btn-secondary"
                style={{
                  border: "none",
                  background: "transparent",
                  color: activeTab === "quotes" ? "var(--accent)" : "var(--text-muted)",
                  borderBottom: activeTab === "quotes" ? "2px solid var(--accent)" : "2px solid transparent",
                  borderRadius: "0",
                  padding: "10px 4px",
                  fontWeight: activeTab === "quotes" ? "600" : "400"
                }}
                onClick={() => setActiveTab("quotes")}
              >
                Quotations ({detail.quotations.length})
              </button>
              <button
                className="btn-secondary"
                style={{
                  border: "none",
                  background: "transparent",
                  color: activeTab === "email" ? "var(--accent)" : "var(--text-muted)",
                  borderBottom: activeTab === "email" ? "2px solid var(--accent)" : "2px solid transparent",
                  borderRadius: "0",
                  padding: "10px 4px",
                  fontWeight: activeTab === "email" ? "600" : "400"
                }}
                onClick={() => setActiveTab("email")}
              >
                Original Email
              </button>
            </div>

            {/* Tab: Extracted Items */}
            {activeTab === "items" && (
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <h4 style={{ fontSize: "1.1rem", fontWeight: "600" }}>RFQ Inquired Parts List</h4>
                  {!isEditingItems ? (
                    <button className="btn-primary" onClick={() => setIsEditingItems(true)}>
                      Modify Items Table
                    </button>
                  ) : (
                    <div style={{ display: "flex", gap: "8px" }}>
                      <button className="btn-secondary" onClick={() => { setIsEditingItems(false); setItemsForm(detail.items || []); }}>
                        Cancel
                      </button>
                      <button className="btn-secondary" onClick={handleAddItem}>
                        Add Row
                      </button>
                      <button className="btn-success" onClick={handleSaveItems}>
                        Save & Match Parts
                      </button>
                    </div>
                  )}
                </div>
                
                <div className="table-wrapper">
                  <table>
                    <thead>
                      <tr>
                        <th style={{ width: "60px" }}>Line</th>
                        <th style={{ width: "120px" }}>Part Number</th>
                        <th>Description</th>
                        <th style={{ width: "90px" }}>Qty</th>
                        <th style={{ width: "80px" }}>Unit</th>
                        {!isEditingItems && <th style={{ width: "240px" }}>Inventory Mapping (PartFinder)</th>}
                        {isEditingItems && <th style={{ width: "60px" }}>Action</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {isEditingItems ? (
                        itemsForm.length === 0 ? (
                          <tr>
                            <td colSpan={6} style={{ textAlign: "center", padding: "20px", color: "var(--text-muted)" }}>
                              No items. Click Add Row to insert.
                            </td>
                          </tr>
                        ) : (
                          itemsForm.map((item, idx) => (
                            <tr key={idx}>
                              <td>
                                <input
                                  type="number"
                                  value={item.line_number}
                                  onChange={(e) => handleItemChange(idx, "line_number", parseInt(e.target.value) || 0)}
                                  style={{ width: "100%" }}
                                />
                              </td>
                              <td>
                                <input
                                  type="text"
                                  value={item.part_number || ""}
                                  onChange={(e) => handleItemChange(idx, "part_number", e.target.value)}
                                  style={{ width: "100%" }}
                                />
                              </td>
                              <td>
                                <input
                                  type="text"
                                  value={item.description}
                                  onChange={(e) => handleItemChange(idx, "description", e.target.value)}
                                  style={{ width: "100%" }}
                                  required
                                />
                              </td>
                              <td>
                                <input
                                  type="number"
                                  value={item.quantity}
                                  onChange={(e) => handleItemChange(idx, "quantity", parseFloat(e.target.value) || 0)}
                                  style={{ width: "100%" }}
                                />
                              </td>
                              <td>
                                <input
                                  type="text"
                                  value={item.unit || ""}
                                  onChange={(e) => handleItemChange(idx, "unit", e.target.value)}
                                  style={{ width: "100%" }}
                                />
                              </td>
                              <td>
                                <button className="btn-secondary" style={{ padding: "4px 8px", background: "rgba(239, 71, 111, 0.15)", color: "var(--danger)" }} onClick={() => handleRemoveItem(idx)}>
                                  Delete
                                </button>
                              </td>
                            </tr>
                          ))
                        )
                      ) : (
                        detail.items.length === 0 ? (
                          <tr>
                            <td colSpan={6} style={{ textAlign: "center", padding: "20px", color: "var(--text-muted)" }}>
                              No items extracted yet.
                            </td>
                          </tr>
                        ) : (
                          detail.items.map((item, idx) => (
                            <tr key={idx}>
                              <td>{item.line_number}</td>
                              <td style={{ color: "var(--text-secondary)", fontWeight: "500" }}>{item.part_number || "—"}</td>
                              <td>
                                <div>{item.description}</div>
                                {item.comments && <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", marginTop: "2px" }}>Note: {item.comments}</div>}
                              </td>
                              <td>{item.quantity}</td>
                              <td>{item.unit || "PCS"}</td>
                              <td>
                                {item.matched_part_id ? (
                                  <div>
                                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                                      <span style={{ fontWeight: "600", color: "var(--success)" }}>
                                        {item.match_type === "exact" ? "Exact Match" : "Semantic Match"}
                                      </span>
                                      {item.match_score !== undefined && item.match_score !== null && (
                                        <span style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                                          Confidence: {(item.match_score * 100).toFixed(0)}%
                                        </span>
                                      )}
                                    </div>
                                    <div style={{ fontSize: "0.8rem", marginTop: "2px", color: "var(--text-primary)" }}>
                                      Part: {item.matched_part_id ? item.part_number || item.description : "N/A"} | Price: <span style={{ color: "var(--warning)", fontWeight: "500" }}>${item.price?.toFixed(2)}</span>
                                    </div>
                                  </div>
                                ) : (
                                  <span style={{ color: "var(--text-muted)", fontSize: "0.8rem" }}>No matching inventory part found.</span>
                                )}
                              </td>
                            </tr>
                          ))
                        )
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Tab: Quotations */}
            {activeTab === "quotes" && (
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "15px" }}>
                  <h4 style={{ fontSize: "1.1rem", fontWeight: "600" }}>Quotation Sheets</h4>
                  <button className="btn-primary" onClick={handleGenerateQuote} disabled={detail.items.length === 0}>
                    Compile & Generate Quotation PDF
                  </button>
                </div>
                
                {detail.quotations.length === 0 ? (
                  <div style={{ border: "2px dashed var(--border-color)", padding: "30px", borderRadius: "8px", textAlign: "center", color: "var(--text-muted)" }}>
                    No quote files compiled for this RFQ yet. Click the button above to generate.
                  </div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
                    {detail.quotations.map((q) => (
                      <div key={q.id} className="glass-panel" style={{ padding: "16px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <div>
                          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                            <span style={{ fontSize: "1.1rem", fontWeight: "700" }}>{q.quote_number}</span>
                            <span className={`badge badge-${q.status}`}>{q.status}</span>
                          </div>
                          <div style={{ fontSize: "0.85rem", color: "var(--text-muted)", marginTop: "4px" }}>
                            Generated: {new Date(q.created_at).toLocaleString()} | Total Value: <span style={{ color: "var(--warning)", fontWeight: "600" }}>${q.total_amount.toFixed(2)}</span>
                          </div>
                        </div>
                        
                        <div style={{ display: "flex", gap: "8px" }}>
                          <button className="btn-secondary" onClick={() => handleDownloadPdf(q.id)}>
                            View/Download PDF
                          </button>
                          
                          {/* Workflow status controls */}
                          {q.status === "draft" && (
                            <button className="btn-primary" onClick={() => handleUpdateQuoteStatus(q.id, "awaiting_approval")}>
                              Submit for Approval
                            </button>
                          )}
                          
                          {q.status === "awaiting_approval" && (
                            <>
                              <button className="btn-secondary" style={{ borderColor: "var(--danger)", color: "var(--danger)" }} onClick={() => handleUpdateQuoteStatus(q.id, "rejected")}>
                                Reject
                              </button>
                              <button className="btn-success" onClick={() => handleUpdateQuoteStatus(q.id, "approved")}>
                                Approve Quote
                              </button>
                            </>
                          )}
                          
                          {q.status === "approved" && (
                            <button className="btn-success" onClick={() => handleUpdateQuoteStatus(q.id, "sent")}>
                              Mark as Sent to Client
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Tab: Original Email Text */}
            {activeTab === "email" && (
              <div className="glass-panel" style={{ padding: "20px" }}>
                <h4 style={{ fontSize: "1.1rem", fontWeight: "600", marginBottom: "12px", borderBottom: "1px solid var(--border-color)", paddingBottom: "10px" }}>
                  Raw Email Transmission Body
                </h4>
                <pre style={{ whiteSpace: "pre-wrap", fontFamily: "monospace", fontSize: "0.85rem", color: "var(--text-primary)", lineHeight: "1.4" }}>
                  {detail.body || "No email body text available."}
                </pre>
              </div>
            )}
          </div>
        ) : (
          <div style={{ display: "flex", flex: 1, justifyContent: "center", alignItems: "center", flexDirection: "column", gap: "15px", padding: "40px", textAlign: "center" }}>
            <div style={{ fontSize: "3rem", color: "var(--accent)" }}>⚓</div>
            <h3 style={{ fontSize: "1.5rem", fontWeight: "700" }}>RFQ Procurement Dashboard</h3>
            <p style={{ color: "var(--text-muted)", maxWidth: "420px" }}>
              Select an RFQ from the left side panel list to view extracted details, modify parsed data, and compile pricing quotations.
            </p>
          </div>
        )}
      </div>
      
      {/* Keyframe spinner animation */}
      <style>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}
