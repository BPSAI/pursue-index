// RG 5c's strict byte-history run (PURSUE_STRICT_INVARIANTS=1), end to end,
// over a scratch copy of the checkout layout (GR3.11).
//
// Strict mode exists so CI never silently skips a check whose input is
// missing. The bytes registry is the one exception: it is backup state, so a
// missing or malformed registry prints a WARN line and the run still passes.
// Every other missing input still fails a strict run, and the
// byte-history ⊆ manifest check still fails on an orphan card.

import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const SCRIPTS = [
  "build_byte_history.test.mjs", "build_byte_history.mjs",
  "byte_history_invariants.mjs", "_bytes_registry.mjs",
];
const SHA_A = "a".repeat(64);
const SHA_B = "b".repeat(64);
const regRow = (sha, at) => JSON.stringify({
  card_id: "c1", byte_sha256: sha, byte_size: 1, fetched_at: at,
  archive_key: `archive/${sha}.pdf`, asset_filename: "c1.pdf", asset_url: "https://x/c1.pdf",
});

/** A checkout-shaped scratch tree; `over` replaces (or, as null, omits) a file. */
function layout(t, over = {}) {
  const root = mkdtempSync(join(tmpdir(), "gr311-strict-run-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  mkdirSync(join(root, "web/scripts"), { recursive: true });
  mkdirSync(join(root, "web/src/data"), { recursive: true });
  mkdirSync(join(root, "data"), { recursive: true });
  for (const name of SCRIPTS) copyFileSync(resolve(here, name), join(root, "web/scripts", name));
  const files = {
    "data/asset-bytes-registry.jsonl": `${regRow(SHA_A, "2026-01-01")}\n${regRow(SHA_B, "2026-02-01")}\n`,
    "data/byte-history-exclusions.json": JSON.stringify({ version: 1, exclusions: [] }),
    "web/src/data/verdict-bundle.json": JSON.stringify({ verdicts: {} }),
    "web/src/data/byte-history.json": JSON.stringify({ c1: [] }),
    "web/src/data/manifest.json": JSON.stringify({ cards: [{ card_id: "c1" }] }),
    ...over,
  };
  for (const [rel, text] of Object.entries(files)) {
    if (text !== null) writeFileSync(join(root, rel), text);
  }
  return root;
}

function strictRun(root) {
  const env = { ...process.env, PURSUE_STRICT_INVARIANTS: "1" };
  // A nested runner must not think it is a child of this one.
  delete env.NODE_TEST_CONTEXT;
  delete env.NODE_OPTIONS;
  delete env.GITHUB_ACTIONS;
  const res = spawnSync(
    process.execPath,
    ["--test", "--test-reporter=spec", "web/scripts/build_byte_history.test.mjs"],
    { cwd: root, env, encoding: "utf8" },
  );
  return { code: res.status, out: `${res.stdout}${res.stderr}` };
}

const warnLines = (out) => out.split("\n").filter((l) => l.startsWith("WARN: "));

describe("strict byte-history run: the registry is backup state", () => {
  test("with the registry present, the run passes with no registry warning", (t) => {
    const { code, out } = strictRun(layout(t));
    assert.equal(code, 0, out);
    assert.deepEqual(warnLines(out).filter((l) => /unavailable/.test(l)), [], out);
  });

  test("with the registry missing, the run passes and warns naming it", (t) => {
    const { code, out } = strictRun(layout(t, { "data/asset-bytes-registry.jsonl": null }));
    assert.equal(code, 0, out);
    const warns = warnLines(out);
    assert.ok(warns.length >= 1, out);
    for (const w of warns) assert.match(w, /asset-bytes-registry\.jsonl unavailable \(the file is missing\)/);
  });

  test("with one malformed registry line, the run passes and warns naming the line", (t) => {
    const bad = `${regRow(SHA_A, "2026-01-01")}\n{not json\n`;
    const { code, out } = strictRun(layout(t, { "data/asset-bytes-registry.jsonl": bad }));
    assert.equal(code, 0, out);
    assert.ok(warnLines(out).some((w) => /asset-bytes-registry\.jsonl unavailable \(line 2/.test(w)), out);
  });
});

describe("strict byte-history run: what still fails", () => {
  test("a byte-history card not in the manifest fails the run", (t) => {
    const { code, out } = strictRun(layout(t, {
      "web/src/data/byte-history.json": JSON.stringify({ c1: [], gone: [] }),
    }));
    assert.notEqual(code, 0, out);
    assert.match(out, /not in manifest\.json/);
  });

  for (const rel of [
    "data/byte-history-exclusions.json",
    "web/src/data/byte-history.json",
    "web/src/data/manifest.json",
    "web/src/data/verdict-bundle.json",
  ]) {
    test(`a missing ${rel} still fails a strict run`, (t) => {
      const { code, out } = strictRun(layout(t, { [rel]: null }));
      assert.notEqual(code, 0, out);
      assert.match(out, /\[strict-invariants\] required data file missing/);
    });
  }
});
