import { DEFAULT_LOCALE, normalizeLocale, translate } from "../../lib/i18n.js";

export const PRIMARY_NAV = [
  { id: "overview", label: "Ringkasan", icon: "overview" },
  { id: "research", label: "Riset Hukum", icon: "research" },
  { id: "documents", label: "Penjelajah Dokumen", icon: "documents" },
  { id: "graph", label: "Graf Pengetahuan", icon: "graph" },
  { id: "compliance", label: "Analisis Kepatuhan", icon: "shield" },
  { id: "history", label: "Riwayat Riset", icon: "history" },
  { id: "benchmark", label: "Benchmark & Evaluasi", icon: "benchmark" },
];

export const SECONDARY_NAV = [
  { id: "sources", label: "Sumber Data", icon: "database" },
  { id: "monitoring", label: "Pemantauan Pipeline", icon: "activity" },
  { id: "models", label: "Konfigurasi Model", icon: "cpu" },
  { id: "settings", label: "Pengaturan", icon: "settings" },
  { id: "documentation", label: "Dokumentasi", icon: "book" },
];

// Real URLs for each workspace section. The app is still a single page: nginx
// serves index.html for these paths, the app reads the pathname on load, and
// pushState keeps the address bar shareable without a router dependency.
export const PAGE_PATHS = {
  landing: "/",
  overview: "/overview",
  research: "/research",
  documents: "/documents",
  graph: "/graph",
  compliance: "/compliance",
  // `/history` is reserved by the nginx proxy for the history API.
  history: "/research-history",
  benchmark: "/benchmark",
  sources: "/sources",
  monitoring: "/monitoring",
  models: "/models",
  settings: "/settings",
  documentation: "/documentation",
};

export const PAGE_LABELS = {
  landing: "Beranda",
  ...Object.fromEntries(
    [...PRIMARY_NAV, ...SECONDARY_NAV].map((item) => [item.id, item.label]),
  ),
};

export function getPageLabel(page, locale = DEFAULT_LOCALE) {
  const resolved = normalizeLocale(locale);
  return translate(resolved, `nav.${page}`, PAGE_LABELS[page] || PAGE_LABELS.overview);
}

export function getNavItems(items, locale = DEFAULT_LOCALE) {
  const resolved = normalizeLocale(locale);
  return items.map((item) => ({
    ...item,
    label: translate(resolved, `nav.${item.id}`, item.label),
  }));
}

const PATH_PAGES = Object.fromEntries(
  Object.entries(PAGE_PATHS).map(([page, path]) => [path, page]),
);

/** Normalize a pathname: drop a trailing slash and the empty root. */
export function normalizePath(pathname) {
  const path = (pathname || "/").split("?")[0].split("#")[0];
  const trimmed = path.replace(/\/+$/, "");
  return trimmed || "/";
}

/** Resolve a pathname to a page id, or null when the path is unknown. */
export function pageFromPath(pathname) {
  return PATH_PAGES[normalizePath(pathname)] || null;
}

/** Resolve a page id to its canonical path. */
export function pathForPage(page) {
  return PAGE_PATHS[page] || "/";
}