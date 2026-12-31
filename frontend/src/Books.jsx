import React, { useEffect, useState } from "react";
import { apiRequest } from "./api.js";
import Customers from "./Customers.jsx";
import Icon from "./Icon.jsx";
import { Link, useMatch, useNavigate, useParams } from "react-router-dom";
import Staff from "./Staff.jsx";

const geoapifyKey = (import.meta.env.VITE_GEOAPIFY_API_KEY || "").trim();

async function lookupStreetAddress({ latitude, longitude }) {
  const url = new URL("https://api.geoapify.com/v1/geocode/reverse");
  url.search = new URLSearchParams({
    lat: latitude,
    lon: longitude,
    lang: "en",
    format: "json",
    limit: "1",
    apiKey: geoapifyKey
  });
  const response = await fetch(url, { signal: AbortSignal.timeout(10000) });
  if (!response.ok) throw new Error("Address lookup failed.");

  const { results } = await response.json();
  const address = results?.[0];
  if (!address?.formatted) throw new Error("Address unavailable.");

  const parts = address.formatted.split(",").map(part => part.trim()).filter(Boolean);
  const colony = address.suburb || address.district;
  if (colony && !address.formatted.toLowerCase().includes(colony.toLowerCase())) {
    parts.splice(1, 0, colony);
  }
  const name = parts.join(", ");
  return {
    name: name.length <= 240 ? name : address.formatted,
    needsReview: !address.street || !address.housenumber
  };
}

async function lookupLocation({ latitude, longitude }) {
  const url = new URL("https://api.bigdatacloud.net/data/reverse-geocode-client");
  url.search = new URLSearchParams({ latitude, longitude, localityLanguage: "en" });
  const response = await fetch(url, { signal: AbortSignal.timeout(10000) });
  if (!response.ok) throw new Error("Location lookup failed.");

  const { locality, city, principalSubdivision, countryName } = await response.json();
  const parts = [locality, city, principalSubdivision, countryName]
    .map(part => part?.trim())
    .filter(Boolean);
  const name = [...new Set(parts)].join(", ");
  if (!name || name.length > 240) throw new Error("Location name unavailable.");
  return { name, needsReview: true };
}

