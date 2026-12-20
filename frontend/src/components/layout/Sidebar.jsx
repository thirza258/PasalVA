import { useI18n } from "../../i18n/i18nContext";
import Icon from "../ui/Icon";
import { PRIMARY_NAV, SECONDARY_NAV, getNavItems } from "./navigation";

function NavButton({ item, active, collapsed, onClick }) {
  return (
    <button
      type="button"
      onClick={() => onClick(item.id)}
      className={`nav-item ${active ? "nav-item-active" : ""} ${collapsed ? "justify-center px-2" : ""}`}
      title={collapsed ? item.label : undefined}
      aria-current={active ? "page" : undefined}
    >
      <Icon name={item.icon} size={17} className="shrink-0" />
      {!collapsed && <span className="truncate">{item.label}</span>}
      {!collapsed && active && <span className="ml-auto h-1.5 w-1.5 rounded-full" style={{ background: "var(--accent)" }} />}
    </button>
  );
}

export default function Sidebar({
  activePage,
  navigate,
  collapsed,
  setCollapsed,
  mobileOpen,
  closeMobile,
  health,
}) {
  const { locale, t, tx } = useI18n();
  const primaryNav = getNavItems(PRIMARY_NAV, locale);
  const secondaryNav = getNavItems(SECONDARY_NAV, locale);

  const body = (
    <>
      <div className={`flex items-center gap-3 px-3 pb-5 pt-4 ${collapsed ? "justify-center" : ""}`}>
        <a
          href="/"
          onClick={(event) => {
            event.preventDefault();
            navigate("landing");
            closeMobile?.();
          }}
          className={`flex min-w-0 items-center gap-3 ${collapsed ? "justify-center" : ""}`}
          style={{ textDecoration: "none" }}
          aria-label={tx("PasalVA — beranda", "PasalVA — home")}
        >
          <div
            className="h-9 w-9 rounded-xl flex items-center justify-center text-base font-bold shrink-0"
            style={{ background: "color-mix(in srgb, var(--accent) 20%, transparent)", color: "var(--accent)", border: "1px solid color-mix(in srgb, var(--accent) 32%, transparent)" }}
          >
            §
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="text-sm font-bold tracking-wide" style={{ color: "var(--navy-ink)" }}>
                PasalVA
              </div>
              <div className="text-[10px] font-medium tracking-wide" style={{ color: "var(--navy-muted)" }}>
                Legal Intelligence 2.0
              </div>
            </div>
          )}
        </a>
        <button
          type="button"
          onClick={closeMobile}
          className="ml-auto rounded-lg p-1.5 md:hidden"
          style={{ color: "var(--navy-muted)" }}
          aria-label={tx("Tutup navigasi", "Close navigation")}
        >
          <Icon name="close" size={17} />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto sidebar-scroll px-2 pb-4" aria-label={tx("Navigasi utama", "Primary navigation")}>
        {!collapsed && (
          <div className="px-2 pb-1.5 pt-1 text-[9px] font-bold uppercase tracking-[0.18em]" style={{ color: "var(--navy-muted)" }}>
            {t("navGroups.workspace")}
          </div>
        )}
        <div className="space-y-0.5">
          {primaryNav.map((item) => (
            <NavButton
              key={item.id}
              item={item}
              active={activePage === item.id}
              collapsed={collapsed}
              onClick={(id) => {
                navigate(id);
                closeMobile?.();
              }}
            />
          ))}
        </div>

        <div className="my-3 px-2">
          <div className="h-px" style={{ background: "color-mix(in srgb, var(--navy-muted) 20%, transparent)" }} />
        </div>
        {!collapsed && (
          <div className="px-2 pb-1.5 text-[9px] font-bold uppercase tracking-[0.18em]" style={{ color: "var(--navy-muted)" }}>
            {t("navGroups.operations")}
          </div>
        )}
        <div className="space-y-0.5">
          {secondaryNav.map((item) => (
            <NavButton
              key={item.id}
              item={item}
              active={activePage === item.id}
              collapsed={collapsed}
              onClick={(id) => {
                navigate(id);
                closeMobile?.();
              }}
            />
          ))}
        </div>
      </nav>

      <div className="px-2 pb-3">
        {!collapsed ? (
          <div
            className="rounded-xl border p-3"
            style={{
              borderColor: "color-mix(in srgb, var(--navy-muted) 18%, transparent)",
              background: "color-mix(in srgb, var(--navy-raised) 75%, transparent)",
            }}
          >
            <div className="flex items-center gap-2">
              <span
                className="h-2 w-2 rounded-full"
                style={{
                  background:
                    health?.status === "ready"
                      ? "var(--success)"
                      : health?.status === "degraded"
                        ? "var(--warning)"
                        : "var(--navy-muted)",
                }}
              />
              <span className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--navy-ink)" }}>
                {health?.status === "ready" ? t("status.pipelineReady") : health?.status === "degraded" ? t("status.pipelineDegraded") : t("status.pipelineChecking")}
              </span>
            </div>
            <p className="mt-1.5 text-[10px] leading-relaxed" style={{ color: "var(--navy-muted)" }}>
              Evidence first. Reasoning second. Conclusions last.
            </p>
          </div>
        ) : (
          <div className="flex justify-center py-2" title={health?.status || "unknown"}>
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ background: health?.status === "ready" ? "var(--success)" : "var(--warning)" }}
            />
          </div>
        )}
        <button
          type="button"
          onClick={() => setCollapsed((value) => !value)}
          className="mt-2 hidden w-full items-center justify-center gap-2 rounded-lg px-2 py-2 text-[11px] font-medium md:flex"
          style={{ color: "var(--navy-muted)" }}
          title={collapsed ? t("common.expandSidebar") : t("common.collapseSidebar")}
        >
          <Icon name={collapsed ? "chevronRight" : "chevronLeft"} size={14} />
          {!collapsed && <span>{t("common.collapse")}</span>}
        </button>
        {!collapsed && (
          <div className="pt-2 text-center text-[9px]" style={{ color: "var(--navy-muted)" }}>
            {tx("PasalVA v2.0 · Riset, bukan nasihat hukum", "PasalVA v2.0 · Research, not legal advice")}
          </div>
        )}
      </div>
    </>
  );

  return (
    <>
      <aside
        className={`hidden md:flex shrink-0 flex-col border-r transition-[width] duration-200 sticky top-0 h-dvh z-30 ${
          collapsed ? "w-[72px]" : "w-[248px]"
        }`}
        style={{ background: "var(--navy)", borderColor: "color-mix(in srgb, var(--navy-muted) 16%, transparent)" }}
      >
        {body}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <button type="button" aria-label={tx("Tutup navigasi", "Close navigation")} className="absolute inset-0 bg-black/55 backdrop-blur-[2px]" onClick={closeMobile} />
          <aside
            className="relative flex h-full w-[280px] flex-col shadow-2xl animate-fade-up"
            style={{ background: "var(--navy)" }}
          >
            {body}
          </aside>
        </div>
      )}
    </>
  );
}