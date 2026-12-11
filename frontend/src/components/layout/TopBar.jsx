import Icon from "../ui/Icon";
import { PRIMARY_NAV, SECONDARY_NAV } from "./navigation";

const ALL_NAV = [...PRIMARY_NAV, ...SECONDARY_NAV];

export default function TopBar({
  activePage,
  theme,
  toggleTheme,
  openMobile,
  openVoice,
  health,
}) {
  const current = ALL_NAV.find((item) => item.id === activePage);
  return (
    <header
      className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b px-4 backdrop-blur-lg sm:px-6 no-print"
      style={{
        background: "color-mix(in srgb, var(--bg) 88%, transparent)",
        borderColor: "var(--border)",
      }}
    >
      <button type="button" className="btn btn-ghost btn-xs md:hidden" onClick={openMobile} aria-label="Buka navigasi">
        <Icon name="menu" size={18} />
      </button>

      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.12em]" style={{ color: "var(--muted)" }}>
          <span>PasalVA</span>
          <Icon name="chevronRight" size={10} />
          <span style={{ color: "var(--ink-soft)" }}>{current?.label || "Workspace"}</span>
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
          {health?.status === "ready" ? "Sistem siap" : health?.status === "degraded" ? "Terdegradasi" : "Memeriksa"}
        </span>
      </div>

      <button
        type="button"
        onClick={openVoice}
        className="btn btn-secondary btn-xs"
        title="Mode suara aksesibilitas"
      >
        <Icon name="mic" size={14} />
        <span className="hidden sm:inline">Suara</span>
      </button>

      <button
        type="button"
        onClick={toggleTheme}
        className="btn btn-ghost btn-xs"
        aria-label={theme === "dark" ? "Aktifkan tema terang" : "Aktifkan tema gelap"}
        title={theme === "dark" ? "Tema terang" : "Tema gelap"}
      >
        <Icon name={theme === "dark" ? "sun" : "moon"} size={16} />
      </button>
    </header>
  );
}