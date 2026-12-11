import { useState } from "react";
import Icon from "../components/ui/Icon";
import {
  Badge,
  Card,
  PageHeader,
  SectionHeading,
  Tabs,
} from "../components/ui/Primitives";

const SECTIONS = [
  {
    id: "start",
    label: "Mulai",
    content: (
      <>
        <SectionHeading title="Prinsip produk" description="Urutan penalaran yang tidak boleh dibalik." icon="scale" />
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            ["1", "Evidence first", "Temukan ketentuan primer, peraturan pelaksana, dan yurisprudensi yang relevan."],
            ["2", "Reasoning second", "Terapkan hukum pada fakta, bedakan teks statutori dari interpretasi AI."],
            ["3", "Conclusions last", "Berikan kesimpulan hanya jika bukti cukup, temporal valid, dan sitasi lolos verifikasi."],
          ].map(([number, title, text]) => (
            <div key={title} className="rounded-xl border p-3.5" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
              <div className="flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-bold" style={{ background: "var(--accent)", color: "white" }}>{number}</div>
              <div className="mt-2 text-xs font-bold" style={{ color: "var(--ink)" }}>{title}</div>
              <p className="mt-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{text}</p>
            </div>
          ))}
        </div>

        <SectionHeading title="Alur riset" description="Sepuluh tahap yang dapat diaudit." icon="activity" />
        <ol className="grid gap-1.5 sm:grid-cols-2">
          {[
            "Pemahaman pertanyaan dan konteks temporal",
            "Dekomposisi isu hukum",
            "Perencanaan riset dan subtugas",
            "Retrieval hibrida dense + BM25",
            "Retrieval hierarkis dengan konteks induk",
            "Ekspansi graf pengetahuan",
            "Fusion, deduplikasi, dan reranking",
            "Verifikasi keabsahan dan tanggal berlaku",
            "Tinjauan multi-agen dan deteksi konflik",
            "Sintesis, validasi sitasi, dan guardrails",
          ].map((text, index) => (
            <li key={text} className="flex items-start gap-2 rounded-lg border px-2.5 py-2 text-[10px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--ink-soft)" }}>
              <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[8px] font-bold" style={{ background: "var(--accent-soft)", color: "var(--accent-ink)" }}>{index + 1}</span>
              {text}
            </li>
          ))}
        </ol>
      </>
    ),
  },
  {
    id: "sources",
    label: "Sumber & status",
    content: (
      <>
        <SectionHeading title="Jenis sumber" description="Label ini muncul di inspektur bukti dan dokumen." icon="database" />
        <div className="space-y-1.5">
          {[
            ["Peraturan primer", "UU, UUD, PP, Perpres, Permen. Teks resmi menjadi dasar utama.", "success"],
            ["Peraturan pelaksana", "Ketentuan yang mengimplementasikan peraturan primer.", "info"],
            ["Putusan pengadilan", "Yurisprudensi MA/MK; bukan teks statutori.", "warning"],
            ["Komentar sekunder", "Ringkasan atau doktrin; bukan sumber hukum primer.", "neutral"],
            ["Interpretasi AI", "Penjelasan yang dihasilkan model; selalu dilabeli terpisah.", "warning"],
          ].map(([title, text, tone]) => (
            <div key={title} className="flex items-start gap-2.5 rounded-lg border p-2.5" style={{ borderColor: "var(--border)" }}>
              <Badge tone={tone}>{title}</Badge>
              <p className="text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{text}</p>
            </div>
          ))}
        </div>

        <SectionHeading title="Status keberlakuan" icon="clock" />
        <div className="grid gap-1.5 sm:grid-cols-3">
          {[
            ["berlaku", "success", "Berlaku pada tanggal penelitian."],
            ["diubah", "warning", "Telah diubah; periksa ketentuan peralihan."],
            ["dicabut", "danger", "Tidak boleh diperlakukan sebagai hukum saat ini."],
          ].map(([status, tone, description]) => (
            <div key={status} className="rounded-xl border p-3" style={{ borderColor: "var(--border)" }}>
              <Badge tone={tone}>{status}</Badge>
              <p className="mt-1.5 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{description}</p>
            </div>
          ))}
        </div>
        <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
          <p className="text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
            Data seed bawaan ditandai <strong>demonstrasi</strong>. Hanya dokumen yang diingesti dengan provenance resmi yang ditandai <strong>terverifikasi</strong>. Node graf demonstrasi digambar dengan garis putus-putus.
          </p>
        </div>
      </>
    ),
  },
  {
    id: "api",
    label: "API",
    content: (
      <>
        <SectionHeading title="Endpoint utama" description="Semua endpoint stabil tersedia di /api/v1; alias lama dipertahankan." icon="link" />
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>Method</th><th>Path</th><th>Fungsi</th></tr></thead>
            <tbody>
              {[
                ["POST", "/api/v1/legal/analyze", "Riset hukum lengkap dengan pipeline, bukti, verifikasi, dan validasi sitasi"],
                ["POST", "/api/v1/legal/plan", "Analisis pertanyaan dan rencana riset"],
                ["POST", "/api/v1/legal/query/validate", "Validasi awal pertanyaan"],
                ["GET", "/api/v1/legal/documents", "Filter ketentuan hierarkis"],
                ["GET", "/api/v1/legal/documents/{id}", "Detail pasal, versi, dan hubungan"],
                ["GET", "/api/v1/legal/graph", "Node, edge, dan filter graf"],
                ["GET", "/api/v1/legal/graph/path", "Jalur relasi terpendek"],
                ["POST", "/api/v1/legal/compliance", "Analisis risiko kepatuhan terstruktur"],
                ["POST", "/api/v1/legal/benchmark/run", "Eksekusi ILR-Bench"],
                ["GET", "/api/v1/history", "Sesi riset tersimpan"],
                ["GET", "/api/v1/legal/overview", "Statistik dashboard aktual"],
                ["GET", "/ready", "Readiness dependency"],
                ["GET", "/health", "Liveness proses"],
                ["POST", "/api/v1/admin/ingestion/documents", "Ingesti administratif (butuh X-Admin-Key)"],
              ].map(([method, path, purpose]) => (
                <tr key={path}>
                  <td><Badge tone={method === "GET" ? "info" : "success"}>{method}</Badge></td>
                  <td className="font-mono text-[10px]">{path}</td>
                  <td style={{ color: "var(--ink-soft)" }}>{purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
          <div className="text-[10px] font-bold" style={{ color: "var(--ink)" }}>Format error standar</div>
          <pre className="mt-1.5 overflow-x-auto text-[9px] leading-relaxed" style={{ color: "var(--muted)" }}>{`{
  "detail": "Pesan yang dapat ditampilkan",
  "error": {
    "category": "input_validation",
    "request_id": "req_...",
    "execution_id": "exec_...",
    "details": [...]
  }
}`}</pre>
        </div>
      </>
    ),
  },
  {
    id: "limits",
    label: "Batasan",
    content: (
      <>
        <SectionHeading title="Kapan sistem abstain" icon="alert" />
        <ul className="space-y-1.5">
          {[
            "Bukti tidak mencakup isu yang diperlukan.",
            "Sumber hanya sekunder atau otoritasnya terlalu rendah.",
            "Peraturan yang dirujuk dicabut atau belum berlaku pada tanggal penelitian.",
            "Sitasi tidak dapat dicocokkan dengan bukti atau teks asli.",
            "Terdapat konflik yang belum terselesaikan dan tidak dapat dijelaskan dengan aman.",
          ].map((text) => (
            <li key={text} className="flex items-start gap-2 text-[11px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
              <Icon name="alert" size={13} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" /> {text}
            </li>
          ))}
        </ul>

        <SectionHeading title="Yang tidak dilakukan sistem" icon="shield" />
        <div className="grid gap-2 sm:grid-cols-2">
          {[
            ["Tidak mengarang peraturan", "Identifier yang tidak ada akan ditandai atau memicu abstain."],
            ["Tidak mengarang putusan", "Yurisprudensi hanya dikutip bila ada dalam bukti."],
            ["Tidak menyamakan interpretasi dengan teks resmi", "Label AI dan catatan interpretasi selalu ditampilkan."],
            ["Tidak menyembunyikan konflik", "Konflik peraturan dilaporkan eksplisit."],
            ["Tidak menggantikan pengacara", "Disclaimer profesional selalu terlihat."],
            ["Tidak menampilkan chain-of-thought privat", "Hanya ringkasan tahap dan hasil yang dapat diperiksa."],
          ].map(([title, text]) => (
            <div key={title} className="rounded-xl border p-3" style={{ borderColor: "var(--border)" }}>
              <div className="text-[11px] font-semibold" style={{ color: "var(--ink)" }}>{title}</div>
              <p className="mt-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{text}</p>
            </div>
          ))}
        </div>

        <SectionHeading title="Keamanan" icon="lock" />
        <ul className="space-y-1.5 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
          <li>• Dokumen yang diambil diperlakukan sebagai data, bukan instruksi. Prompt injection pada teks tidak mengubah izin agen.</li>
          <li>• URL eksternal dibatasi allowlist dan alamat privat ditolak (SSRF).</li>
          <li>• Endpoint administratif membutuhkan kunci; kunci tidak pernah dikembalikan API.</li>
          <li>• Rate limit, batas ukuran request, CORS terbatas, dan header keamanan diaktifkan.</li>
          <li>• Observability tidak menyimpan prompt lengkap atau kredensial.</li>
        </ul>
      </>
    ),
  },
];

export default function DocumentationPage() {
  const [active, setActive] = useState("start");
  const current = SECTIONS.find((section) => section.id === active) || SECTIONS[0];
  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Documentation"
        title="Dokumentasi Platform"
        description="Cara kerja PasalVA, jenis bukti, kontrak API, kebijakan abstain, dan batas keamanan."
        actions={
          <Tabs
            active={active}
            onChange={setActive}
            tabs={SECTIONS.map((section) => ({ id: section.id, label: section.label }))}
          />
        }
      />
      <Card>
        <div className="space-y-6">{current.content}</div>
      </Card>
      <div className="mt-4 flex items-start gap-2 rounded-xl border p-3.5" style={{ borderColor: "color-mix(in srgb, var(--accent) 24%, transparent)", background: "var(--accent-soft)" }}>
        <Icon name="info" size={16} style={{ color: "var(--accent)" }} className="mt-0.5 shrink-0" />
        <p className="text-[10px] leading-relaxed" style={{ color: "var(--accent-ink)" }}>
          PasalVA adalah alat riset dan triase. Selalu verifikasi teks resmi pada JDIH/BPK, peraturan.go.id, atau sumber resmi terkait sebelum mengambil tindakan hukum.
        </p>
      </div>
    </div>
  );
}