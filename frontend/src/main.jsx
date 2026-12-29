import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

const apiUrl = (import.meta.env.VITE_API_URL || "").trim().replace(/\/+$/, "");

function App() {
  const [status, setStatus] = useState("Checking connection…");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function checkConnection() {
      try {
        const response = await fetch(`${apiUrl}/api/health`, { signal: controller.signal, cache: "no-store" });
        const healthy = response.ok && (await response.json()).status === "ok";
        setStatus(healthy ? "Connected" : "Unavailable");
      } catch {
        if (!controller.signal.aborted) setStatus("Unavailable");
      }
    }
    checkConnection();
    return () => controller.abort();
  }, [attempt]);

  function retry() {
    setStatus("Checking connection…");
    setAttempt(value => value + 1);
  }

  return (
    <main>
      <header>smart-credit-ledger</header>
      <section>
        <h1>Database connection</h1>
        <p role="status">{status}</p>
        <button onClick={retry} disabled={status === "Checking connection…"}>Check again</button>
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
