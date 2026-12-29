import React, { useEffect, useState } from "react";
import { apiRequest } from "./api.js";
import Ledger from "./Ledger.jsx";

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

export default function Customers({ book, token, onBack, onSessionExpired }) {
  const [customers, setCustomers] = useState(null);
  const [search, setSearch] = useState("");
  const [openCustomer, setOpenCustomer] = useState(null);
  const [addingCustomer, setAddingCustomer] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const path = `books/${book.id}/customers`;

  useEffect(() => {
    const controller = new AbortController();
    apiRequest(path, { token, signal: controller.signal })
      .then(setCustomers)
      .catch(error => {
        if (controller.signal.aborted) return;
        if (error.status === 401) onSessionExpired();
        else setError("Couldn’t load customers. Try again.");
      });
    return () => controller.abort();
  }, [path, token, onSessionExpired, attempt]);

  function openForm() {
    setError("");
    setAddingCustomer(true);
  }

  async function saveCustomer(event) {
    event.preventDefault();
    if (saving) return;

    const data = new FormData(event.currentTarget);
    const name = data.get("name").trim();
    const phone = data.get("phone").replace(/[\s()-]/g, "");
    if (!name || !/^\+?[0-9]{7,15}$/.test(phone)) {
      setError("Enter a name and a phone number with 7 to 15 digits.");
      return;
    }

    setError("");
    setSaving(true);
    try {
      const saved = await apiRequest(path, {
        method: "POST",
        token,
        body: { name, phone }
      });
      setCustomers(current => [...current, { ...saved, balance_paise: 0 }]);
      setSearch("");
      setAddingCustomer(false);
    } catch (error) {
      if (error.status === 401) onSessionExpired();
      else setError(error.message);
    } finally {
      setSaving(false);
    }
  }

  const term = search.trim().toLowerCase();
  const phoneTerm = term.replace(/[^0-9]/g, "");
  const matchingCustomers = customers?.filter(customer =>
    customer.name.toLowerCase().includes(term)
    || (/^[+0-9\s()-]+$/.test(term) && phoneTerm && customer.phone.includes(phoneTerm))
  ).sort((first, second) => first.name.localeCompare(second.name));

  if (openCustomer) {
    return <Ledger key={openCustomer.id} book={book} customer={openCustomer} token={token}
      onBack={balance => {
        if (balance != null) {
          setCustomers(current => current.map(customer => customer.id === openCustomer.id
            ? { ...customer, balance_paise: balance }
            : customer));
        }
        setOpenCustomer(null);
      }} onSessionExpired={onSessionExpired} />;
  }

  return (
    <>
      <button className="button-secondary customer-back" type="button" disabled={saving} onClick={onBack}>
        ← Back to books
      </button>
      <div className="workspace-heading">
        <div>
          <h1>{book.business_name}</h1>
          {book.location && <p className="book-count">{book.location}</p>}
        </div>
        {customers && !addingCustomer && <button type="button" onClick={openForm}>+ Add customer</button>}
      </div>

      {addingCustomer ? (
        <form className="book-form" onSubmit={saveCustomer}>
          <h2>Add customer</h2>
          <label htmlFor="customer-name">Customer name</label>
          <input id="customer-name" name="name" maxLength={120} required disabled={saving} />
          <label htmlFor="customer-phone">Phone number</label>
          <input id="customer-phone" name="phone" type="tel"
            maxLength={32} required disabled={saving} />
          {error && <p className="auth-error" role="alert">{error}</p>}
          <div className="book-form-actions">
            <button type="submit" disabled={saving}>{saving ? "Saving…" : "Save customer"}</button>
            <button className="button-secondary" type="button" disabled={saving} onClick={() => {
              setAddingCustomer(false);
              setError("");
            }}>Cancel</button>
          </div>
        </form>
      ) : (
        <div className="customer-list-panel">
          <div className="customer-list-heading">
            <h2>Customers</h2>
            {customers && (
              <span className="book-count" role="status">
                {matchingCustomers.length} {matchingCustomers.length === 1 ? "customer" : "customers"}
              </span>
            )}
          </div>
          {!customers && !error && <p role="status">Loading customers…</p>}
          {!customers && error && (
            <>
              <p className="auth-error" role="alert">{error}</p>
              <button className="button-secondary customer-retry" type="button" onClick={() => {
                setError("");
                setAttempt(value => value + 1);
              }}>Try again</button>
            </>
          )}
          {customers?.length === 0 && <p>No customers in this book yet.</p>}
          {customers?.length > 0 && (
            <>
              <div className="shelf-toolbar">
                <div className="book-search">
                  <label className="sr-only" htmlFor="customer-search">Search customers by name or phone</label>
                  <input id="customer-search" type="search" placeholder="Search by name or phone"
                    value={search} onChange={event => setSearch(event.target.value)} />
                  {search && <button className="search-clear" type="button" onClick={() => setSearch("")}>Clear</button>}
                </div>
              </div>
              {matchingCustomers.length === 0 ? <p role="status">No customers match your search.</p> : (
                <ul className="customer-list">
                  {matchingCustomers.map(customer => (
                    <li key={customer.id}>
                      <button className="book-summary customer-open" type="button"
                        onClick={() => setOpenCustomer(customer)}>
                        <strong>{customer.name}</strong>
                        <span>{customer.phone}</span>
                      </button>
                      <div className="customer-due">
                        <span>Due</span>
                        <strong>{rupees.format(customer.balance_paise / 100)}</strong>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
      )}
    </>
  );
}
