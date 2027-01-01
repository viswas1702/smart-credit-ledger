import React, { useEffect, useState } from "react";
import { apiRequest } from "./api.js";

const labels = {
  add_customers: "Add customers",
  credit: "Give credit",
  payment: "Record payments",
  download_report: "Download reports",
};
const noPermissions = Object.fromEntries(Object.keys(labels).map(key => [key, false]));

export default function Staff({ book, token, onSessionExpired, onBack }) {
  const bookId = book.id;
  const [staff, setStaff] = useState(null);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [permissions, setPermissions] = useState(noPermissions);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    if (!bookId) return;
    const controller = new AbortController();
    setStaff(null);
    apiRequest(`books/${bookId}/staff`, { token, signal: controller.signal })
      .then(setStaff).catch(error => {
        if (controller.signal.aborted) return;
        if (error.status === 401) onSessionExpired();
        else setError(error.message);
      });
    return () => controller.abort();
  }, [bookId, token, onSessionExpired, refresh]);

  function resetForm() {
    setEditing(null); setName(""); setPhone(""); setPermissions(noPermissions);
  }

  async function save(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(`books/${bookId}/staff${editing ? "/" + encodeURIComponent(editing) : ""}`, {
        token, method: editing ? "PUT" : "POST", body: { name, phone, permissions },
      });
      setNotice(editing ? "Staff permissions updated." : "Staff access added.");
      resetForm(); setRefresh(value => value + 1);
    } catch (error) {
      if (error.status === 401) onSessionExpired();
      else setError(error.message);
    } finally { setBusy(false); }
  }

  async function remove(member) {
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(`books/${bookId}/staff/${encodeURIComponent(member.phone)}`, { method: "DELETE", token });
      if (editing === member.phone) resetForm();
      setNotice("Staff access removed."); setRefresh(value => value + 1);
    } catch (error) {
      if (error.status === 401) onSessionExpired();
      else setError(error.message);
    } finally { setBusy(false); }
  }

  return (
    <>
      <button className="button-secondary customer-back" type="button" disabled={busy} onClick={onBack}>
        ← Back to book
      </button>
      <div className="workspace-heading"><div><h1>Staff</h1>
        <p className="book-count">{book.business_name}</p></div></div>
      {error && <div role="alert" className="auth-error">{error}
        <button type="button" className="button-secondary" disabled={busy}
          onClick={() => { setError(""); setRefresh(value => value + 1); }}>Try again</button>
      </div>}
      {notice && <p role="status" className="staff-notice">{notice}</p>}
          <div className="staff-layout">
            <form className="book-form" onSubmit={save} aria-busy={busy}>
              <h2>{editing ? "Edit staff access" : "Add staff"}</h2>
              <p className="book-note">Staff sign in with this mobile number through Phone.Email. No invitation message is sent.</p>
              <fieldset disabled={busy}>
                <label htmlFor="staff-name">Name</label>
                <input id="staff-name" required maxLength={120} value={name} onChange={event => setName(event.target.value)} />
                <label htmlFor="staff-phone">Mobile number</label>
                <input id="staff-phone" type="tel" required maxLength={24} readOnly={Boolean(editing)}
                  placeholder="+91 or Indian mobile number" value={phone} onChange={event => setPhone(event.target.value)} />
                <label className="permission-option">
                  <input type="checkbox" checked={Object.values(permissions).every(Boolean)}
                    onChange={event => setPermissions(Object.fromEntries(Object.keys(labels).map(key => [key, event.target.checked])))} />
                  Full access
                </label>
                <p className="book-note">All assigned staff can view customers and transactions. Select additional permissions below.</p>
                <div className="permission-options">
                  {Object.entries(labels).map(([key, label]) => (
                    <label className="permission-option" key={key}>
                      <input type="checkbox" checked={permissions[key]}
                        onChange={event => setPermissions(current => ({ ...current, [key]: event.target.checked }))} />
                      {label}
                    </label>
                  ))}
                </div>
                <div className="book-form-actions">
                  <button type="submit">{busy ? "Saving…" : editing ? "Save permissions" : "Add staff"}</button>
                  {editing && <button className="button-secondary" type="button" onClick={resetForm}>Cancel</button>}
                </div>
              </fieldset>
            </form>
            <section className="customer-list-panel">
              <div className="customer-list-heading"><h2>Assigned staff</h2>
                {staff && <span className="book-count">{staff.length} {staff.length === 1 ? "member" : "members"}</span>}</div>
              {!staff && !error && <p role="status">Loading staff…</p>}
              {staff?.length === 0 && <p className="book-note">No staff assigned to this book yet.</p>}
              <ul className="customer-list">
                {staff?.map(member => (
                  <li className="staff-member" key={member.phone}>
                    <div className="book-summary"><strong>{member.name}</strong><span>{member.phone}</span>
                      <span>{Object.values(member.permissions).every(Boolean) ? "Full access" :
                        Object.entries(labels).filter(([key]) => member.permissions[key]).map(([, label]) => label).join(" · ") || "View only"}</span>
                    </div>
                    <div className="staff-member-actions">
                      <button type="button" className="button-secondary" disabled={busy} onClick={() => {
                        setEditing(member.phone); setName(member.name); setPhone(member.phone);
                        setPermissions(member.permissions); setError(""); setNotice("");
                      }}>Edit</button>
                      <button type="button" className="button-secondary" disabled={busy} onClick={() => remove(member)}>Remove access</button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          </div>
    </>
  );
}
