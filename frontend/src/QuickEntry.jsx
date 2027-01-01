import React, { useEffect, useRef, useState } from "react";
import { apiRequest } from "./api.js";
import { parsePaise } from "./amount.js";
import Icon from "./Icon.jsx";
import "./quickEntry.css";

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

export default function QuickEntry({ customer, type, token, path, onClose, onSaved, onConflict, onSessionExpired }) {
  const dialog = useRef(null);
  const input = useRef(null);
  const submission = useRef(null);
  const busy = useRef(false);
  const [value, setValue] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const payment = type === "payment";
  const due = customer.balance_paise;
  const amount = parsePaise(value);
  const overpaid = payment && amount > due;
  const valid = amount > 0 && !overpaid;
  const projected = valid ? due + (payment ? -amount : amount) : due;

  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    input.current.focus();
    return () => node.close();
  }, []);

  function change(next) {
    setError("");
    setValue(next);
  }

  async function save(event) {
    event.preventDefault();
    if (!valid || busy.current) return;
    busy.current = true;
    setSaving(true);
    setError("");
    try {
      if (submission.current?.amount !== amount) {
        submission.current = { amount, key: crypto.randomUUID() };
      }
      const summary = await apiRequest(`${path}/${customer.id}/ledger?summary=true`, {
        method: "POST", token, idempotencyKey: submission.current.key, body: { type, amount }
      });
      onSaved(summary, amount);
    } catch (err) {
      if (err.status === 401) return onSessionExpired();
      if (err.status === 409) onConflict();
      setError(err.status ? err.message : "Save status unknown. Retry this amount here or check the ledger before entering it again.");
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  return (
    <dialog ref={dialog} className="quick-dialog" aria-labelledby="entry-title"
      onCancel={e => { e.preventDefault(); if (!busy.current) onClose(); }}>
      <form onSubmit={save} aria-busy={saving}>
        <div className="quick-heading">
          <span className={payment ? "quick-payment" : "quick-credit"}><Icon name={type} /></span>
          <h2 id="entry-title">{payment ? "Record payment" : "Give credit"}</h2>
          <button type="button" className="quick-close" aria-label="Close" disabled={saving} onClick={onClose}>
            <Icon name="close" />
          </button>
        </div>
        <div className="quick-identity">
          <div><strong>{customer.name}</strong><small>{customer.phone}</small></div>
          <div><small>Current due</small><strong>{rupees.format(due / 100)}</strong></div>
        </div>
        <label htmlFor="quick-amount">Amount</label>
        <div className="quick-amount">
          <span aria-hidden="true">₹</span>
          <input id="quick-amount" ref={input} inputMode="decimal" maxLength={11} autoComplete="off"
            placeholder="0.00" disabled={saving} value={value} onChange={e => change(e.target.value)} />
        </div>
        <div className="quick-presets">
          {[50, 100, 200, 500].map(n => <button key={n} type="button" className="button-secondary"
            disabled={saving || (payment && n * 100 > due)} aria-pressed={amount === n * 100}
            onClick={() => { change(String(n)); input.current.focus(); }}>₹{n}</button>)}
        </div>
        {payment && <button type="button" className="customer-back" disabled={saving || !due}
          onClick={() => { change((due / 100).toFixed(2)); input.current.focus(); }}>Pay full balance</button>}
        <div className="quick-total"><span>New balance</span>
          <strong>{overpaid ? "—" : rupees.format(projected / 100)}</strong>
        </div>
        {(error || (value && !valid)) && <p role="alert" className="auth-error">
          {error || (overpaid ? "Amount exceeds the current due." : "Enter a positive amount with up to two decimal places.")}
        </p>}
        <button className="quick-submit" disabled={saving || !valid}>
          {saving ? "Saving…" : payment ? "Save payment" : "Save credit"}
        </button>
      </form>
    </dialog>
  );
}
