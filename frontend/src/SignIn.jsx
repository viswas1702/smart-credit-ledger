import React, { useCallback, useEffect, useState } from "react";
import WorkspaceRoutes from "./WorkspaceRoutes.jsx";
import { Link, useNavigate } from "react-router-dom";
import Chat from "./Chat.jsx";
import Icon from "./Icon.jsx";
import shop from "./shop.svg";
import { apiRequest } from "./api.js";

const sessionKey = "ledger.session";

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
  const [phone, setPhone] = useState(
    import.meta.env.DEV ? import.meta.env.VITE_LOCAL_TEST_PHONE || "+91" : "+91"
  );
  const [code, setCode] = useState("");
  const [codeSent, setCodeSent] = useState(false);
  const [resendAt, setResendAt] = useState(0);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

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

  useEffect(() => {
    if (!resendAt) return;
    function updateCountdown() {
      const remaining = Math.max(0, Math.ceil((resendAt - Date.now()) / 1000));
      setSecondsLeft(remaining);
      if (!remaining) setResendAt(0);
    }
    updateCountdown();
    const interval = setInterval(updateCountdown, 1000);
    return () => clearInterval(interval);
  }, [resendAt]);

  async function sendCode() {
    if (busy || (codeSent && resendAt > Date.now())) return;
    const normalized = phone.replace(/[\s()-]/g, "");
    if (!/^\+[1-9][0-9]{7,14}$/.test(normalized)) {
      setError("Enter a mobile number with its country code, such as +91.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await authRequest("otp", { method: "POST", body: { phone: normalized } });
      setPhone(normalized);
      setCode("");
      setSecondsLeft(result.resend_after);
      setResendAt(Date.now() + result.resend_after * 1000);
      setCodeSent(true);
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function submit(event) {
    event.preventDefault();
    if (!codeSent) {
      await sendCode();
      return;
    }
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await authRequest("verify", { method: "POST", body: { phone, code } });
      sessionStorage.setItem(sessionKey, result.token);
      setToken(result.token);
      setUser({ phone: result.phone });
      resetCode();
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }

  function resetCode() {
    setCodeSent(false);
    setCode("");
    setResendAt(0);
    setSecondsLeft(0);
    setError("");
  }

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
            ) : (
              <form onSubmit={submit} aria-busy={busy}>
                <span className="eyebrow">{codeSent ? "02 / Verification" : "01 / Mobile number"}</span>
                <h1>{codeSent ? "Verify your number" : "Sign in"}</h1>
                {codeSent ? (
                  <>
                    <p className="form-intro">Enter the code we sent to <strong>{phone}</strong>.</p>
                    <label htmlFor="code">Six-digit code</label>
                    <input key="code" id="code" className="code-input" inputMode="numeric" autoComplete="one-time-code"
                      pattern="[0-9]{6}" maxLength={6} required value={code}
                      onChange={event => setCode(event.target.value)} />
                  </>
                ) : (
                  <>
                    <p className="form-intro">We’ll text you a one-time code.</p>
                    <label htmlFor="phone">Mobile number</label>
                    <div className="phone-field">
                      <Icon name="phone" />
                      <input key="phone" id="phone" type="tel" autoComplete="tel" maxLength={24}
                        required value={phone} onChange={event => setPhone(event.target.value)} />
                    </div>
                  </>
                )}
                <button className="auth-submit" type="submit" disabled={busy}>
                  {busy ? (codeSent ? "Verifying…" : "Sending…") : (codeSent ? "Verify code" : "Send code")}
                  <Icon name="next" />
                </button>
                {codeSent && (
                  <div className="auth-actions">
                    <button type="button" disabled={busy || secondsLeft > 0} onClick={sendCode}>
                      {secondsLeft > 0 ? `Resend in ${secondsLeft}s` : "Resend code"}
                    </button>
                    <button type="button" disabled={busy} onClick={resetCode}>Change number</button>
                  </div>
                )}
                {error && <p className="auth-error" role="alert">{error}</p>}
              </form>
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
