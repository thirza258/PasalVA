import { DEFAULT_LOCALE, MESSAGES, normalizeLocale } from "./i18n.js";

let activeLocale = DEFAULT_LOCALE;

export function setFormatLocale(locale) {
  activeLocale = normalizeLocale(locale);
}

export function getFormatLocale() {
  return activeLocale;
}

export function formatNumber(value, options = {}, locale = activeLocale) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const intlLocale = normalizeLocale(locale) === "en" ? "en-US" : "id-ID";
  return new Intl.NumberFormat(intlLocale, options).format(Number(value));
}

export function formatDate(value, { includeTime = false, locale = activeLocale } = {}) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  const intlLocale = normalizeLocale(locale) === "en" ? "en-US" : "id-ID";
  return new Intl.DateTimeFormat(intlLocale, {
    day: "2-digit",
    month: "short",
    year: "numeric",
    ...(includeTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(date);
}

export function relativeTime(value, locale = activeLocale) {
  const resolvedLocale = normalizeLocale(locale);
  if (!value) return MESSAGES[resolvedLocale].format.never;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  const diff = Date.now() - date.getTime();
  const future = diff < 0;
  const seconds = Math.abs(diff) / 1000;
  const units =
    resolvedLocale === "en"
      ? [
          [60, "second"],
          [3600, "minute"],
          [86400, "hour"],
          [604800, "day"],
          [2629800, "week"],
          [31557600, "month"],
          [Infinity, "year"],
        ]
      : [
          [60, "detik"],
          [3600, "menit"],
          [86400, "jam"],
          [604800, "hari"],
          [2629800, "minggu"],
          [31557600, "bulan"],
          [Infinity, "tahun"],
        ];
  let divisor = 1;
  for (const [limit, label] of units) {
    if (seconds < limit) {
      const amount = Math.max(1, Math.floor(seconds / divisor));
      if (resolvedLocale === "en") {
        const unitLabel = amount === 1 ? label : `${label}s`;
        return future ? `in ${amount} ${unitLabel}` : `${amount} ${unitLabel} ago`;
      }
      return future ? `dalam ${amount} ${label}` : `${amount} ${label} lalu`;
    }
    divisor = limit;
  }
  return formatDate(value, { includeTime: true, locale: resolvedLocale });
}

export function duration(value) {
  if (value === null || value === undefined) return "—";
  if (value < 1000) return `${Math.round(value)} ms`;
  return `${(value / 1000).toFixed(value < 10000 ? 1 : 0)} s`;
}

export function bytes(value) {
  if (!value) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let size = Number(value);
  let index = 0;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  return `${size.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

const TONE_BY_STATUS = {
  ok: "success",
  ready: "success",
  succeeded: "success",
  sufficient: "success",
  verified: "success",
  berlaku: "success",
  degraded: "warning",
  partial: "warning",
  warning: "warning",
  outdated_warning: "warning",
  diubah: "warning",
  pending: "info",
  running: "info",
  configured: "info",
  on_demand: "info",
  skipped: "neutral",
  unknown: "neutral",
  failed: "danger",
  timeout: "danger",
  unreachable: "danger",
  insufficient: "danger",
  conflicting: "danger",
  dicabut: "danger",
  critical: "danger",
  high: "danger",
  medium: "warning",
  low: "info",
  informational: "neutral",
};

export function toneForStatus(status) {
  return TONE_BY_STATUS[String(status || "").toLowerCase()] || "neutral";
}

export function titleCase(value) {
  return String(value || "")
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function truncate(value, length = 120) {
  const text = String(value || "");
  if (text.length <= length) return text;
  return `${text.slice(0, length - 1).trimEnd()}…`;
}

export function downloadText(filename, content, type = "text/markdown;charset=utf-8") {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function riskLevelLabel(level, locale = activeLocale) {
  const dict = MESSAGES[normalizeLocale(locale)].format.riskLevels;
  return dict[level] || titleCase(level);
}

export function sourceClassLabel(sourceClass, locale = activeLocale) {
  const dict = MESSAGES[normalizeLocale(locale)].format.sourceClasses;
  const fallback = normalizeLocale(locale) === "en" ? "unknown" : "tidak diketahui";
  return dict[sourceClass] || titleCase(sourceClass || fallback);
}

export function sourceKindLabel(origin, locale = activeLocale) {
  const dict = MESSAGES[normalizeLocale(locale)].format.sourceKinds;
  const fallback = normalizeLocale(locale) === "en" ? "unknown" : "tidak diketahui";
  return dict[origin] || titleCase(origin || fallback);
}
