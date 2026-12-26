import test from "node:test";
import assert from "node:assert/strict";

import { statesBudgetAmount } from "./budget-amount-pattern.mjs";

const AMOUNT = 100;

const STATED = [
  "$100",
  "$ 100",
  "$100.00",
  "$100.0",
  "100 USD",
  "100.00 USD",
  "100 dollars",
  "100 Dollar",
  "USD 100",
  "USD100",
  "US$100",
  "$<span>100</span>",
  "&#36;100",
  "&#x24;100",
  "&dollar;100",
  "$&nbsp;100",
  "1<span>00</span> USD",
  "<b>$</b><b>100</b>",
  "one hundred dollars",
  "One-Hundred USD",
  "a hundred dollars",
  "$100,00",
];

const NOT_STATED = [
  "a global daily cap applies",
  "$10",
  "$1000",
  "$1,000",
  "1000 USD",
  "$100.50 is not it",
  "100 chats per hour",
  "one hundred chats",
  "10 dollars",
  "page 100 of the report",
];

for (const text of STATED) {
  test(`states the amount: ${text}`, () => {
    assert.equal(statesBudgetAmount(text, AMOUNT), true);
  });
}

for (const text of NOT_STATED) {
  test(`does not state the amount: ${text}`, () => {
    assert.equal(statesBudgetAmount(text, AMOUNT), false);
  });
}

test("thousands separators in a larger amount are recognised", () => {
  assert.equal(statesBudgetAmount("$1,500", 1500), true);
  assert.equal(statesBudgetAmount("1,500 USD", 1500), true);
  assert.equal(statesBudgetAmount("1 500 dollars", 1500), true);
  assert.equal(statesBudgetAmount("one thousand five hundred dollars", 1500), true);
  assert.equal(statesBudgetAmount("$15,000", 1500), false);
});
