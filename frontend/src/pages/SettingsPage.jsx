import { useState } from "react";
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

const DOMAIN_OPTIONS = [
  ["employment_law", "Ketenagakerjaan"],
  ["criminal_law", "Pidana"],
  ["cyber_law", "ITE / Siber"],
  ["consumer_protection", "Perlindungan Konsumen"],
  ["administrative_law", "Administrasi"],
  ["business_law", "Bisnis"],
  ["constitutional_law", "Konstitusi"],
];

export default function SettingsPage({ theme, toggleTheme, preferences, setPreferences, collapsed, setCollapsed }) {
  const { success, error: toastError } = useToast();
  const [key, setKey] = useState(getAdminKey());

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
    if (!window.confirm("Hapus preferensi lokal dan kunci admin dari browser ini? Riwayat riset di backend tidak terhapus.")) return;
    try {
      Object.keys(localStorage)
        .filter((keyName) => keyName.startsWith("pasalva."))
        .forEach((keyName) => localStorage.removeItem(keyName));
      sessionStorage.removeItem("pasalva.adminKey");
      setKey("");
      success("Preferensi lokal dibersihkan. Muat ulang halaman untuk memakai default.");
    } catch {
      toastError("Penyimpanan browser tidak dapat dibersihkan.");
    }
  };

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Workspace Preferences"
        title="Pengaturan"
        description="Preferensi disimpan per browser. Tidak ada data riset atau kredensial yang dikirim ke pihak ketiga dari halaman ini."
      />

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <SectionHeading title="Tampilan" icon="panel" />
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-3 rounded-xl border p-3" style={{ borderColor: "var(--border)" }}>
              <div>
                <div className="text-sm font-medium" style={{ color: "var(--ink)" }}>Tema</div>
                <div className="mt-0.5 text-[11px]" style={{ color: "var(--muted)" }}>Terang atau gelap; preferensi disimpan di browser.</div>
              </div>
              <button type="button" className="btn btn-secondary btn-xs" onClick={toggleTheme}>
                <Icon name={theme === "dark" ? "sun" : "moon"} size={13} />
                {theme === "dark" ? "Terang" : "Gelap"}
              </button>
            </div>
            <Toggle
              checked={collapsed}
              onChange={(value) => setCollapsed(value)}
              label="Sidebar diciutkan"
              description="Mode ikon saja untuk layar lebar. Mobile menggunakan drawer."
            />
            <Toggle
              checked={preferences.showEvidencePanel !== false}
              onChange={(value) => update({ showEvidencePanel: value })}
              label="Panel bukti terbuka saat riset"
              description="Menampilkan inspektur bukti di sisi kanan pada layar lebar."
            />
          </div>
        </Card>

        <Card>
          <SectionHeading title="Default riset" description="Nilai awal untuk formulir riset dan kepatuhan." icon="research" />
          <div className="space-y-3">
            <div>
              <label className="label" htmlFor="default-date">Tanggal penelitian default</label>
              <input
                id="default-date"
                type="date"
                className="input"
                value={preferences.defaultDate || ""}
                onChange={(event) => update({ defaultDate: event.target.value })}
              />
              <p className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>Kosongkan untuk memakai tanggal hari ini saat membuka riset.</p>
            </div>
            <div>
              <label className="label" htmlFor="default-depth">Kedalaman default</label>
              <select id="default-depth" className="select" value={preferences.defaultDepth || "standard"} onChange={(event) => update({ defaultDepth: event.target.value })}>
                <option value="quick">Jawaban Cepat</option>
                <option value="standard">Riset Standar</option>
                <option value="comprehensive">Riset Komprehensif</option>
              </select>
            </div>
            <div>
              <div className="label">Domain default</div>
              <div className="flex flex-wrap gap-1.5">
                {DOMAIN_OPTIONS.map(([id, label]) => (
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
          <SectionHeading title="Akses administrator" description="Diperlukan untuk ingesti, pengujian provider, dan operasi administratif." icon="lock" />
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
                success(key.trim() ? "Kunci disimpan di sessionStorage." : "Kunci dihapus dari sesi ini.");
              }}
            >
              <Icon name="save" size={13} /> Simpan
            </button>
          </div>
          <div className="mt-2 rounded-lg border p-2.5 text-[10px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
            Kunci disimpan di sessionStorage dan hilang saat tab ditutup. Jangan gunakan kunci produksi pada perangkat bersama. Backend menolak akses administratif jika ADMIN_API_KEY belum diatur.
          </div>
        </Card>

        <Card>
          <SectionHeading title="Privasi & data lokal" icon="shield" />
          <div className="space-y-2 text-[11px] leading-relaxed" style={{ color: "var(--muted)" }}>
            <p>Preferensi, tema, dan kunci admin sesi disimpan di browser. Riwayat riset disimpan di backend dan dapat dihapus per sesi dari halaman Riwayat.</p>
            <p>Tidak ada prompt lengkap, token, atau API key yang dicatat oleh observability backend.</p>
          </div>
          <button type="button" className="btn btn-danger btn-xs mt-3" onClick={resetLocal}>
            <Icon name="trash" size={12} /> Bersihkan data lokal
          </button>
        </Card>

        <Card>
          <SectionHeading title="Tentang" icon="info" />
          <DataList
            items={[
              ["Aplikasi", "PasalVA Legal Intelligence"],
              ["Versi UI", "2.0.0"],
              ["API", "/api/v1 (alias /legal dipertahankan)"],
              ["Prinsip", "Evidence first, reasoning second, conclusions last"],
              ["Disclaimer", "Alat riset hukum; bukan pengganti nasihat hukum profesional."],
            ]}
          />
          <div className="mt-3 flex flex-wrap gap-1.5">
            <Badge tone="success">retrieval hybrid</Badge>
            <Badge tone="info">hierarchical LawRAG</Badge>
            <Badge tone="warning">temporal audit</Badge>
            <Badge tone="accent">citation validation</Badge>
          </div>
        </Card>
      </div>
    </div>
  );
}