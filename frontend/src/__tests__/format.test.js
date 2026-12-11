import test from "node:test";
import assert from "node:assert/strict";

import {
  duration,
  formatDate,
  formatNumber,
  riskLevelLabel,
  sourceClassLabel,
  sourceKindLabel,
  titleCase,
  toneForStatus,
  truncate,
} from "../lib/format.js";
import { PRIMARY_NAV, SECONDARY_NAV } from "../components/layout/navigation.js";

test("formatNumber handles missing values and Indonesian separators", () => {
  assert.equal(formatNumber(null), "—");
  assert.equal(formatNumber(12000), "12.000");
});

test("duration switches between ms and seconds", () => {
  assert.equal(duration(140), "140 ms");
  assert.equal(duration(2400), "2.4 s");
  assert.equal(duration(15000), "15 s");
});

test("dates degrade gracefully", () => {
  assert.equal(formatDate(null), "—");
  assert.equal(formatDate("not-a-date"), "not-a-date");
  assert.match(formatDate("2026-12-10"), /2026/);
});

test("status tones map to accessible semantic tones", () => {
  assert.equal(toneForStatus("sufficient"), "success");
  assert.equal(toneForStatus("dicabut"), "danger");
  assert.equal(toneForStatus("diubah"), "warning");
  assert.equal(toneForStatus("unknown-value"), "neutral");
});

test("labels distinguish verified from demonstration data", () => {
  assert.equal(sourceKindLabel("verified"), "Sumber terverifikasi");
  assert.equal(sourceKindLabel("demonstration"), "Data demonstrasi");
  assert.equal(sourceClassLabel("primary_legislation"), "Peraturan primer");
  assert.equal(sourceClassLabel("court_decision"), "Putusan pengadilan");
  assert.equal(riskLevelLabel("critical"), "Kritis");
  assert.equal(titleCase("employment_law"), "Employment Law");
});

test("truncate preserves short text and shortens long text", () => {
  assert.equal(truncate("abc", 10), "abc");
  assert.equal(truncate("abcdefghij", 6), "abcde…");
});

test("primary and secondary navigation cover every platform section", () => {
  const ids = [...PRIMARY_NAV, ...SECONDARY_NAV].map((item) => item.id);
  for (const expected of [
    "overview",
    "research",
    "documents",
    "graph",
    "compliance",
    "history",
    "benchmark",
    "sources",
    "monitoring",
    "models",
    "settings",
    "documentation",
  ]) {
    assert.ok(ids.includes(expected), `missing navigation item ${expected}`);
  }
});