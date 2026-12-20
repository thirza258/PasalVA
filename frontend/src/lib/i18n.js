export const SUPPORTED_LOCALES = ["id", "en"];
export const DEFAULT_LOCALE = "id";

export function normalizeLocale(value) {
  return value === "en" ? "en" : "id";
}

export function resolveText(locale, idText, enText) {
  return normalizeLocale(locale) === "en" ? enText : idText;
}

export const MESSAGES = {
  id: {
    nav: {
      landing: "Beranda",
      overview: "Ringkasan",
      research: "Riset Hukum",
      documents: "Penjelajah Dokumen",
      graph: "Graf Pengetahuan",
      compliance: "Analisis Kepatuhan",
      history: "Riwayat Riset",
      benchmark: "Benchmark & Evaluasi",
      sources: "Sumber Data",
      monitoring: "Pemantauan Pipeline",
      models: "Konfigurasi Model",
      settings: "Pengaturan",
      documentation: "Dokumentasi",
    },
    navGroups: {
      workspace: "Workspace",
      operations: "Operasional",
    },
    common: {
      loading: "Memuat data",
      cannotLoad: "Tidak dapat memuat data",
      unknownError: "Terjadi kesalahan yang tidak diketahui.",
      retry: "Coba lagi",
      close: "Tutup",
      closeNotification: "Tutup notifikasi",
      noContent: "Tidak ada konten.",
      openSource: "Buka sumber",
      citationTitle: "Buka rujukan ini di Penjelajah Dokumen",
      notProfessionalAdvice: "Bukan pengganti nasihat hukum profesional",
      refresh: "Segarkan",
      save: "Simpan",
      more: "Lainnya",
      collapse: "Ciutkan",
      collapseSidebar: "Ciutkan sidebar",
      expandSidebar: "Perluas sidebar",
      lightTheme: "Tema terang",
      darkTheme: "Tema gelap",
      enableLightTheme: "Aktifkan tema terang",
      enableDarkTheme: "Aktifkan tema gelap",
      switchToEnglish: "Ganti bahasa ke Inggris",
      switchToIndonesian: "Ganti bahasa ke Indonesia",
    },
    status: {
      ready: "Sistem siap",
      degraded: "Terdegradasi",
      checking: "Memeriksa",
      pipelineReady: "Pipeline siap",
      pipelineDegraded: "Pipeline terdegradasi",
      pipelineChecking: "Memeriksa sistem",
    },
    format: {
      never: "belum pernah",
      riskLevels: {
        critical: "Kritis",
        high: "Tinggi",
        medium: "Sedang",
        low: "Rendah",
        informational: "Informasional",
      },
      sourceClasses: {
        primary_legislation: "Peraturan primer",
        implementing_regulation: "Peraturan pelaksana",
        court_decision: "Putusan pengadilan",
        secondary_commentary: "Komentar sekunder",
        legal_concept: "Konsep hukum",
        demonstration: "Data demonstrasi",
        unknown: "Sumber tidak diketahui",
      },
      sourceKinds: {
        verified: "Sumber terverifikasi",
        seed: "Data demonstrasi",
        demonstration: "Data demonstrasi",
        official: "Sumber resmi",
        secondary: "Komentar sekunder",
        precedent: "Yurisprudensi",
      },
    },
  },
  en: {
    nav: {
      landing: "Home",
      overview: "Overview",
      research: "Legal Research",
      documents: "Document Explorer",
      graph: "Knowledge Graph",
      compliance: "Compliance Analysis",
      history: "Research History",
      benchmark: "Benchmark & Evaluation",
      sources: "Data Sources",
      monitoring: "Pipeline Monitoring",
      models: "Model Configuration",
      settings: "Settings",
      documentation: "Documentation",
    },
    navGroups: {
      workspace: "Workspace",
      operations: "Operations",
    },
    common: {
      loading: "Loading data",
      cannotLoad: "Unable to load data",
      unknownError: "An unknown error occurred.",
      retry: "Retry",
      close: "Close",
      closeNotification: "Close notification",
      noContent: "No content.",
      openSource: "Open source",
      citationTitle: "Open this reference in Document Explorer",
      notProfessionalAdvice: "Not a substitute for professional legal advice",
      refresh: "Refresh",
      save: "Save",
      more: "More",
      collapse: "Collapse",
      collapseSidebar: "Collapse sidebar",
      expandSidebar: "Expand sidebar",
      lightTheme: "Light theme",
      darkTheme: "Dark theme",
      enableLightTheme: "Switch to light theme",
      enableDarkTheme: "Switch to dark theme",
      switchToEnglish: "Switch language to English",
      switchToIndonesian: "Switch language to Indonesian",
    },
    status: {
      ready: "System ready",
      degraded: "Degraded",
      checking: "Checking",
      pipelineReady: "Pipeline ready",
      pipelineDegraded: "Pipeline degraded",
      pipelineChecking: "Checking system",
    },
    format: {
      never: "never",
      riskLevels: {
        critical: "Critical",
        high: "High",
        medium: "Medium",
        low: "Low",
        informational: "Informational",
      },
      sourceClasses: {
        primary_legislation: "Primary legislation",
        implementing_regulation: "Implementing regulation",
        court_decision: "Court decision",
        secondary_commentary: "Secondary commentary",
        legal_concept: "Legal concept",
        demonstration: "Demonstration data",
        unknown: "Unknown source",
      },
      sourceKinds: {
        verified: "Verified source",
        seed: "Demonstration data",
        demonstration: "Demonstration data",
        official: "Official source",
        secondary: "Secondary commentary",
        precedent: "Case law",
      },
    },
  },
};

export function translate(locale, key, fallback = "") {
  const dict = MESSAGES[normalizeLocale(locale)] || MESSAGES.id;
  const parts = String(key || "").split(".");
  let current = dict;
  for (const part of parts) {
    if (current && Object.prototype.hasOwnProperty.call(current, part)) {
      current = current[part];
    } else {
      current = undefined;
      break;
    }
  }
  if (current !== undefined) return current;

  if (normalizeLocale(locale) !== DEFAULT_LOCALE) {
    let fallbackCurrent = MESSAGES[DEFAULT_LOCALE];
    for (const part of parts) {
      if (fallbackCurrent && Object.prototype.hasOwnProperty.call(fallbackCurrent, part)) {
        fallbackCurrent = fallbackCurrent[part];
      } else {
        fallbackCurrent = undefined;
        break;
      }
    }
    if (fallbackCurrent !== undefined) return fallbackCurrent;
  }

  return fallback || key;
}
