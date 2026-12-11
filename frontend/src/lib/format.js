export function formatNumber(value, options = {}) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return new Intl.NumberFormat("id-ID", options).format(Number(value));
}

export function formatDate(value, { includeTime = false } = {}) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat("id-ID", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    ...(includeTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  }).format(date);
}

export function relativeTime(value) {
  if (!value) return "belum pernah";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  const diff = Date.now() - date.getTime();
  const future = diff < 0;
  const seconds = Math.abs(diff) / 1000;
  const units = [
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
      const value = Math.max(1, Math.floor(seconds / divisor));
      return future ? `dalam ${value} ${label}` : `${value} ${label} lalu`;
    }
    divisor = limit;
  }
  return formatDate(value, { includeTime: true });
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

export function riskLevelLabel(level) {
  return {
    critical: "Kritis",
    high: "Tinggi",
    medium: "Sedang",
    low: "Rendah",
    informational: "Informasional",
  }[level] || titleCase(level);
}

export function sourceClassLabel(sourceClass) {
  return {
    primary_legislation: "Peraturan primer",
    implementing_regulation: "Peraturan pelaksana",
    court_decision: "Putusan pengadilan",
    secondary_commentary: "Komentar sekunder",
    legal_concept: "Konsep hukum",
    demonstration: "Data demonstrasi",
    unknown: "Sumber tidak diketahui",
  }[sourceClass] || titleCase(sourceClass || "tidak diketahui");
}

export function sourceKindLabel(origin) {
  return {
    verified: "Sumber terverifikasi",
    seed: "Data demonstrasi",
    demonstration: "Data demonstrasi",
    official: "Sumber resmi",
    secondary: "Komentar sekunder",
    precedent: "Yurisprudensi",
  }[origin] || titleCase(origin || "tidak diketahui");
}