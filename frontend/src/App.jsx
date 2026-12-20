import React, { useCallback, useEffect, useMemo, useState } from "react";
import Sidebar from "./components/layout/Sidebar";
import { PRIMARY_NAV, getNavItems, getPageLabel, pageFromPath, pathForPage } from "./components/layout/navigation";
import TopBar from "./components/layout/TopBar";
import VoicePanel from "./components/layout/VoicePanel";
import Icon from "./components/ui/Icon";
import { ToastProvider } from "./components/ui/Toast";
import { useAsyncData } from "./hooks/useAsyncData";
import { useLocalStorageState } from "./hooks/useLocalStorageState";
import { I18nProvider } from "./i18n/I18nProvider";
import { useI18n } from "./i18n/i18nContext";
import { getReadiness } from "./lib/api";
import OverviewPage from "./pages/OverviewPage";
import LandingPage from "./pages/LandingPage";
import ResearchPage from "./pages/ResearchPage";
import DocumentsPage from "./pages/DocumentsPage";
import GraphPage from "./pages/GraphPage";
import CompliancePage from "./pages/CompliancePage";
import HistoryPage from "./pages/HistoryPage";
import BenchmarkPage from "./pages/BenchmarkPage";
import DataSourcesPage from "./pages/DataSourcesPage";
import MonitoringPage from "./pages/MonitoringPage";
import ModelsPage from "./pages/ModelsPage";
import SettingsPage from "./pages/SettingsPage";
import DocumentationPage from "./pages/DocumentationPage";
import "./App.css";

const DEFAULT_PREFERENCES = {
  defaultDate: "",
  defaultDepth: "standard",
  defaultDomains: [],
  showEvidencePanel: true,
};

class AppErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      const tx = this.props.tx || ((idText) => idText);
      return (
        <div className="flex min-h-[60vh] items-center justify-center p-6">
          <div className="card max-w-lg p-6 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl" style={{ background: "var(--danger-soft)", color: "var(--danger)" }}>
              <Icon name="alert" size={22} />
            </div>
            <h1 className="mt-3 text-base font-bold" style={{ color: "var(--ink)" }}>
              {tx("Terjadi kesalahan antarmuka", "Interface error occurred")}
            </h1>
            <p className="mt-1 text-xs leading-relaxed" style={{ color: "var(--muted)" }}>
              {this.state.error?.message || tx("Komponen gagal dirender. Muat ulang halaman untuk mencoba lagi.", "Component failed to render. Reload the page to try again.")}
            </p>
            <button type="button" className="btn btn-primary mt-4" onClick={() => window.location.reload()}>
              <Icon name="refresh" size={14} /> {tx("Muat ulang", "Reload")}
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

function AppContent() {
  const { locale, tx } = useI18n();
  const [activePage, setActivePage] = useState(() => pageFromPath(window.location.pathname) || "landing");
  const [pageParams, setPageParams] = useState({});
  const [theme, setTheme] = useLocalStorageState("pasalva.theme", "dark");
  const [collapsed, setCollapsed] = useLocalStorageState("pasalva.sidebarCollapsed", false);
  const [preferences, setPreferences] = useLocalStorageState("pasalva.preferences", DEFAULT_PREFERENCES);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [voiceOpen, setVoiceOpen] = useState(false);

  const readiness = useAsyncData(() => getReadiness(), []);
  const reloadReadiness = readiness.reload;
  const health = useMemo(() => {
    if (readiness.data) return readiness.data;
    if (readiness.error) return { status: "degraded", components: {} };
    return { status: "checking", components: {} };
  }, [readiness.data, readiness.error]);

  useEffect(() => {
    // Dark graphite is the default; an explicit stored choice always wins.
    const resolved = theme === "light" ? "light" : "dark";
    document.documentElement.classList.toggle("dark", resolved === "dark");
    document.documentElement.dataset.theme = resolved;
    if (theme !== resolved) setTheme(resolved);
  }, [theme, setTheme]);

  useEffect(() => {
    const timer = setInterval(() => reloadReadiness(), 45000);
    return () => clearInterval(timer);
  }, [reloadReadiness]);

  useEffect(() => {
    const handler = (event) => {
      if (event.key === "Escape") {
        setVoiceOpen(false);
        setMobileOpen(false);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  const navigate = useCallback((page, params = {}) => {
    setActivePage(page);
    setPageParams(params);
    setMobileOpen(false);
    window.scrollTo({ top: 0, behavior: "smooth" });

    const path = pathForPage(page);
    if (window.location.pathname !== path) {
      window.history.pushState({ page }, "", path);
    } else {
      window.history.replaceState({ page }, "", path);
    }
  }, []);

  // Keep the workspace in sync with the address bar: browser back/forward and
  // direct visits to a section URL (nginx serves index.html for these paths).
  useEffect(() => {
    const syncFromLocation = () => {
      setActivePage(pageFromPath(window.location.pathname) || "landing");
      setPageParams({});
      setMobileOpen(false);
      window.scrollTo({ top: 0 });
    };
    window.addEventListener("popstate", syncFromLocation);

    // Unknown paths render the landing page; give them a canonical URL instead
    // of leaving a soft-404 path in the address bar.
    if (!pageFromPath(window.location.pathname)) {
      window.history.replaceState({ page: "landing" }, "", "/");
    }
    return () => window.removeEventListener("popstate", syncFromLocation);
  }, []);

  useEffect(() => {
    const label = getPageLabel(activePage, locale);
    const path = pathForPage(activePage);
    document.title = `${label} — PasalVA · Indonesian Legal Intelligence`;
    document.getElementById("canonical-link")?.setAttribute(
      "href",
      `https://law.nevatal.id${path}`,
    );
  }, [activePage, locale]);

  const mobileNavItems = useMemo(() => getNavItems(PRIMARY_NAV.slice(0, 5), locale), [locale]);

  const toggleTheme = useCallback(() => {
    setTheme((current) => (current === "light" ? "dark" : "light"));
  }, [setTheme]);

  const mergedPreferences = useMemo(
    () => ({ ...DEFAULT_PREFERENCES, ...(preferences || {}) }),
    [preferences],
  );

  if (activePage === "landing") {
    return (
      <LandingPage
        navigate={navigate}
        theme={theme === "light" ? "light" : "dark"}
        toggleTheme={toggleTheme}
      />
    );
  }

  const page = (() => {
    switch (activePage) {
      case "research":
        return (
          <ResearchPage
            navigate={navigate}
            initialQuery={pageParams.initialQuery}
            initialSession={pageParams.initialSession}
            settings={mergedPreferences}
          />
        );
      case "documents":
        return <DocumentsPage navigate={navigate} initialParams={pageParams} />;
      case "graph":
        return <GraphPage navigate={navigate} initialParams={pageParams} />;
      case "compliance":
        return <CompliancePage navigate={navigate} settings={mergedPreferences} />;
      case "history":
        return <HistoryPage navigate={navigate} />;
      case "benchmark":
        return <BenchmarkPage />;
      case "sources":
        return <DataSourcesPage />;
      case "monitoring":
        return <MonitoringPage />;
      case "models":
        return <ModelsPage />;
      case "settings":
        return (
          <SettingsPage
            theme={theme || "dark"}
            toggleTheme={toggleTheme}
            preferences={mergedPreferences}
            setPreferences={setPreferences}
            collapsed={collapsed}
            setCollapsed={setCollapsed}
          />
        );
      case "documentation":
        return <DocumentationPage />;
      case "overview":
      default:
        return <OverviewPage navigate={navigate} />;
    }
  })();

  return (
    <div className="app-shell flex">
      <Sidebar
        activePage={activePage}
        navigate={navigate}
        collapsed={collapsed}
        setCollapsed={setCollapsed}
        mobileOpen={mobileOpen}
        closeMobile={() => setMobileOpen(false)}
        health={health}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          activePage={activePage}
          theme={theme || (document.documentElement.classList.contains("dark") ? "dark" : "light")}
          toggleTheme={toggleTheme}
          openMobile={() => {
            setCollapsed(false);
            setMobileOpen(true);
          }}
          openVoice={() => setVoiceOpen(true)}
          health={health}
        />

        <main className="flex-1 px-4 pb-20 pt-5 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-[1500px]">
            <AppErrorBoundary key={activePage} tx={tx}>{page}</AppErrorBoundary>
          </div>
        </main>

        <footer className="border-t px-6 py-4 text-center text-[10px] no-print" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
          <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1">
            <span>PasalVA 2.0 · Indonesian Legal Intelligence</span>
            <span aria-hidden="true">·</span>
            <a href="/privacy.html" className="font-semibold hover:underline" style={{ color: "var(--muted)" }}>
              Privacy Policy
            </a>
            <span aria-hidden="true">·</span>
            <a href="/terms.html" className="font-semibold hover:underline" style={{ color: "var(--muted)" }}>
              Terms of Service
            </a>
          </div>
          <div className="mt-1">
            This project is under{" "}
            <a
              href="https://nevatal.id"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold hover:underline"
              style={{ color: "var(--muted)" }}
            >
              nevatal.id
            </a>{" "}
            for educational purposes.
          </div>
          <div className="mt-1">
            {tx(
              "Evidence first, reasoning second, conclusions last · Bukan pengganti nasihat hukum profesional",
              "Evidence first, reasoning second, conclusions last · Not a substitute for professional legal advice",
            )}
          </div>
        </footer>
      </div>

      <VoicePanel
        open={voiceOpen}
        onClose={() => setVoiceOpen(false)}
        onUseQuery={(query) => navigate("research", { initialQuery: query })}
      />

      {/* Mobile primary navigation. Keeps the workspace usable without
          opening the full drawer for the most common destinations. */}
      <nav
        className="mobile-bottom-nav fixed inset-x-0 bottom-0 z-30 hidden border-t px-1 py-1.5 backdrop-blur-lg md:hidden no-print"
        style={{ background: "color-mix(in srgb, var(--surface) 94%, transparent)", borderColor: "var(--border)" }}
        aria-label={tx("Navigasi bawah", "Bottom navigation")}
      >
        {mobileNavItems.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => navigate(item.id)}
            className="flex flex-1 flex-col items-center gap-1 rounded-lg px-1 py-1.5"
            style={{ color: activePage === item.id ? "var(--accent)" : "var(--muted)" }}
          >
            <Icon name={item.icon} size={17} />
            <span className="text-[8px] font-semibold leading-tight">{item.label.split(" ")[0]}</span>
          </button>
        ))}
        <button
          type="button"
          onClick={() => setMobileOpen(true)}
          className="flex flex-1 flex-col items-center gap-1 rounded-lg px-1 py-1.5"
          style={{ color: "var(--muted)" }}
        >
          <Icon name="menu" size={17} />
          <span className="text-[8px] font-semibold">{tx("Lainnya", "More")}</span>
        </button>
      </nav>
    </div>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <ToastProvider>
        <AppContent />
      </ToastProvider>
    </I18nProvider>
  );
}