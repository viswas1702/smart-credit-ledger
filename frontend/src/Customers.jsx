import React, { useEffect, useState } from "react";
import { apiRequest } from "./api.js";
import Ledger from "./Ledger.jsx";
import Icon from "./Icon.jsx";
import { Link, useNavigate, useParams } from "react-router-dom";

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
const activityDate = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });

export default function Customers({ book, token, onBack, onSessionExpired, ledgerRevision }) {
  const navigate = useNavigate();
  const { customerId } = useParams();
  const [customers, setCustomers] = useState(null);
  const [search, setSearch] = useState("");
  const [balanceFilter, setBalanceFilter] = useState("all");
  const [sort, setSort] = useState("name");
  const [addingCustomer, setAddingCustomer] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState("");
  const path = `books/${book.id}/customers`;
  const openCustomer = customerId ? customers?.find(customer => String(customer.id) === customerId) : null;

  useEffect(() => {
    // Direct ledger links need the customer list. Opening a loaded customer does not.
    if (openCustomer) return;
    const controller = new AbortController();
    apiRequest(path, { token, signal: controller.signal })
      .then(setCustomers)
      .catch(error => {
        if (controller.signal.aborted) return;
        if (error.status === 401) onSessionExpired();
        else setError("Couldn’t load customers. Try again.");
      });
    return () => controller.abort();
  }, [path, token, onSessionExpired, attempt, ledgerRevision, customerId, openCustomer]);

  function openForm() {
    setError("");
    setAddingCustomer(true);
  }

  async function downloadReport() {
    if (downloading) return;
    setDownloading(true);
    setDownloadError("");
    try {
      const pdf = await apiRequest(`${path}/report.pdf`, { token, asPdf: true });
      const url = URL.createObjectURL(pdf);
      const link = document.createElement("a");
      link.href = url;
      link.download = `book-${book.id}-customers.pdf`;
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
      setCustomers(current => [...current, { ...saved, balance_paise: 0, last_transaction_at: null }]);
      setSearch("");
      setBalanceFilter("all");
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
  const searchesPhone = phoneTerm && /^[+0-9\s()-]+$/.test(term);
  const totalDue = customers?.reduce((sum, customer) => sum + customer.balance_paise, 0) ?? 0;
  const customersWithDues = customers?.filter(customer => customer.balance_paise > 0).length ?? 0;
  const matchingCustomers = customers?.filter(customer => {
    if (balanceFilter === "due" && customer.balance_paise <= 0) return false;
    if (balanceFilter === "zero" && customer.balance_paise !== 0) return false;
    return customer.name.toLowerCase().includes(term)
      || (searchesPhone && customer.phone.includes(phoneTerm));
  }).sort((first, second) => {
    const byName = first.name.localeCompare(second.name);
    if (sort === "highest") return second.balance_paise - first.balance_paise || byName;
    if (sort === "lowest") return first.balance_paise - second.balance_paise || byName;
    if (sort === "recent" || sort === "oldest") {
      if (!first.last_transaction_at) return second.last_transaction_at ? 1 : byName;
      if (!second.last_transaction_at) return -1;
      const byTime = Date.parse(first.last_transaction_at) - Date.parse(second.last_transaction_at);
      return (sort === "recent" ? -byTime : byTime) || byName;
    }
    return byName;
  });

  if (customerId && !customers) {
    return <div>
      <Link to={`/books/${book.id}/customers`}>Back to customers</Link>
      {error ? <p role="alert">{error}</p> : <p role="status">Loading customer…</p>}
      {error && <button onClick={() => { setError(""); setAttempt(value => value + 1); }}>Try again</button>}
    </div>;
  }
  if (customerId && !openCustomer) {
    return <div><h1>Customer not found</h1><Link to={`/books/${book.id}/customers`}>Back to customers</Link></div>;
  }
  if (openCustomer) {
    return <Ledger key={openCustomer.id} book={book} customer={openCustomer} token={token} ledgerRevision={ledgerRevision}
      onBack={balance => {
        if (balance != null) {
          setCustomers(current => current.map(customer => customer.id === openCustomer.id
            ? { ...customer, balance_paise: balance }
            : customer));
        }
        navigate(`/books/${book.id}/customers`);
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
        <div className="book-page-actions">
          {book.permissions?.download_report && <button className="button-secondary" type="button"
            disabled={saving || downloading || !customers} onClick={downloadReport}
            title="Download all customers and balances in this book">
            <Icon name="download" />{downloading ? "Preparing PDF…" : "Download PDF"}
          </button>}
          {book.is_owner && <button className="button-secondary" type="button"
            onClick={() => navigate(`/books/${book.id}/staff`)}><Icon name="people" /> Staff</button>}
          {customers && !addingCustomer && book.permissions?.add_customers && <button type="button" onClick={openForm}>+ Add customer</button>}
        </div>
      </div>
      {downloadError && <p className="auth-error" role="alert">{downloadError}</p>}

      {!addingCustomer && customers && (
        <dl className="book-metrics" aria-label="Book summary">
          <div className="book-metric book-metric-due">
            <dt><Icon name="book" />Total due</dt>
            <dd>{rupees.format(totalDue / 100)}</dd>
          </div>
          <div className="book-metric">
            <dt><Icon name="people" />Customers</dt>
            <dd>{customers.length}</dd>
          </div>
          <div className="book-metric">
            <dt><Icon name="clock" />Customers with dues</dt>
            <dd>{customersWithDues}</dd>
          </div>
        </dl>
      )}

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
              <div className="customer-toolbar">
                <div className="customer-search-field">
                  <label htmlFor="customer-search">Search</label>
                  <div className="book-search">
                    <Icon name="search" />
                    <input id="customer-search" type="search" placeholder="Name or phone number"
                      value={search} onChange={event => setSearch(event.target.value)} />
                    {search && <button className="search-clear" type="button" onClick={() => setSearch("")}>Clear</button>}
                  </div>
                </div>
                <div>
                  <label htmlFor="balance-filter">Balance</label>
                  <select id="balance-filter" value={balanceFilter}
                    onChange={event => setBalanceFilter(event.target.value)}>
                    <option value="all">All customers</option>
                    <option value="due">Has dues</option>
                    <option value="zero">Zero balance</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="customer-sort">Sort by</label>
                  <select id="customer-sort" value={sort} onChange={event => setSort(event.target.value)}>
                    <option value="recent">Most Recent</option>
                    <option value="highest">Highest Amount</option>
                    <option value="lowest">Least Amount</option>
                    <option value="name">By Name</option>
                    <option value="oldest">Oldest</option>
                  </select>
                </div>
              </div>
              {matchingCustomers.length === 0 ? (
                <div className="search-empty">
                  <p role="status">No customers match your search and balance filter.</p>
                  <button className="button-secondary" type="button" onClick={() => {
                    setSearch("");
                    setBalanceFilter("all");
                  }}>Clear filters</button>
                </div>
              ) : (
                <ul className="customer-list">
                  {matchingCustomers.map(customer => (
                    <li key={customer.id}>
                      <button className="customer-open" type="button"
                        onClick={() => navigate(`/books/${book.id}/customers/${customer.id}/ledger`)}>
                        <span className="avatar" aria-hidden="true">{Array.from(customer.name)[0]}</span>
                        <span className="book-summary">
                          <strong>{customer.name}</strong>
                          <span>{customer.phone}</span>
                        </span>
                        <span className="last-entry">
                          {customer.last_transaction_at ? <time dateTime={customer.last_transaction_at}>
                            {activityDate.format(new Date(customer.last_transaction_at))}
                          </time> : "No entries"}
                        </span>
                        <span className={customer.balance_paise ? "customer-due" : "customer-due settled"}>
                          <strong>{rupees.format(customer.balance_paise / 100)}</strong>
                          <span>{customer.balance_paise ? "Due" : "Settled"}</span>
                        </span>
                        <Icon name="next" />
                      </button>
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
