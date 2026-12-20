import { useState } from "react";
import { useI18n } from "../i18n/i18nContext";
import Icon from "../components/ui/Icon";
import {
  Badge,
  Card,
  PageHeader,
  SectionHeading,
  Tabs,
} from "../components/ui/Primitives";

export default function DocumentationPage() {
  const { tx } = useI18n();
  const [active, setActive] = useState("start");

  const sections = [
    {
      id: "start",
      label: tx("Mulai", "Getting started"),
      content: (
        <>
          <SectionHeading title={tx("Prinsip produk", "Product principles")} description={tx("Urutan penalaran yang tidak boleh dibalik.", "Reasoning sequence that must never be inverted.")} icon="scale" />
          <div className="grid gap-3 sm:grid-cols-3">
            {[
              ["1", "Evidence first", tx("Temukan ketentuan primer, peraturan pelaksana, dan yurisprudensi yang relevan.", "Locate primary legislation, implementing regulations, and relevant case law.")],
              ["2", "Reasoning second", tx("Terapkan hukum pada fakta, bedakan teks statutori dari interpretasi AI.", "Apply law to facts and separate statutory text from AI interpretation.")],
              ["3", "Conclusions last", tx("Berikan kesimpulan hanya jika bukti cukup, temporal valid, dan sitasi lolos verifikasi.", "Conclude only when evidence is sufficient, temporally valid, and citations pass validation.")],
            ].map(([number, title, text]) => (
              <div key={title} className="rounded-xl border p-3.5" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
                <div className="flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-bold" style={{ background: "var(--accent)", color: "white" }}>{number}</div>
                <div className="mt-2 text-xs font-bold" style={{ color: "var(--ink)" }}>{title}</div>
                <p className="mt-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{text}</p>
              </div>
            ))}
          </div>

          <SectionHeading title={tx("Alur riset", "Research flow")} description={tx("Sepuluh tahap yang dapat diaudit.", "Ten auditable stages.")} icon="activity" />
          <ol className="grid gap-1.5 sm:grid-cols-2">
            {[
              tx("Pemahaman pertanyaan dan konteks temporal", "Query understanding and temporal context"),
              tx("Dekomposisi isu hukum", "Legal issue decomposition"),
              tx("Perencanaan riset dan subtugas", "Research planning and subtasks"),
              tx("Retrieval hibrida dense + BM25", "Hybrid dense + BM25 retrieval"),
              tx("Retrieval hierarkis dengan konteks induk", "Hierarchical retrieval with parent context"),
              tx("Ekspansi graf pengetahuan", "Knowledge graph expansion"),
              tx("Fusion, deduplikasi, dan reranking", "Fusion, deduplication, and reranking"),
              tx("Verifikasi keabsahan dan tanggal berlaku", "Validity and effective-date verification"),
              tx("Tinjauan multi-agen dan deteksi konflik", "Multi-agent review and conflict detection"),
              tx("Sintesis, validasi sitasi, dan guardrails", "Synthesis, citation validation, and guardrails"),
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
      label: tx("Sumber & status", "Sources & status"),
      content: (
        <>
          <SectionHeading title={tx("Jenis sumber", "Source classes")} description={tx("Label ini muncul di inspektur bukti dan dokumen.", "These badges appear in the evidence inspector and documents view.")} icon="database" />
          <div className="space-y-1.5">
            {[
              [tx("Peraturan primer", "Primary legislation"), tx("UU, UUD, PP, Perpres, Permen. Teks resmi menjadi dasar utama.", "Laws, Constitution, PP, Perpres, Permen. Official text is the primary basis."), "success"],
              [tx("Peraturan pelaksana", "Implementing regulation"), tx("Ketentuan yang mengimplementasikan peraturan primer.", "Provisions implementing primary legislation."), "info"],
              [tx("Putusan pengadilan", "Court decision"), tx("Yurisprudensi MA/MK; bukan teks statutori.", "Supreme/Constitutional Court jurisprudence; not statutory text."), "warning"],
              [tx("Komentar sekunder", "Secondary commentary"), tx("Ringkasan atau doktrin; bukan sumber hukum primer.", "Summaries or doctrine; not a primary legal source."), "neutral"],
              [tx("Interpretasi AI", "AI interpretation"), tx("Penjelasan yang dihasilkan model; selalu dilabeli terpisah.", "Model-generated explanation; always labeled separately."), "warning"],
            ].map(([title, text, tone]) => (
              <div key={title} className="flex items-start gap-2.5 rounded-lg border p-2.5" style={{ borderColor: "var(--border)" }}>
                <Badge tone={tone}>{title}</Badge>
                <p className="text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{text}</p>
              </div>
            ))}
          </div>

          <SectionHeading title={tx("Status keberlakuan", "Effective status")} icon="clock" />
          <div className="grid gap-1.5 sm:grid-cols-3">
            {[
              ["berlaku", "success", tx("Berlaku pada tanggal penelitian.", "In force on the research date.")],
              ["diubah", "warning", tx("Telah diubah; periksa ketentuan peralihan.", "Amended; check transitional provisions.")],
              ["dicabut", "danger", tx("Tidak boleh diperlakukan sebagai hukum saat ini.", "Must not be treated as current law.")],
            ].map(([status, tone, description]) => (
              <div key={status} className="rounded-xl border p-3" style={{ borderColor: "var(--border)" }}>
                <Badge tone={tone}>{status}</Badge>
                <p className="mt-1.5 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{description}</p>
              </div>
            ))}
          </div>
          <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
            <p className="text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
              {tx(
                "Data seed bawaan ditandai demonstrasi. Hanya dokumen yang diingesti dengan provenance resmi yang ditandai terverifikasi. Node graf demonstrasi digambar dengan garis putus-putus.",
                "Built-in seed data is labeled demonstration. Only documents ingested with official provenance are marked verified. Demonstration graph nodes use dashed strokes.",
              )}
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
          <SectionHeading title={tx("Endpoint utama", "Core endpoints")} description={tx("Semua endpoint stabil tersedia di /api/v1; alias lama dipertahankan.", "All stable endpoints are served under /api/v1; legacy aliases remain.")} icon="link" />
          <div className="overflow-x-auto">
            <table className="table">
              <thead><tr><th>Method</th><th>Path</th><th>{tx("Fungsi", "Purpose")}</th></tr></thead>
              <tbody>
                {[
                  ["POST", "/api/v1/legal/analyze", tx("Riset hukum lengkap dengan pipeline, bukti, verifikasi, dan validasi sitasi", "Full legal research with pipeline, evidence, verification, and citation validation")],
                  ["POST", "/api/v1/legal/plan", tx("Analisis pertanyaan dan rencana riset", "Query analysis and research plan")],
                  ["POST", "/api/v1/legal/query/validate", tx("Validasi awal pertanyaan", "Pre-flight query validation")],
                  ["GET", "/api/v1/legal/documents", tx("Filter ketentuan hierarkis", "Filter hierarchical provisions")],
                  ["GET", "/api/v1/legal/documents/{id}", tx("Detail pasal, versi, dan hubungan", "Article detail, versions, and relations")],
                  ["GET", "/api/v1/legal/graph", tx("Node, edge, dan filter graf", "Graph nodes, edges, and filters")],
                  ["GET", "/api/v1/legal/graph/path", tx("Jalur relasi terpendek", "Shortest relationship path")],
                  ["POST", "/api/v1/legal/compliance", tx("Analisis risiko kepatuhan terstruktur", "Structured compliance risk analysis")],
                  ["POST", "/api/v1/legal/benchmark/run", tx("Eksekusi ILR-Bench", "Run ILR-Bench evaluation")],
                  ["GET", "/api/v1/history", tx("Sesi riset tersimpan", "Saved research sessions")],
                  ["GET", "/api/v1/legal/overview", tx("Statistik dashboard aktual", "Live dashboard statistics")],
                  ["GET", "/ready", tx("Readiness dependency", "Dependency readiness")],
                  ["GET", "/health", tx("Liveness proses", "Process liveness")],
                  ["POST", "/api/v1/admin/ingestion/documents", tx("Ingesti administratif (butuh X-Admin-Key)", "Administrative ingestion (requires X-Admin-Key)")],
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
            <div className="text-[10px] font-bold" style={{ color: "var(--ink)" }}>{tx("Format error standar", "Standard error format")}</div>
            <pre className="mt-1.5 overflow-x-auto text-[9px] leading-relaxed" style={{ color: "var(--muted)" }}>{`{
  "detail": "${tx("Pesan yang dapat ditampilkan", "Displayable message")}",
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
      label: tx("Batasan", "Limitations"),
      content: (
        <>
          <SectionHeading title={tx("Kapan sistem abstain", "When the system abstains")} icon="alert" />
          <ul className="space-y-1.5">
            {[
              tx("Bukti tidak mencakup isu yang diperlukan.", "Evidence does not cover the required issues."),
              tx("Sumber hanya sekunder atau otoritasnya terlalu rendah.", "Sources are only secondary or have insufficient authority."),
              tx("Peraturan yang dirujuk dicabut atau belum berlaku pada tanggal penelitian.", "Referenced regulations were repealed or not yet in force on the research date."),
              tx("Sitasi tidak dapat dicocokkan dengan bukti atau teks asli.", "Citations cannot be matched to evidence or official text."),
              tx("Terdapat konflik yang belum terselesaikan dan tidak dapat dijelaskan dengan aman.", "There are unresolved conflicts that cannot be explained safely."),
            ].map((text) => (
              <li key={text} className="flex items-start gap-2 text-[11px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                <Icon name="alert" size={13} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" /> {text}
              </li>
            ))}
          </ul>

          <SectionHeading title={tx("Yang tidak dilakukan sistem", "What the system will not do")} icon="shield" />
          <div className="grid gap-2 sm:grid-cols-2">
            {[
              [tx("Tidak mengarang peraturan", "No fabricated regulations"), tx("Identifier yang tidak ada akan ditandai atau memicu abstain.", "Missing identifiers are flagged or trigger abstention.")],
              [tx("Tidak mengarang putusan", "No fabricated rulings"), tx("Yurisprudensi hanya dikutip bila ada dalam bukti.", "Case law is cited only when present in evidence.")],
              [tx("Tidak menyamakan interpretasi dengan teks resmi", "Separates interpretation from official text"), tx("Label AI dan catatan interpretasi selalu ditampilkan.", "AI badges and interpretation notes are always shown.")],
              [tx("Tidak menyembunyikan konflik", "Never hides conflicts"), tx("Konflik peraturan dilaporkan eksplisit.", "Regulatory conflicts are reported explicitly.")],
              [tx("Tidak menggantikan pengacara", "Not a lawyer replacement"), tx("Disclaimer profesional selalu terlihat.", "Professional disclaimers remain visible.")],
              [tx("Tidak menampilkan chain-of-thought privat", "No private chain-of-thought"), tx("Hanya ringkasan tahap dan hasil yang dapat diperiksa.", "Only inspectable stage summaries and outputs are shown.")],
            ].map(([title, text]) => (
              <div key={title} className="rounded-xl border p-3" style={{ borderColor: "var(--border)" }}>
                <div className="text-[11px] font-semibold" style={{ color: "var(--ink)" }}>{title}</div>
                <p className="mt-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{text}</p>
              </div>
            ))}
          </div>

          <SectionHeading title={tx("Keamanan", "Security")} icon="lock" />
          <ul className="space-y-1.5 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
            <li>• {tx("Dokumen yang diambil diperlakukan sebagai data, bukan instruksi. Prompt injection pada teks tidak mengubah izin agen.", "Retrieved documents are treated as data, not instructions. Prompt injection in text cannot elevate agent permissions.")}</li>
            <li>• {tx("URL eksternal dibatasi allowlist dan alamat privat ditolak (SSRF).", "External URLs are allowlisted and private addresses are blocked (SSRF).")}</li>
            <li>• {tx("Endpoint administratif membutuhkan kunci; kunci tidak pernah dikembalikan API.", "Admin endpoints require a key; keys are never returned by the API.")}</li>
            <li>• {tx("Rate limit, batas ukuran request, CORS terbatas, dan header keamanan diaktifkan.", "Rate limits, request size caps, restricted CORS, and security headers are enforced.")}</li>
            <li>• {tx("Observability tidak menyimpan prompt lengkap atau kredensial.", "Observability never stores full prompts or credentials.")}</li>
          </ul>
        </>
      ),
    },
  ];

  const current = sections.find((section) => section.id === active) || sections[0];
  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Documentation"
        title={tx("Dokumentasi Platform", "Platform Documentation")}
        description={tx(
          "Cara kerja PasalVA, jenis bukti, kontrak API, kebijakan abstain, dan batas keamanan.",
          "How PasalVA works, evidence types, API contracts, abstention policy, and security boundaries.",
        )}
        actions={
          <Tabs
            active={active}
            onChange={setActive}
            tabs={sections.map((section) => ({ id: section.id, label: section.label }))}
          />
        }
      />
      <Card>
        <div className="space-y-6">{current.content}</div>
      </Card>
      <div className="mt-4 flex items-start gap-2 rounded-xl border p-3.5" style={{ borderColor: "color-mix(in srgb, var(--accent) 24%, transparent)", background: "var(--accent-soft)" }}>
        <Icon name="info" size={16} style={{ color: "var(--accent)" }} className="mt-0.5 shrink-0" />
        <p className="text-[10px] leading-relaxed" style={{ color: "var(--accent-ink)" }}>
          {tx(
            "PasalVA adalah alat riset dan triase. Selalu verifikasi teks resmi pada JDIH/BPK, peraturan.go.id, atau sumber resmi terkait sebelum mengambil tindakan hukum.",
            "PasalVA is a research and triage tool. Always verify official text at JDIH/BPK, peraturan.go.id, or relevant official sources before taking legal action.",
          )}
        </p>
      </div>
    </div>
  );
}
