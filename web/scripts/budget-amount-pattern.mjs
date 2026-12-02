// Detector for a dollar amount stated in page text. Used by
// test-api-page.mjs; kept separate so its own cases run without a build.
//
// The page text is normalised first (tags removed, entities decoded,
// thousands separators and word separators folded), then matched, so a
// split like `$<span>100</span>` or `&#36;100` reads the same as `$100`.

const NAMED_ENTITIES = {
  dollar: "$", nbsp: " ", ensp: " ", emsp: " ", thinsp: " ", amp: "&",
  comma: ",", period: ".", hyphen: "-", dash: "-", lpar: "(", rpar: ")",
};

const UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
  "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
  "seventeen", "eighteen", "nineteen"];
const TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty",
  "ninety"];

function decodeEntities(text) {
  return text
    .replace(/&#x([0-9a-f]+);?/gi, (_, h) => safeChar(parseInt(h, 16)))
    .replace(/&#(\d+);?/g, (_, d) => safeChar(parseInt(d, 10)))
    .replace(/&([a-z]+);/gi, (m, n) => NAMED_ENTITIES[n.toLowerCase()] ?? m);
}

function safeChar(code) {
  return code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : "";
}

export function normalise(html) {
  let text = decodeEntities(String(html).replace(/<[^>]*>/g, ""));
  text = text.replace(/[\s  -  ]+/g, " ");
  // 1,500 / 1 500 / 1_500 -> 1500 (groups of exactly three digits).
  for (let prev = ""; prev !== text;) {
    prev = text;
    text = text.replace(/(\d)[,_ ](\d{3})(?!\d)/g, "$1$2");
  }
  return text.replace(/(\p{L})[-‐-―](?=\p{L})/gu, "$1 ").replace(/ and /gi, " ");
}

function words(n) {
  if (n < 20) return UNITS[n];
  if (n < 100) return TENS[Math.floor(n / 10)] + (n % 10 ? " " + UNITS[n % 10] : "");
  if (n < 1000) {
    return UNITS[Math.floor(n / 100)] + " hundred" + (n % 100 ? " " + words(n % 100) : "");
  }
  if (n < 1e6) {
    return words(Math.floor(n / 1000)) + " thousand" + (n % 1000 ? " " + words(n % 1000) : "");
  }
  return String(n);
}

function wordForms(n) {
  const spelled = words(n);
  const forms = [spelled];
  if (/^one (hundred|thousand)\b/.test(spelled)) forms.push(spelled.replace(/^one /, "a "));
  return forms;
}

export function budgetAmountPattern(amount) {
  const n = String(amount);
  const unit = String.raw`(?:USD|US\s*dollars?|dollars?|bucks?)\b`;
  const num = String.raw`(?<![\d.,])${n}(?:[.,]0+)?(?![\d]|[.,]\d)`;
  const spelled = wordForms(Number(amount)).join("|");
  return new RegExp(
    [
      String.raw`(?:\$|USD|US\$)\s*${num}`,
      String.raw`${num}\s*${unit}`,
      String.raw`\b(?:${spelled})\s+${unit}`,
    ].join("|"),
    "i",
  );
}

export function statesBudgetAmount(html, amount) {
  return budgetAmountPattern(amount).test(normalise(html));
}
