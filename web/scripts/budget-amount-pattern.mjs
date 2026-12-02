// Detector for a dollar amount stated in page text. Used by
// test-api-page.mjs; kept separate so its own cases run without a build.

export function budgetAmountPattern(amount) {
  return new RegExp(
    String.raw`\$\s*${amount}(?:\.0+)?\b|\b${amount}(?:\.0+)?\s*(?:USD|dollars?)\b`,
    "i",
  );
}

export function statesBudgetAmount(html, amount) {
  return budgetAmountPattern(amount).test(html);
}
