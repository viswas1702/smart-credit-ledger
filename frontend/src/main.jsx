import React from "react";
import { createRoot } from "react-dom/client";
import SignIn from "./SignIn.jsx";
import "./style.css";

function App() {
  return (
    <main>
      <header>smart-credit-ledger</header>
      <section>
        <SignIn />
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
