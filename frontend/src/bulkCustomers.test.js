import assert from "node:assert/strict";
import test from "node:test";
import { parseLines, phoneKey, reviewRows } from "./bulkCustomers.js";

test("pasted names, spaced phones and tab-separated values stay editable", () => {
  assert.deepEqual(parseLines("Ravi Kumar +91 98765 43210\r\n\nఅనిత\t9123456789\nIncomplete"), [
    { name: "Ravi Kumar", phone: "+91 98765 43210" },
    { name: "అనిత", phone: "9123456789" },
    { name: "Incomplete", phone: "" },
  ]);
});

test("only complete, unique numbers are ready", () => {
  const rows = parseLines("Ravi 9876543210\nAnita +91 98765 43210\nJo 123\nSam 9123456789");
  const checked = reviewRows([...rows, { name: "", phone: "" }], new Set([phoneKey("+919123456789")]));
  assert.deepEqual(checked.map(row => row.issue), ["", "Repeated number", "Invalid phone", "Already in book", undefined]);
  assert.equal(checked[4].empty, true);
});
