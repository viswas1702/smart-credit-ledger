import React from "react";
import { Link, Navigate, Route, Routes } from "react-router-dom";
import Books from "./Books.jsx";

export default function WorkspaceRoutes(props) {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/books" replace />} />
      <Route path="/books" element={<Books {...props} />} />
      <Route path="/books/:bookId/staff" element={<Books {...props} />} />
      <Route path="/books/:bookId/customers" element={<Books {...props} />} />
      <Route path="/books/:bookId/customers/add" element={<Books {...props} />} />
      <Route path="/books/:bookId/customers/:customerId/ledger" element={<Books {...props} />} />
      <Route path="*" element={<div><h1>Page not found</h1><Link to="/books">Back to books</Link></div>} />
    </Routes>
  );
}
