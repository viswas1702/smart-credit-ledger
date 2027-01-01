import React, { useMemo, useRef, useState } from "react";
import { CheckCircle2, CircleAlert, ClipboardList, Plus, Trash2, BookOpen } from "lucide-react";
import { apiRequest } from "./api.js";
import { limit, parseLines, phoneKey, reviewRows } from "./bulkCustomers.js";
import "./bulkCustomers.css";

let nextRowId = 0;
function newRow(values = {}) {
  return { id: ++nextRowId, name: "", phone: "", ...values };
}

export default function BulkCustomers({ book, customers, token, onSessionExpired, onSaved, onBack }) {
  const [rows, setRows] = useState(() => Array.from({ length: 5 }, () => newRow()));
  const [paste, setPaste] = useState(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [skipped, setSkipped] = useState([]);
  const sending = useRef(false);
  const feedback = useRef(null);
  const known = useMemo(() => new Set([...customers.map(c => phoneKey(c.phone)), ...skipped]), [customers, skipped]);
  const reviewed = reviewRows(rows, known);
  const ready = reviewed.filter(row => !row.empty && !row.issue);
  const issues = reviewed.filter(row => row.issue).length;

  function change(next) {
    setMessage("");
    setError("");
    setRows(next.length ? next : [newRow()]);
  }

  function edit(index, field, value) {
    const next = rows.slice();
    next[index] = { ...next[index], [field]: value };
    if (index === rows.length - 1 && rows.length < limit && next[index].name.trim() && next[index].phone.trim()) {
      next.push(newRow());
    }
    change(next);
  }

  function addLines(text) {
    const filled = rows.filter(row => row.name.trim() || row.phone.trim());
    const parsed = parseLines(text);
    if (!parsed.length) return setError("Paste at least one customer.");
    if (filled.length + parsed.length > limit) return setError("Add up to 1,000 customers at a time.");
    const next = [...filled, ...parsed.map(newRow)];
    if (next.length < limit) next.push(newRow());
    change(next);
    setPaste(null);
  }

  function advance(event, index, field) {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (field === "name") return document.getElementById("bulk-phone-" + index).focus();
    if (index === limit - 1) return;
    if (index === rows.length - 1) change([...rows, newRow()]);
    requestAnimationFrame(() => document.getElementById("bulk-name-" + (index + 1))?.focus());
  }

  async function save() {
    if (sending.current || !ready.length) return;
    sending.current = true;
    setSaving(true);
    setError("");
    setMessage("");
    try {
      const result = await apiRequest(`books/${book.id}/customers/bulk`, {
        token, method: "POST",
        body: { customers: ready.map(row => ({ name: row.name.trim(), phone: row.phone.trim() })) }
      });
      const duplicates = new Set(result.skipped.map(index => ready[index].id));
      setSkipped(current => [...current, ...result.skipped.map(index => phoneKey(ready[index].phone))]);
      const remaining = rows.filter((row, i) => reviewed[i].issue || duplicates.has(row.id));
      setRows(remaining.length ? remaining : Array.from({ length: 5 }, () => newRow()));
      onSaved(result.created);
      const count = result.created.length;
      setMessage(`${count} customer${count === 1 ? "" : "s"} added. ${remaining.length ? "Review the remaining rows below." : ""}`);
    } catch (err) {
      if (err.status === 401) onSessionExpired();
      else setError(err.message || "Couldn’t save customers. Check the list before retrying.");
    } finally {
      sending.current = false;
      setSaving(false);
      requestAnimationFrame(() => feedback.current?.scrollIntoView({ block: "nearest" }));
    }
  }

  return (
    <section className="bulk-page" aria-busy={saving}>
      <button className="customer-back" disabled={saving} onClick={onBack}>← Back to customers</button>
      <div className="bulk-heading">
        <div>
          <p className="bulk-book"><BookOpen size={16} />{book.business_name}</p>
          <h1>Add customer</h1>
          <p>Enter customers below or paste a list. Each new customer starts with ₹0 due.</p>
        </div>
        <button className="button-secondary" disabled={saving} aria-expanded={paste !== null}
          onClick={() => { setPaste(paste === null ? "" : null); setError(""); }}>
          <ClipboardList size={18} /> {paste === null ? "Paste list" : "Close paste box"}
        </button>
      </div>
      {paste !== null && <div className="bulk-paste">
        <label htmlFor="bulk-paste">One customer per line, with the name followed by the phone number</label>
        <textarea id="bulk-paste" autoFocus rows={4} value={paste} onChange={e => setPaste(e.target.value)}
          placeholder={"Ravi Kumar 9876543210\nAnita Sharma +91 91234 56789"} />
        <button disabled={!paste.trim()} onClick={() => addLines(paste)}>Add to table</button>
      </div>}
      {message && <div className="bulk-result" role="status" ref={feedback}>
        <span>{message}</span><button className="button-secondary" onClick={onBack}>View customers →</button>
      </div>}
      {error && <p className="auth-error" role="alert" ref={feedback}>{error}</p>}
      <div className="bulk-sheet">
        <div className="bulk-line bulk-columns" aria-hidden="true">
          <span>#</span><span>Customer name</span><span>Phone number</span><span>Status</span>
        </div>
        {reviewed.map((row, i) => (
          <div className="bulk-line bulk-entry" key={row.id}>
            <span className="bulk-number">{i + 1}</span>
            {["name", "phone"].map(field => (
              <input key={field} id={`bulk-${field}-${i}`} type={field === "phone" ? "tel" : "text"}
                aria-label={`Customer ${i + 1} ${field}`} aria-describedby={"bulk-status-" + i}
                placeholder={field === "phone" ? "Phone number" : "Customer name"}
                value={row[field]} autoComplete="off" disabled={saving}
                onChange={e => edit(i, field, e.target.value)} onKeyDown={e => advance(e, i, field)}
                onPaste={e => {
                  const text = e.clipboardData.getData("text");
                  if (/[\n\t]/.test(text.trim())) { e.preventDefault(); addLines(text); }
                }} />
            ))}
            <span id={"bulk-status-" + i} className={"bulk-status " + (row.issue ? "issue" : row.empty ? "empty" : "ready")}>
              {row.empty ? "—" : row.issue ? <><CircleAlert size={16} />{row.issue}</> : <><CheckCircle2 size={16} />Ready</>}
            </span>
            <button className="bulk-delete" aria-label={`Remove row ${i + 1}`} disabled={saving}
              onClick={() => change(rows.filter(r => r.id !== row.id))}><Trash2 size={17} /></button>
          </div>
        ))}
        <div className="bulk-add">
          {[1, 10].map(n => <button key={n} className="button-secondary" disabled={saving || rows.length + n > limit}
            onClick={() => change([...rows, ...Array.from({ length: n }, () => newRow())])}>
            <Plus size={16} />{n === 1 ? "Add row" : "Add 10 rows"}
          </button>)}
          <small>Up to 1,000 rows</small>
        </div>
      </div>
      <div className="bulk-footer">
        <div aria-live="polite"><strong>{ready.length} ready</strong> · {issues} to review
          <p>{issues ? "Only ready rows will be saved." : "Empty rows are ignored."}</p>
        </div>
        <button disabled={saving || !ready.length || paste !== null} onClick={save}>
          {saving ? "Saving…" : ready.length ? `Save ${ready.length} customer${ready.length === 1 ? "" : "s"}` : "Save customers"}
        </button>
      </div>
    </section>
  );
}
