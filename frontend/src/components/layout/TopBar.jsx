import { useI18n } from "../../i18n/i18nContext";
import Icon from "../ui/Icon";
import { getPageLabel } from "./navigation";

export default function TopBar({
  activePage,
  theme,
  toggleTheme,
  openMobile,
  openVoice,
  health,
}) {
  const { locale, toggleLocale, t, tx } = useI18n();
  const currentLabel = getPageLabel(activePage, locale);

  return (
    <header
      className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b px-4 backdrop-blur-lg sm:px-6 no-print"
      style={{
        background: "color-mix(in srgb, var(--bg) 88%, transparent)",
        borderColor: "var(--border)",
      }}
    >
      <button type="button" className="btn btn-ghost btn-xs md:hidden" onClick={openMobile} aria-label={tx("Buka navigasi", "Open navigation")}>
        <Icon name="menu" size={18} />
      </button>

      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.12em]" style={{ color: "var(--muted)" }}>
          <span>PasalVA</span>
          <Icon name="chevronRight" size={10} />
          <span style={{ color: "var(--ink-soft)" }}>{currentLabel || "Workspace"}</span>
        </div>
      </div>

      <div className="hidden sm:flex items-center gap-2 rounded-lg border px-2.5 py-1.5" style={{ borderColor: "var(--border)", background: "var(--surface)" }}>
        <span
          className="h-1.5 w-1.5 rounded-full"
          style={{
            background:
              health?.status === "ready"
                ? "var(--success)"
                : health?.status === "degraded"
                  ? "var(--warning)"
                  : "var(--muted)",
          }}
        />
        <span className="text-[10px] font-semibold" style={{ color: "var(--muted)" }}>
          {health?.status === "ready" ? t("status.ready") : health?.status === "degraded" ? t("status.degraded") : t("status.checking")}
        </span>
      </div>

      <button
        type="button"
        onClick={openVoice}
        className="btn btn-secondary btn-xs"
        title={tx("Mode suara aksesibilitas", "Voice accessibility mode")}
      >
        <Icon name="mic" size={14} />
        <span className="hidden sm:inline">{tx("Suara", "Voice")}</span>
      </button>

      <button
        type="button"
        onClick={toggleLocale}
        className="btn btn-ghost btn-xs font-bold tracking-wider"
        aria-label={locale === "en" ? t("common.switchToIndonesian") : t("common.switchToEnglish")}
        title={locale === "en" ? t("common.switchToIndonesian") : t("common.switchToEnglish")}
      >
        {locale === "en" ? "EN" : "ID"}
      </button>

      <button
        type="button"
        onClick={toggleTheme}
        className="btn btn-ghost btn-xs"
        aria-label={theme === "dark" ? t("common.enableLightTheme") : t("common.enableDarkTheme")}
        title={theme === "dark" ? t("common.lightTheme") : t("common.darkTheme")}
      >
        <Icon name={theme === "dark" ? "sun" : "moon"} size={16} />
      </button>
    </header>
  );
}