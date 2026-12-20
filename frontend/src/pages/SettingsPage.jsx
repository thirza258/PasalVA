import { useState } from "react";
import { useI18n } from "../i18n/i18nContext";
import Icon from "../components/ui/Icon";
import {
  Badge,
  Card,
  DataList,
  PageHeader,
  SectionHeading,
  Toggle,
} from "../components/ui/Primitives";
import { useToast } from "../components/ui/toastContext";
import { getAdminKey, setAdminKey } from "../lib/api";

export default function SettingsPage({ theme, toggleTheme, preferences, setPreferences, collapsed, setCollapsed }) {
  const { locale, setLocale, tx } = useI18n();
  const { success, error: toastError } = useToast();
  const [key, setKey] = useState(getAdminKey());

  const domainOptions = [
    ["employment_law", tx("Ketenagakerjaan", "Employment")],
    ["criminal_law", tx("Pidana", "Criminal")],
    ["cyber_law", tx("ITE / Siber", "Cyber / ITE")],
    ["consumer_protection", tx("Perlindungan Konsumen", "Consumer Protection")],
    ["administrative_law", tx("Administrasi", "Administrative")],
    ["business_law", tx("Bisnis", "Business")],
    ["constitutional_law", tx("Konstitusi", "Constitutional")],
  ];

  const update = (patch) => setPreferences((current) => ({ ...current, ...patch }));

  const toggleDomain = (id) => {
    const current = preferences.defaultDomains || [];
    update({
      defaultDomains: current.includes(id)
        ? current.filter((item) => item !== id)
        : [...current, id],
    });
  };

  const resetLocal = () => {
    if (!window.confirm(tx(
      "Hapus preferensi lokal dan kunci admin dari browser ini? Riwayat riset di backend tidak terhapus.",
      "Clear local preferences and admin key from this browser? Backend research history will not be deleted.",
    ))) return;
    try {
      Object.keys(localStorage)
        .filter((keyName) => keyName.startsWith("pasalva."))
        .forEach((keyName) => localStorage.removeItem(keyName));
      sessionStorage.removeItem("pasalva.adminKey");
      setKey("");
      success(tx(
        "Preferensi lokal dibersihkan. Muat ulang halaman untuk memakai default.",
        "Local preferences cleared. Reload the page to use defaults.",
      ));
    } catch {
      toastError(tx(
        "Penyimpanan browser tidak dapat dibersihkan.",
        "Unable to clear browser storage.",
      ));
    }
  };

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow={tx("Workspace Preferences", "Workspace Preferences")}
        title={tx("Pengaturan", "Settings")}
        description={tx(
          "Preferensi disimpan per browser. Tidak ada data riset atau kredensial yang dikirim ke pihak ketiga dari halaman ini.",
          "Preferences are stored per browser. No research data or credentials are sent to third parties from this page.",
        )}
      />

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <SectionHeading title={tx("Tampilan", "Appearance")} icon="panel" />
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-3 rounded-xl border p-3" style={{ borderColor: "var(--border)" }}>
              <div>
                <div className="text-sm font-medium" style={{ color: "var(--ink)" }}>{tx("Tema", "Theme")}</div>
                <div className="mt-0.5 text-[11px]" style={{ color: "var(--muted)" }}>
                  {tx("Terang atau gelap; preferensi disimpan di browser.", "Light or dark; preference is saved in your browser.")}
                </div>
              </div>
              <button type="button" className="btn btn-secondary btn-xs" onClick={toggleTheme}>
                <Icon name={theme === "dark" ? "sun" : "moon"} size={13} />
                {theme === "dark" ? tx("Terang", "Light") : tx("Gelap", "Dark")}
              </button>
            </div>

            <div className="flex items-center justify-between gap-3 rounded-xl border p-3" style={{ borderColor: "var(--border)" }}>
              <div>
                <div className="text-sm font-medium" style={{ color: "var(--ink)" }}>{tx("Bahasa antarmuka", "Interface language")}</div>
                <div className="mt-0.5 text-[11px]" style={{ color: "var(--muted)" }}>
                  {tx("Pilih Bahasa Indonesia atau English; disimpan di browser.", "Choose Bahasa Indonesia or English; saved in your browser.")}
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  className={`btn btn-xs ${locale === "id" ? "btn-primary" : "btn-secondary"}`}
                  onClick={() => setLocale("id")}
                >
                  ID
                </button>
                <button
                  type="button"
                  className={`btn btn-xs ${locale === "en" ? "btn-primary" : "btn-secondary"}`}
                  onClick={() => setLocale("en")}
                >
                  EN
                </button>
              </div>
            </div>

            <Toggle
              checked={collapsed}
              onChange={(value) => setCollapsed(value)}
              label={tx("Sidebar diciutkan", "Collapsed sidebar")}
              description={tx("Mode ikon saja untuk layar lebar. Mobile menggunakan drawer.", "Icon-only mode for wide screens. Mobile uses a drawer.")}
            />
            <Toggle
              checked={preferences.showEvidencePanel !== false}
              onChange={(value) => update({ showEvidencePanel: value })}
              label={tx("Panel bukti terbuka saat riset", "Keep evidence panel open during research")}
              description={tx("Menampilkan inspektur bukti di sisi kanan pada layar lebar.", "Displays the evidence inspector on the right side on wide screens.")}
            />
          </div>
        </Card>

        <Card>
          <SectionHeading
            title={tx("Default riset", "Research defaults")}
            description={tx("Nilai awal untuk formulir riset dan kepatuhan.", "Initial values for research and compliance forms.")}
            icon="research"
          />
          <div className="space-y-3">
            <div>
              <label className="label" htmlFor="default-date">{tx("Tanggal penelitian default", "Default research date")}</label>
              <input
                id="default-date"
                type="date"
                className="input"
                value={preferences.defaultDate || ""}
                onChange={(event) => update({ defaultDate: event.target.value })}
              />
              <p className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                {tx("Kosongkan untuk memakai tanggal hari ini saat membuka riset.", "Leave blank to use today's date when opening research.")}
              </p>
            </div>
            <div>
              <label className="label" htmlFor="default-depth">{tx("Kedalaman default", "Default depth")}</label>
              <select id="default-depth" className="select" value={preferences.defaultDepth || "standard"} onChange={(event) => update({ defaultDepth: event.target.value })}>
                <option value="quick">{tx("Jawaban Cepat", "Quick Answer")}</option>
                <option value="standard">{tx("Riset Standar", "Standard Research")}</option>
                <option value="comprehensive">{tx("Riset Komprehensif", "Comprehensive Research")}</option>
              </select>
            </div>
            <div>
              <div className="label">{tx("Domain default", "Default domains")}</div>
              <div className="flex flex-wrap gap-1.5">
                {domainOptions.map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    className={`chip ${preferences.defaultDomains?.includes(id) ? "chip-accent" : ""}`}
                    onClick={() => toggleDomain(id)}
                  >
                    {preferences.defaultDomains?.includes(id) && <Icon name="check" size={10} />} {label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </Card>

        <Card>
          <SectionHeading
            title={tx("Akses administrator", "Administrator access")}
            description={tx("Diperlukan untuk ingesti, pengujian provider, dan operasi administratif.", "Required for ingestion, provider connectivity checks, and admin operations.")}
            icon="lock"
          />
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              type="password"
              className="input flex-1"
              placeholder="ADMIN_API_KEY"
              value={key}
              onChange={(event) => setKey(event.target.value)}
              autoComplete="off"
            />
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                setAdminKey(key.trim());
                success(
                  key.trim()
                    ? tx("Kunci disimpan di sessionStorage.", "Key saved in sessionStorage.")
                    : tx("Kunci dihapus dari sesi ini.", "Key removed from this session."),
                );
              }}
            >
              <Icon name="save" size={13} /> {tx("Simpan", "Save")}
            </button>
          </div>
          <div className="mt-2 rounded-lg border p-2.5 text-[10px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
            {tx(
              "Kunci disimpan di sessionStorage dan hilang saat tab ditutup. Jangan gunakan kunci produksi pada perangkat bersama. Backend menolak akses administratif jika ADMIN_API_KEY belum diatur.",
              "The key is stored in sessionStorage and cleared when the tab closes. Do not use a production key on shared devices. The backend rejects admin access when ADMIN_API_KEY is unset.",
            )}
          </div>
        </Card>

        <Card>
          <SectionHeading title={tx("Privasi & data lokal", "Privacy & local data")} icon="shield" />
          <div className="space-y-2 text-[11px] leading-relaxed" style={{ color: "var(--muted)" }}>
            <p>
              {tx(
                "Preferensi, tema, dan kunci admin sesi disimpan di browser. Riwayat riset disimpan di backend dan dapat dihapus per sesi dari halaman Riwayat.",
                "Preferences, theme, and session admin key are stored in the browser. Research history is stored on the backend and can be deleted per session from the History page.",
              )}
            </p>
            <p>
              {tx(
                "Tidak ada prompt lengkap, token, atau API key yang dicatat oleh observability backend.",
                "No full prompts, tokens, or API keys are logged by backend observability.",
              )}
            </p>
          </div>
          <button type="button" className="btn btn-danger btn-xs mt-3" onClick={resetLocal}>
            <Icon name="trash" size={12} /> {tx("Bersihkan data lokal", "Clear local data")}
          </button>
        </Card>

        <Card>
          <SectionHeading title={tx("Tentang", "About")} icon="info" />
          <DataList
            items={[
              [tx("Aplikasi", "Application"), "PasalVA Legal Intelligence"],
              [tx("Versi UI", "UI Version"), "2.0.0"],
              ["API", "/api/v1 (/legal alias preserved)"],
              [tx("Prinsip", "Principle"), "Evidence first, reasoning second, conclusions last"],
              ["Disclaimer", tx("Alat riset hukum; bukan pengganti nasihat hukum profesional.", "Legal research tool; not a substitute for professional legal advice.")],
            ]}
          />
          <div className="mt-3 flex flex-wrap gap-1.5">
            <Badge tone="success">hybrid retrieval</Badge>
            <Badge tone="info">hierarchical LawRAG</Badge>
            <Badge tone="warning">temporal audit</Badge>
            <Badge tone="accent">citation validation</Badge>
          </div>
        </Card>
      </div>
    </div>
  );
}