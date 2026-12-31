import React, { useEffect, useRef, useState } from "react";
import { apiRequest } from "./api.js";
import Icon from "./Icon.jsx";
import { customerContact } from "./customerContact.js";

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
const dateTime = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });

export default function Ledger({ book, customer, token, onBack, onSessionExpired, ledgerRevision }) {
  const [ledger, setLedger] = useState(null);
  const [type, setType] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState("");
  const submission = useRef(null);
  const submitting = useRef(false);
  const path = `books/${book.id}/customers/${customer.id}/ledger`;
  const reportName = `customer-${customer.id}-statement.pdf`;
  const contact = customerContact(customer.phone, customer.name, book.business_name, ledger?.balance_paise ?? 0);

  useEffect(() => {
    const controller = new AbortController();
    apiRequest(path, { token, signal: controller.signal })
      .then(setLedger)
      .catch(error => {
        if (controller.signal.aborted) return;
        if (error.status === 401) onSessionExpired();
        else setError(error.message);
      });
    return () => controller.abort();
  }, [path, token, onSessionExpired, attempt, ledgerRevision]);

  function chooseType(nextType) {
    submission.current = null;
    setError("");
    setType(nextType);
  }

  async function saveTransaction(event) {
    event.preventDefault();
    if (submitting.current) return;
    const amount = new FormData(event.currentTarget).get("amount").trim();
    if (!/^[0-9]{1,8}(\.[0-9]{1,2})?$/.test(amount)) {
      setError("Enter a rupee amount with up to two decimal places.");
      return;
    }
    const [whole, fraction = ""] = amount.split(".");
    const paise = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
    if (paise === 0) {
      setError("Enter an amount greater than zero.");
      return;
    }

    setError("");
    const payload = JSON.stringify({ type, amount: paise });
    if (!submission.current || submission.current.payload !== payload) {
      submission.current = { payload, key: crypto.randomUUID() };
    }
    submitting.current = true;
    setSaving(true);
    try {
      setLedger(await apiRequest(path, {
        method: "POST",
        token,
        idempotencyKey: submission.current.key,
        body: { type, amount: paise }
      }));
      setType(null);
      submission.current = null;
    } catch (error) {
      if (error.status === 401) onSessionExpired();
      else setError(error.message);
    } finally {
      submitting.current = false;
      setSaving(false);
    }
  }

  async function downloadReport() {
    setDownloading(true);
    setDownloadError("");
    try {
      const pdf = await apiRequest(`${path}/report.pdf`, { token, asPdf: true });
      const url = URL.createObjectURL(pdf);
      const link = document.createElement("a");
      link.href = url;
      link.download = reportName;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (error) {
      if (error.status === 401) onSessionExpired();
      else setDownloadError(error.message);
    } finally {
      setDownloading(false);
    }
  }

  return (
    <>
      <button className="button-secondary customer-back" type="button" disabled={saving}
        onClick={() => onBack(ledger?.balance_paise)}>
        ← Back to customers
      </button>
      <div className="workspace-heading">
        <div>
          <h1>{customer.name}</h1>
          <p className="book-count">{customer.phone}</p>
          {contact && (
            <a className="contact-call" href={contact.call} aria-label={`Call ${customer.name}`}>
              <Icon name="phone" /> Call customer
            </a>
          )}
        </div>
        {ledger && (
          <div className="ledger-balance">
            <span>Amount owed</span>
            <strong role="status">{rupees.format(ledger.balance_paise / 100)}</strong>
          </div>
        )}
      </div>

      {!ledger && !error && <p role="status">Loading ledger…</p>}
      {!ledger && error && (
        <>
          <p className="auth-error" role="alert">{error}</p>
          <button className="button-secondary customer-retry" type="button" onClick={() => {
            setError("");
            setAttempt(value => value + 1);
          }}>Try again</button>
        </>
      )}
      {ledger && (
        <>
          <div className="contact-actions">
            {contact && ledger.balance_paise > 0 && !saving ? (
              <>
                <a className="button-secondary" href={contact.whatsapp} target="_blank" rel="noopener noreferrer">
                  <Icon name="chat" /> WhatsApp reminder
                </a>
                <a className="button-secondary" href={contact.sms}>
                  <Icon name="chat" /> SMS reminder
                </a>
              </>
            ) : (
              <p className="book-note">{!contact
                ? "Reminders need a number with a country code, or a ten-digit Indian mobile number."
                : ledger.balance_paise <= 0 ? "No payment reminder needed. This customer has no dues." : "Saving entry…"}</p>
            )}
          </div>
          <div className="ledger-actions">
            {book.permissions?.credit && <button type="button" aria-pressed={type === "credit"} disabled={saving}
              onClick={() => chooseType("credit")}><Icon name="credit" />Give credit</button>}
            {book.permissions?.payment && <button className="button-secondary" type="button" aria-pressed={type === "payment"}
              disabled={saving || ledger.balance_paise === 0}
              onClick={() => chooseType("payment")}><Icon name="payment" />Record payment</button>}
          </div>
          {type && book.permissions?.[type] && (
            <form key={type} className="book-form ledger-form" onSubmit={saveTransaction}>
              <h2>{type === "credit" ? "Give credit" : "Record payment"}</h2>
              <label htmlFor="ledger-amount">Amount (₹)</label>
              <input id="ledger-amount" name="amount" inputMode="decimal" placeholder="0.00"
                maxLength={11} required disabled={saving} />
              {error && <p className="auth-error" role="alert">{error}</p>}
              <div className="book-form-actions">
                <button type="submit" disabled={saving}>{saving ? "Saving…" : "Save entry"}</button>
                <button className="button-secondary" type="button" disabled={saving}
                  onClick={() => chooseType(null)}>Cancel</button>
              </div>
            </form>
          )}
          <section className="customer-list-panel" aria-labelledby="ledger-heading">
            <div className="customer-list-heading">
              <h2 id="ledger-heading">Transaction history</h2>
              {book.permissions?.download_report && <button className="button-secondary" type="button" disabled={saving || downloading}
                onClick={downloadReport}><Icon name="download" />{downloading ? "Preparing PDF…" : "Download PDF"}</button>}
            </div>
            {downloadError && <p className="auth-error" role="alert">{downloadError}</p>}
            {ledger.transactions.length === 0 && <p>No transactions yet.</p>}
            {ledger.transactions.length > 0 && (
              <ul className="customer-list">
                {ledger.transactions.map(entry => (
                  <li key={entry.id} className={entry.type}>
                    <span className="avatar"><Icon name={entry.type} /></span>
                    <div className="book-summary">
                      <strong>{entry.type === "credit" ? "Credit" : "Payment"}</strong>
                      <span><time dateTime={entry.created_at}>{dateTime.format(new Date(entry.created_at))}</time></span>
                    </div>
                    <div className="ledger-entry-amount">
                      <strong>{entry.type === "credit" ? "+" : "−"}{rupees.format(entry.amount / 100)}</strong>
                      <span>Balance {rupees.format(entry.balance_paise / 100)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </>
  );
}
