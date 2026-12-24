// Tests for byte_history_invariants.mjs.
//
// The asset-bytes registry is written by the backup archive. The operator
// ruled that backup-archive state does not gate shipping, so the registry
// invariants (URL-stability, stale exclusions) report a WARN line (and a
// GitHub annotation in CI) instead of failing. byte-history ⊆ manifest is a
// public-site check (a cross-link that 404s) and still throws.

import { describe, test } from "node:test";
import assert from "node:assert/strict";

import {
  assertByteHistoryInManifest,
  escapeWorkflowData,
  findStaleExclusions,
  findUrlInstability,
  warnRegistryInvariant,
} from "./byte_history_invariants.mjs";

const SHA_A = "a".repeat(64);
const SHA_B = "b".repeat(64);

function capture() {
  const lines = [];
  return { lines, log: (line) => lines.push(line) };
}

describe("registry invariants are warn-only", () => {
  test("a card with two asset_urls is an offender, unless excluded", () => {
    const rows = [
      { card_id: "c1", byte_sha256: SHA_A, asset_url: "https://x/1.pdf" },
      { card_id: "c1", byte_sha256: SHA_B, asset_url: "https://x/2.pdf" },
    ];
    assert.deepEqual(findUrlInstability(rows, new Set()), [
      { card_id: "c1", urls: ["https://x/1.pdf", "https://x/2.pdf"] },
    ]);
    assert.deepEqual(findUrlInstability(rows, new Set([`c1|${SHA_B}`])), []);
  });

  test("an exclusion with no registry row is stale", () => {
    const rows = [{ card_id: "c1", byte_sha256: SHA_A }];
    const doc = { exclusions: [{ card_id: "c1", byte_sha256: SHA_A }, { card_id: "c2", byte_sha256: SHA_B }] };
    assert.deepEqual(findStaleExclusions(doc, rows), [{ card_id: "c2", byte_sha256: SHA_B }]);
  });

  test("offenders print one WARN line naming the backup state, and do not throw", () => {
    const out = capture();
    const n = warnRegistryInvariant("URL-stability invariant", [{ card_id: "c1" }], {
      log: out.log,
      env: {},
    });
    assert.equal(n, 1);
    assert.equal(out.lines.length, 1, out.lines.join("\n"));
    assert.match(out.lines[0], /^WARN: /);
    assert.match(out.lines[0], /URL-stability invariant/);
    assert.match(out.lines[0], /backup archive/);
    assert.match(out.lines[0], /not a ship blocker/);
    assert.match(out.lines[0], /c1/);
  });

  test("in GitHub Actions the warning is also a ::warning annotation", () => {
    const out = capture();
    warnRegistryInvariant("stale-exclusion check", [{ card_id: "c2" }], {
      log: out.log,
      env: { GITHUB_ACTIONS: "true" },
    });
    assert.equal(out.lines.length, 2, out.lines.join("\n"));
    assert.match(out.lines[1], /^::warning title=[^:]*registry[^:]*::/);
    assert.match(out.lines[1], /not a ship blocker/);
  });

  test("escapeWorkflowData encodes % first, then CR and LF", () => {
    assert.equal(escapeWorkflowData("a%b\r\nc"), "a%25b%0D%0Ac");
    assert.equal(escapeWorkflowData("%0A"), "%250A");
  });

  test("the ::warning message is escaped; the WARN line is unchanged", () => {
    const out = capture();
    const label = "bad%label\r\nline";
    const offenders = [{ card_id: "c%1\r\n::error::x" }];
    warnRegistryInvariant(label, offenders, { log: out.log, env: { GITHUB_ACTIONS: "true" } });
    assert.equal(out.lines.length, 2);
    const plain =
      `${label}: 1 offender(s) in the asset-bytes registry, which ` +
      `the backup archive writes; not a ship blocker: ${JSON.stringify(offenders)}`;
    assert.equal(out.lines[0], `WARN: ${plain}`);
    assert.doesNotMatch(out.lines[1], /[\r\n]/);
    assert.match(out.lines[1], /bad%25label%0D%0Aline/);
    assert.match(out.lines[1], /c%251/);
  });

  test("no offenders: silent", () => {
    const out = capture();
    assert.equal(warnRegistryInvariant("x", [], { log: out.log, env: { GITHUB_ACTIONS: "true" } }), 0);
    assert.deepEqual(out.lines, []);
  });
});

describe("byte-history ⊆ manifest stays blocking", () => {
  test("a byte-history card missing from the manifest throws", () => {
    assert.throws(
      () => assertByteHistoryInManifest({ gone: [] }, { cards: [{ card_id: "kept" }] }),
      /gone/,
    );
  });

  test("every byte-history card in the manifest passes", () => {
    assertByteHistoryInManifest({ kept: [] }, { cards: [{ card_id: "kept" }] });
  });
});
