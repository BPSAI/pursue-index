// A missing or malformed asset-bytes registry warns and skips the byte-derived
// output; it never fails the ship path (GR3.11).
//
// The registry is written by the backup archive, and the operator ruled that
// backup state never blocks shipping. Each reader prints a WARN line naming
// the registry and the reason, keeps the last committed payload (or writes an
// empty one where none exists), and exits 0.

import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { readBytesRegistry, warnBytesRegistry } from "./_bytes_registry.mjs";
import { writeByteHistory } from "./build_byte_history.mjs";

const SHA_A = "a".repeat(64);
const SHA_B = "b".repeat(64);
const row = (card_id, byte_sha256, fetched_at) => ({
  card_id, byte_sha256, fetched_at, byte_size: 1, archive_key: `archive/${byte_sha256}.pdf`,
  asset_filename: "x.pdf", asset_url: "https://x/x.pdf",
});

function capture() {
  const lines = [];
  return { lines, log: (line) => lines.push(line) };
}

function scratch(t) {
  const dir = mkdtempSync(join(tmpdir(), "gr311-bytes-registry-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return dir;
}

describe("readBytesRegistry", () => {
  test("a well-formed registry gives its rows", (t) => {
    const path = join(scratch(t), "r.jsonl");
    writeFileSync(path, `${JSON.stringify(row("c1", SHA_A, "2026-01-01"))}\n\n`);
    const got = readBytesRegistry(path);
    assert.equal(got.problem, null);
    assert.deepEqual(got.rows.map((r) => r.card_id), ["c1"]);
  });

  test("a missing registry has no rows and says it is missing", (t) => {
    const got = readBytesRegistry(join(scratch(t), "absent.jsonl"));
    assert.equal(got.rows, null);
    assert.match(got.problem, /missing/);
  });

  test("one malformed line makes the whole registry unusable, naming the line", (t) => {
    const path = join(scratch(t), "r.jsonl");
    writeFileSync(path, `${JSON.stringify(row("c1", SHA_A, "2026-01-01"))}\n{not json\n`);
    const got = readBytesRegistry(path);
    assert.equal(got.rows, null);
    assert.match(got.problem, /line 2/);
  });

  test("a line that is JSON but not an object is malformed", (t) => {
    const path = join(scratch(t), "r.jsonl");
    writeFileSync(path, "[1, 2]\n");
    assert.match(readBytesRegistry(path).problem, /line 1.*not a JSON object/);
  });
});

describe("warnBytesRegistry", () => {
  test("prints one warning line naming the registry, the reason and what was skipped", () => {
    const out = capture();
    warnBytesRegistry("the file is missing", "byte-history keeps the committed payload", {
      log: out.log, env: {},
    });
    assert.equal(out.lines.length, 1, out.lines.join("\n"));
    assert.match(out.lines[0], /^WARN: data\/asset-bytes-registry\.jsonl/);
    assert.match(out.lines[0], /the file is missing/);
    assert.match(out.lines[0], /byte-history keeps the committed payload/);
    assert.match(out.lines[0], /not a ship blocker/);
  });

  test("under GitHub Actions it is also a ::warning annotation", () => {
    const out = capture();
    warnBytesRegistry("line 2 is not valid JSON", "x", { log: out.log, env: { GITHUB_ACTIONS: "true" } });
    assert.equal(out.lines.length, 2);
    assert.match(out.lines[1], /^::warning title=backup registry::/);
  });
});

describe("build_byte_history: registry unavailable", () => {
  function paths(t, registryText) {
    const dir = scratch(t);
    const p = {
      registry: join(dir, "asset-bytes-registry.jsonl"),
      exclusions: join(dir, "byte-history-exclusions.json"),
      out: join(dir, "byte-history.json"),
    };
    if (registryText !== undefined) writeFileSync(p.registry, registryText);
    writeFileSync(p.exclusions, JSON.stringify({ exclusions: [] }));
    return p;
  }

  for (const [name, text] of [["missing", undefined], ["malformed", "{oops\n"]]) {
    test(`${name}: keeps the committed byte-history.json and warns`, (t) => {
      const p = paths(t, text);
      const committed = `${JSON.stringify({ c1: [{ byte_sha256: SHA_A }] }, null, 2)}\n`;
      writeFileSync(p.out, committed);
      const out = capture();
      writeByteHistory({ ...p, log: out.log, env: {} });
      assert.equal(readFileSync(p.out, "utf8"), committed);
      assert.equal(out.lines.filter((l) => l.startsWith("WARN: ")).length, 1, out.lines.join("\n"));
      assert.match(out.lines[0], /asset-bytes-registry\.jsonl/);
    });

    test(`${name}: with no committed payload writes an empty one`, (t) => {
      const p = paths(t, text);
      writeByteHistory({ ...p, log: () => {}, env: {} });
      assert.ok(existsSync(p.out));
      assert.deepEqual(JSON.parse(readFileSync(p.out, "utf8")), {});
    });
  }

  test("a well-formed registry still builds the history", (t) => {
    const rows = [row("m", SHA_A, "2026-01-01"), row("m", SHA_B, "2026-02-01")];
    const p = paths(t, rows.map((r) => JSON.stringify(r)).join("\n"));
    const out = capture();
    writeByteHistory({ ...p, log: out.log, env: {} });
    assert.deepEqual(Object.keys(JSON.parse(readFileSync(p.out, "utf8"))), ["m"]);
    assert.equal(out.lines.filter((l) => l.startsWith("WARN: ")).length, 0);
  });
});
