import assert from "node:assert/strict";
import test from "node:test";
import { parsePaise } from "./amount.js";

test("convert exact rupees and paise without floating-point rounding", () => {
  assert.equal(parsePaise(" 50 "), 5000);
  assert.equal(parsePaise("1.2"), 120);
  assert.equal(parsePaise("0.29"), 29);
  assert.equal(parsePaise("99999999.99"), 9999999999);
  assert.equal(parsePaise("0.00"), 0);
  for (const input of ["", "-5", "1.012", "1e5", "100000000"]) assert.equal(parsePaise(input), null);
});
