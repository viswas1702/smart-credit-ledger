import { test } from "node:test";
import assert from "node:assert/strict";
import { customerContact } from "./customerContact.js";

test("Indian mobile number creates encoded reminder and call links", () => {
  const contact = customerContact("98765 43210", "Ravi & family", "A & B Store", 12345);
  assert.equal(contact.call, "tel:+919876543210");
  const whatsapp = new URL(contact.whatsapp);
  assert.equal(whatsapp.pathname, "/919876543210");
  assert.match(whatsapp.searchParams.get("text"), /Ravi & family/);
  assert.match(whatsapp.searchParams.get("text"), /₹123.45/);
  assert.match(decodeURIComponent(contact.sms), /A & B Store/);
});

test("International country codes are preserved and ambiguous numbers rejected", () => {
  assert.equal(customerContact("+44 7700 900123", "Ravi", "Shop", 100).call, "tel:+447700900123");
  assert.equal(customerContact("1234567", "Ravi", "Shop", 100), null);
});
