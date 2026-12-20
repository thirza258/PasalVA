import test from "node:test";
import assert from "node:assert/strict";

import {
  DEFAULT_LOCALE,
  normalizeLocale,
  resolveText,
  translate,
} from "../lib/i18n.js";
import {
  formatDate,
  formatNumber,
  relativeTime,
  riskLevelLabel,
  setFormatLocale,
  sourceClassLabel,
  sourceKindLabel,
} from "../lib/format.js";
import {
  PRIMARY_NAV,
  SECONDARY_NAV,
  getNavItems,
  getPageLabel,
} from "../components/layout/navigation.js";

test("normalizeLocale defaults to id and recognizes en", () => {
  assert.equal(DEFAULT_LOCALE, "id");
  assert.equal(normalizeLocale("en"), "en");
  assert.equal(normalizeLocale("id"), "id");
  assert.equal(normalizeLocale("fr"), "id");
  assert.equal(normalizeLocale(null), "id");
});

test("resolveText picks Indonesian by default and English for en", () => {
  assert.equal(resolveText("id", "Beranda", "Home"), "Beranda");
  assert.equal(resolveText("en", "Beranda", "Home"), "Home");
  assert.equal(resolveText(undefined, "Beranda", "Home"), "Beranda");
});

test("translate resolves nested keys and falls back cleanly", () => {
  assert.equal(translate("id", "nav.research"), "Riset Hukum");
  assert.equal(translate("en", "nav.research"), "Legal Research");
  assert.equal(translate("en", "status.ready"), "System ready");
  assert.equal(translate("id", "status.ready"), "Sistem siap");
  assert.equal(translate("en", "missing.key", "Fallback"), "Fallback");
});

test("navigation helpers localize every primary and secondary route", () => {
  assert.equal(getPageLabel("landing", "en"), "Home");
  assert.equal(getPageLabel("landing", "id"), "Beranda");
  const enPrimary = getNavItems(PRIMARY_NAV, "en");
  const enSecondary = getNavItems(SECONDARY_NAV, "en");
  assert.equal(enPrimary[0].label, "Overview");
  assert.equal(enSecondary.find((item) => item.id === "settings")?.label, "Settings");
});

test("formatters support switching between id and en and restore id", () => {
  try {
    setFormatLocale("en");
    assert.equal(formatNumber(12000), "12,000");
    assert.equal(sourceKindLabel("verified"), "Verified source");
    assert.equal(sourceClassLabel("court_decision"), "Court decision");
    assert.equal(riskLevelLabel("critical"), "Critical");
    assert.equal(relativeTime(null), "never");
    assert.match(formatDate("2026-12-10"), /Dec/);

    setFormatLocale("id");
    assert.equal(formatNumber(12000), "12.000");
    assert.equal(sourceKindLabel("verified"), "Sumber terverifikasi");
    assert.equal(riskLevelLabel("critical"), "Kritis");
    assert.equal(relativeTime(null), "belum pernah");
  } finally {
    setFormatLocale("id");
  }
});
