import React, { useEffect, useState } from "react";

const apiUrl = (import.meta.env.VITE_API_URL || "").trim().replace(/\/+$/, "");
const sessionKey = "ledger.session";

async function authRequest(path, { body, token, method = "GET", signal } = {}) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`${apiUrl}/api/auth/${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
    signal,
    cache: "no-store"
  });
  if (response.status === 204) return;
  const data = await response.json();
  if (!response.ok) {
    const message = typeof data.detail === "string" ? data.detail : "Check your details and try again.";
    throw Object.assign(new Error(message), { status: response.status });
  }
  return data;
}

export default function SignIn() {
  const [token, setToken] = useState(() => sessionStorage.getItem(sessionKey));
  const [user, setUser] = useState(null);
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
      sessionStorage.removeItem(sessionKey);
      setToken(null);
      setUser(null);
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }

  if (restoring) return <p role="status">Checking your session…</p>;

  return (
    <>
      <h1>{user ? "You’re signed in" : codeSent ? "Enter verification code" : "Sign in"}</h1>
      {user ? (
        <>
          <p>{user.phone}</p>
          <button disabled={busy} onClick={signOut}>Sign out</button>
        </>
      ) : (
        <form onSubmit={submit}>
          {codeSent ? (
            <>
              <p>We sent a code to {phone}.</p>
              <label htmlFor="code">Six-digit code</label>
              <input key="code" id="code" inputMode="numeric" autoComplete="one-time-code"
                pattern="[0-9]{6}" maxLength={6} required value={code}
                onChange={event => setCode(event.target.value)} />
            </>
          ) : (
            <>
              <label htmlFor="phone">Mobile number</label>
              <input key="phone" id="phone" type="tel" autoComplete="tel" maxLength={24}
                required value={phone} onChange={event => setPhone(event.target.value)} />
            </>
          )}
          <button type="submit" disabled={busy}>{codeSent ? "Verify code" : "Send code"}</button>
          {codeSent && (
            <div className="auth-actions">
              <button type="button" disabled={busy || secondsLeft > 0} onClick={sendCode}>
                {secondsLeft > 0 ? `Resend in ${secondsLeft}s` : "Resend code"}
              </button>
              <button type="button" disabled={busy} onClick={resetCode}>Change number</button>
            </div>
          )}
        </form>
      )}
      {error && <p className="auth-error" role="alert">{error}</p>}
    </>
  );
}
