import React from "react";
import { createRoot } from "react-dom/client";
import SignIn from "./SignIn.jsx";
import { BrowserRouter } from "react-router-dom";
import "./style.css";

createRoot(document.getElementById("root")).render(<BrowserRouter><SignIn /></BrowserRouter>);
