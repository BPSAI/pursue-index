// Read data/asset-bytes-registry.jsonl for the byte-derived payloads.
//
// The registry is written by the backup archive, and the operator ruled that
// backup state never blocks shipping. So a missing registry, or one with a
// malformed line, is not an error here: the reader reports why it cannot be
// used, and the caller warns, skips its byte-derived output and keeps the last
// committed payload. One bad line makes the whole file unusable: dropping just
// that line could drop a card's newest fetch and show an older one as current.

import * as fs from "node:fs";

export const REGISTRY_NAME = "data/asset-bytes-registry.jsonl";

/** Parse registry text: `{ rows, problem: null }`, or `{ rows: null, problem }`. */
export function parseBytesRegistry(text) {
  const rows = [];
  const lines = text.split("\n");
  for (let i = 0; i < lines.length; i++) {
    if (!lines[i].trim()) continue;
    let value;
    try {
      value = JSON.parse(lines[i]);
    } catch (err) {
      const why = err instanceof Error ? err.message : String(err);
      return { rows: null, problem: `line ${i + 1} is not valid JSON (${why})` };
    }
    if (value === null || typeof value !== "object" || Array.isArray(value)) {
      return { rows: null, problem: `line ${i + 1} is not a JSON object` };
    }
    rows.push(value);
  }
  return { rows, problem: null };
}

/** Read the registry at `path`; a missing file is a problem, not a throw. */
export function readBytesRegistry(path, { existsSync = fs.existsSync, readFileSync = fs.readFileSync } = {}) {
  if (!existsSync(path)) return { rows: null, problem: "the file is missing" };
  return parseBytesRegistry(readFileSync(path, "utf8"));
}

/**
 * Report an unusable registry without failing: one `WARN:` line naming the
 * registry, the reason and what was skipped, and under GitHub Actions a
 * `::warning` annotation. Builders log to stderr (the rebuild discards their
 * stdout); the test files pass console.log, which the spec reporter shows.
 */
export function warnBytesRegistry(problem, skipped, { log = console.error, env = process.env } = {}) {
  const message =
    `${REGISTRY_NAME} unavailable (${problem}): ${skipped}. ` +
    "The backup archive writes this file; not a ship blocker";
  log(`WARN: ${message}`);
  if (env.GITHUB_ACTIONS === "true") {
    log(`::warning title=backup registry::${message.replace(/\r?\n/g, " ")}`);
  }
}