export default function Books({ token, onSessionExpired, ledgerRevision }) {
  const navigate = useNavigate();
  const { bookId } = useParams();
  const staffPage = useMatch("/books/:bookId/staff");
  const [books, setBooks] = useState(null);
  const [search, setSearch] = useState("");
  const [view, setView] = useState("grid");
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [locating, setLocating] = useState(false);
  const [location, setLocation] = useState("");
  const [locationError, setLocationError] = useState("");
  const [locationStatus, setLocationStatus] = useState("");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    apiRequest("books", { token, signal: controller.signal })
      .then(setBooks)
      .catch(error => {
        if (controller.signal.aborted) return;
        if (error.status === 401) onSessionExpired();
        else setError("Couldn’t load your books. Try again.");
      });
    return () => controller.abort();
  }, [token, onSessionExpired, attempt, ledgerRevision]);

  function useCurrentLocation() {
    setLocationError("");
    setLocationStatus("");
    if (!navigator.geolocation) {
      setLocationError("Current location is unavailable. You can enter it manually or leave it blank.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      async ({ coords }) => {
        try {
          const { name, needsReview } = geoapifyKey
            ? await lookupStreetAddress(coords)
            : await lookupLocation(coords);
          setLocation(name);
          setLocationStatus(needsReview
            ? "Add any missing colony, street, or house details."
            : "Review the address before saving.");
        } catch {
          setLocationError("Couldn’t find a place name. You can enter it manually or leave it blank.");
        } finally {
          setLocating(false);
        }
      },
      () => {
        setLocationError("Couldn’t get your location. You can enter it manually or leave it blank.");
        setLocating(false);
      },
      { timeout: 10000, enableHighAccuracy: true }
    );
  }

  function closeForm() {
    setCreating(false);
    setLocation("");
    setLocationError("");
    setLocationStatus("");
    setError("");
  }

  async function createBook(event) {
    event.preventDefault();
    if (saving || locating) return;
    const form = new FormData(event.currentTarget);
    const businessName = form.get("businessName").trim();
    if (!businessName) {
      setError("Enter a business name.");
      return;
    }
    setError("");
    setSaving(true);
    try {
      const book = await apiRequest("books", {
        method: "POST",
        token,
        body: {
          business_name: businessName,
          business_type: form.get("businessType") || null,
          location: location.trim() || null
        }
      });
      setBooks(current => [...current, book]);
      closeForm();
      navigate(`/books/${book.id}/customers`);
    } catch (error) {
      if (error.status === 401) onSessionExpired();
      else setError(error.message);
    } finally {
      setSaving(false);
    }
  }

  const openBook = books?.find(book => String(book.id) === bookId);
  if (bookId && !books) {
    return <div>
      <Link to="/books">Back to books</Link>
      {error ? <p role="alert">{error}</p> : <p role="status">Loading book…</p>}
      {error && <button type="button" onClick={() => { setError(""); setAttempt(value => value + 1); }}>Try again</button>}
    </div>;
  }
  if (bookId && books && !openBook) {
    return <div><h1>Book not found</h1><Link to="/books">Back to books</Link></div>;
  }
  if (openBook) {
    if (staffPage) {
      if (!openBook.is_owner) {
        return <div><p role="alert">Only the book owner can manage staff.</p>
          <Link to={`/books/${openBook.id}/customers`}>Back to book</Link></div>;
      }
      return <Staff key={openBook.id} book={openBook} token={token} onSessionExpired={onSessionExpired}
        onBack={() => navigate(`/books/${openBook.id}/customers`)} />;
    }
    return (
      <Customers key={openBook.id} book={openBook} token={token} ledgerRevision={ledgerRevision}
        onBack={() => navigate("/books")} onSessionExpired={onSessionExpired} />
    );
  }

  const showForm = books && (creating || books.length === 0);
  const searchTerm = search.trim().toLowerCase();
  const visibleBooks = books?.filter(book =>
    book.business_name.toLowerCase().includes(searchTerm)
    || book.location?.toLowerCase().includes(searchTerm)
  );

  return (
    <>
      <div className="workspace-heading shelf-heading">
        <div>
          <h1>{showForm ? (books.length === 0 ? "Create your first book" : "New book") : "Your books"}</h1>
          {books?.length > 0 && !showForm && (
            <p className="book-count">{books.length} {books.length === 1 ? "business book" : "business books"}</p>
          )}
        </div>
        {books?.length > 0 && !showForm && (
          <button type="button" onClick={() => setCreating(true)}>
            <span className="add-symbol" aria-hidden="true">+</span> Add new book
          </button>
        )}
      </div>
      {!books && !error && <p role="status">Loading books…</p>}
      {!books && error && (
        <button type="button" onClick={() => { setError(""); setAttempt(value => value + 1); }}>
          Try again
        </button>
      )}
      {books?.length > 0 && !showForm && (
        <div className="book-shelf">
          <div className="shelf-toolbar">
            <div className="book-search">
              <Icon name="search" />
              <label className="sr-only" htmlFor="book-search">Search books by name or address</label>
              <input id="book-search" type="search" placeholder="Search by name or address"
                value={search} onChange={event => setSearch(event.target.value)} />
              {search && (
                <button className="search-clear" type="button" onClick={() => setSearch("")}>Clear</button>
              )}
            </div>
            {searchTerm && (
              <span className="book-count" role="status">
                {visibleBooks.length} {visibleBooks.length === 1 ? "match" : "matches"}
              </span>
            )}
            <div className="view-switch" role="group" aria-label="Book layout">
              <button type="button" aria-pressed={view === "grid"} onClick={() => setView("grid")}><Icon name="grid" /> Grid</button>
              <button type="button" aria-pressed={view === "list"} onClick={() => setView("list")}><Icon name="list" /> List</button>
            </div>
          </div>
          {visibleBooks.length ? (
            <ul className={view === "list" ? "book-list book-list-rows" : "book-list"}>
              {visibleBooks.map(book => (
                <li key={book.id}>
                  <button type="button" onClick={() => navigate(`/books/${book.id}/customers`)}>
                    <span className="book-initial" aria-hidden="true">{Array.from(book.business_name)[0]}</span>
                    <span className="book-summary">
                      <strong>{book.business_name}</strong>
                      <span>{book.is_owner ? "Owner" : "Staff access"}</span>
                      {book.business_type && <span>{book.business_type}</span>}
                      <span>{book.location || "No address added"}</span>
                    </span>
                    <span className="book-open">Open book <Icon name="next" /></span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="search-empty">No books match your search.</p>
          )}
        </div>
      )}
      {showForm && (
        <form className="book-form" onSubmit={createBook}>
          <label htmlFor="businessName">Business name</label>
          <input id="businessName" name="businessName" maxLength={120} required disabled={saving} />
          <label htmlFor="businessType">Business type <span className="optional">(optional)</span></label>
          <select id="businessType" name="businessType" disabled={saving} defaultValue="">
            <option value="">Select business type</option>
            <option value="Retailer">Retailer — I sell goods to customers</option>
            <option value="Wholesaler">Wholesaler — I sell goods in bulk</option>
            <option value="Manufacturer">Manufacturer — I make and sell goods</option>
            <option value="Distributor">Distributor — I supply goods to retailers</option>
            <option value="Services">Services — I provide services</option>
            <option value="Agriculture">Agriculture — I grow or trade farm produce</option>
            <option value="Food & Hospitality">Food &amp; Hospitality — I run a food or hospitality business</option>
            <option value="Others">Others — My business type is not listed</option>
          </select>
          <label htmlFor="location">Business address <span className="optional">(optional)</span></label>
          <textarea id="location" rows={3} maxLength={240} disabled={saving || locating}
            value={location} onChange={event => setLocation(event.target.value)} />
          <div className="auth-actions">
            <button type="button" disabled={locating || saving} onClick={useCurrentLocation}
              aria-describedby="location-lookup-note">
              {locating ? "Finding your location…" : "Use my current location"}
            </button>
          </div>
          <p className="book-note" id="location-lookup-note">
            This sends your current coordinates to {geoapifyKey ? "Geoapify" : "BigDataCloud"} to look up the address.
          </p>
          {locationStatus && <p className="book-note" role="status">{locationStatus}</p>}
          {locationError && <p className="auth-error" role="alert">{locationError}</p>}
          <div className="book-form-actions">
            <button type="submit" disabled={saving || locating}>{saving ? "Creating…" : "Create book"}</button>
            {books.length > 0 && (
              <button className="button-secondary" type="button" disabled={saving || locating} onClick={closeForm}>Cancel</button>
            )}
          </div>
        </form>
      )}
      {error && <p className="auth-error" role="alert">{error}</p>}
    </>
  );
}
