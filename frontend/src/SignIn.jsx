import React, { useCallback, useEffect, useRef, useState } from "react";
import WorkspaceRoutes from "./WorkspaceRoutes.jsx";
import { Link, useNavigate } from "react-router-dom";
import Chat from "./Chat.jsx";
import Icon from "./Icon.jsx";
import shop from "./shop.svg";
import { apiRequest } from "./api.js";

const sessionKey = "ledger.session";
const phoneEmailEnabled = import.meta.env.VITE_PHONE_EMAIL_CLIENT_ID?.trim() &&
  (window.location.protocol === "https:" ||
   ["http://localhost:5173", "http://127.0.0.1:5173"].includes(window.location.origin));

function PageHeader({ user, busy, onSignOut }) {
  return (
    <header className="site-header">
      <div className="site-header-inner">
        <Link className="brand" to="/books" aria-label="Smart Credit Ledger home">
          <span className="brand-mark"><Icon name="book" /></span>
          <span className="brand-name">Smart Credit Ledger</span>
        </Link>
        {user && (
          <div className="account-bar">
            <span>{user.phone}</span>
            <button className="button-secondary" type="button" disabled={busy} onClick={onSignOut}>
              <Icon name="exit" /> Sign out
            </button>
          </div>
        )}
      </div>
    </header>
  );
}

function authRequest(path, options) {
  return apiRequest(`auth/${path}`, options);
}

export default function SignIn() {
  const navigate = useNavigate();
  const [token, setToken] = useState(() => sessionStorage.getItem(sessionKey));
  const [user, setUser] = useState(null);
  const [ledgerRevision, setLedgerRevision] = useState(0);
  const [restoring, setRestoring] = useState(Boolean(token));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const widget = useRef(null);

  const sessionExpired = useCallback(() => {
    sessionStorage.removeItem(sessionKey);
    setToken(null);
    setUser(null);
    setError("Session expired. Sign in again.");
  }, []);

  useEffect(() => {
    if (!restoring) return;
    const controller = new AbortController();
    authRequest("me", { token, signal: controller.signal })
      .then(setUser)
      .catch(error => {
        if (controller.signal.aborted) return;
        if (error.status === 401) {
          sessionStorage.removeItem(sessionKey);
          setToken(null);
        }
        setError(error.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setRestoring(false);
      });
    return () => controller.abort();
  }, [restoring, token]);

  async function verify(url) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await authRequest("phone-email", {
        method: "POST", body: { user_json_url: url }
      });
      sessionStorage.setItem(sessionKey, result.token);
      setToken(result.token);
      setUser({ phone: result.phone });
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!phoneEmailEnabled || user || restoring || busy) return;
    function receive(event) {
      if (!widget.current || event.source !== widget.current.contentWindow ||
          event.origin !== window.location.origin || event.data?.type !== "phone-email") return;
      if (typeof event.data.url !== "string" || !event.data.url) {
        setError("Phone.Email could not load. Refresh the page to try again.");
        return;
      }
      window.removeEventListener("message", receive);
      verify(event.data.url);
    }
    window.addEventListener("message", receive);
    return () => window.removeEventListener("message", receive);
  }, [user, restoring, busy]);

  async function signOut() {
    setBusy(true);
    setError("");
    try {
      await authRequest("logout", { method: "POST", token });
      navigate("/", { replace: true });
      sessionStorage.removeItem(sessionKey);
      setToken(null);
      setUser(null);
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={user ? "signed-in" : "welcome"}>
      <PageHeader user={user} busy={busy} onSignOut={signOut} />
      {!user && (
        <aside className="shop-scene">
          <p>Your shop’s credit,<br /><em>in one place.</em></p>
          <img src={shop} alt="" />
        </aside>
      )}
      <main className="site-main">
        {restoring ? (
          <p className="auth-card" role="status">Checking your session…</p>
        ) : (
          <div className={user ? "workspace" : "auth-card"}>
            {user ? (
              <WorkspaceRoutes token={token} onSessionExpired={sessionExpired} ledgerRevision={ledgerRevision} />
            ) : phoneEmailEnabled ? (
              <div aria-busy={busy}>
                <h1>Sign in</h1>
                <p className="form-intro">Verify your number in the Phone.Email popup.</p>
                {busy ? <p role="status">Verifying…</p> : (
                  <iframe ref={widget} title="Phone.Email verification" src="/phone-email.html"
                    width="100%" height="54" style={{ display: "block", border: 0 }} />
                )}
                {error && <p className="auth-error" role="alert">{error}</p>}
              </div>
            ) : (
              <p role="status">Phone sign-in is unavailable in this environment.</p>
            )}
            {user && error && <p className="auth-error" role="alert">{error}</p>}
          </div>
        )}
      </main>
      {user && <Chat key={token} token={token} onSessionExpired={sessionExpired}
        onSaved={() => setLedgerRevision(revision => revision + 1)} />}
    </div>
  );
}
