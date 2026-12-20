import { useState } from "react";
import { useI18n } from "../i18n/i18nContext";
import Icon from "../components/ui/Icon";
import Markdown from "../components/ui/Markdown";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  PageHeader,
  SectionHeading,
  Spinner,
} from "../components/ui/Primitives";
import { useToast } from "../components/ui/toastContext";
import { checkCompliance } from "../lib/api";
import { formatDate, riskLevelLabel, toneForStatus } from "../lib/format";

const SAMPLES = [
  {
    id: "phk",
    labelId: "PHK tanpa SP",
    labelEn: "Dismissal without warning",
    mode: "employment",
    text: "Perusahaan memutus hubungan kerja seorang buruh tanpa surat peringatan dan tanpa membayar pesangon karena pekerja menolak mutasi ke luar kota. Pekerja telah bekerja selama 6 tahun.",
    domains: ["employment_law"],
  },
  {
    id: "struk",
    labelId: "Klausula struk",
    labelEn: "Receipt clause",
    mode: "consumer",
    text: "Toko mencantumkan klausula pada struk: “Barang yang sudah dibeli tidak dapat ditukar atau dikembalikan, dan pelaku usaha tidak bertanggung jawab atas kerusakan barang.”",
    domains: ["consumer_protection"],
  },
  {
    id: "kontrak",
    labelId: "Kontrak kerja",
    labelEn: "Employment contract",
    mode: "contract",
    text: "Perjanjian kerja menetapkan perusahaan berhak memindahkan pekerja ke lokasi mana pun tanpa persetujuan, dan menolak mutasi dianggap pengunduran diri.",
    clauses: ["Perusahaan berhak memindahkan pekerja ke lokasi mana pun tanpa persetujuan.", "Penolakan mutasi dianggap pengunduran diri."],
    domains: ["employment_law"],
  },
];

const RISK_ORDER = ["critical", "high", "medium", "low", "informational"];

export default function CompliancePage({ navigate, settings }) {
  const { tx } = useI18n();
  const { success, error: toastError } = useToast();
  const [mode, setMode] = useState("scenario");
  const [scenario, setScenario] = useState("");
  const [clauses, setClauses] = useState("");
  const [domains, setDomains] = useState([]);
  const [asOfDate, setAsOfDate] = useState(settings?.defaultDate || new Date().toISOString().slice(0, 10));
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [isLoading, setIsLoading] = useState(false);

  const modes = [
    { id: "scenario", label: tx("Skenario umum", "General scenario"), description: tx("Fakta atau situasi hukum", "Legal facts or situation"), icon: "scale" },
    { id: "contract", label: tx("Klausul kontrak", "Contract clauses"), description: tx("Syarat dan ketentuan", "Terms and conditions"), icon: "fileText" },
    { id: "employment", label: tx("Ketenagakerjaan", "Employment"), description: tx("PHK, mutasi, upah", "Dismissal, transfer, wages"), icon: "user" },
    { id: "consumer", label: tx("Perlindungan konsumen", "Consumer protection"), description: tx("Klausula baku, produk", "Standard clauses, products"), icon: "shield" },
    { id: "business", label: tx("Regulasi bisnis", "Business regulation"), description: tx("Perizinan dan operasional", "Licensing and operations"), icon: "globe" },
  ];

  const toggleDomain = (domain) =>
    setDomains((current) => (current.includes(domain) ? current.filter((item) => item !== domain) : [...current, domain]));

  const run = async (event) => {
    event?.preventDefault?.();
    if (scenario.trim().length < 10) {
      setError(new Error(tx("Tuliskan skenario minimal 10 karakter agar dapat dianalisis.", "Write a scenario of at least 10 characters for analysis.")));
      return;
    }
    setIsLoading(true);
    setError(null);
    setResult(null);
    try {
      const data = await checkCompliance(scenario.trim(), {
        contractClauses: clauses.split("\n").map((line) => line.trim()).filter(Boolean),
        targetDomains: domains,
        mode,
        asOfDate,
      });
      setResult(data);
      success(tx("Analisis kepatuhan selesai. Risiko dan bukti dapat diperiksa.", "Compliance analysis finished. Risks and evidence are ready to inspect."));
    } catch (err) {
      setError(err);
      toastError(err.message || tx("Analisis kepatuhan gagal.", "Compliance analysis failed."));
    } finally {
      setIsLoading(false);
    }
  };

  const risks = result?.risks || [];
  const riskSummary = result?.risk_summary || {};

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Compliance Workspace"
        title={tx("Analisis Kepatuhan", "Compliance Analysis")}
        description={tx(
          "Uji skenario atau klausul terhadap peraturan Indonesia. Sistem tidak memberi kesimpulan definitif bila bukti tidak memadai.",
          "Test scenarios or clauses against Indonesian regulations. The system abstains from definitive conclusions when evidence is insufficient.",
        )}
      />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <Card>
          <SectionHeading title={tx("Input analisis", "Analysis input")} description={tx("Pilih konteks, tulis fakta, dan tentukan tanggal keberlakuan.", "Select context, describe facts, and choose the effective date.")} icon="shield" />
          <form onSubmit={run}>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {modes.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setMode(item.id)}
                  className="rounded-xl border p-2.5 text-left transition"
                  style={{
                    borderColor: mode === item.id ? "color-mix(in srgb, var(--accent) 42%, transparent)" : "var(--border)",
                    background: mode === item.id ? "var(--accent-soft)" : "var(--surface)",
                  }}
                >
                  <Icon name={item.icon} size={15} style={{ color: mode === item.id ? "var(--accent)" : "var(--muted)" }} />
                  <div className="mt-1.5 text-[10px] font-semibold leading-tight" style={{ color: "var(--ink)" }}>{item.label}</div>
                  <div className="mt-0.5 text-[9px] leading-tight" style={{ color: "var(--muted)" }}>{item.description}</div>
                </button>
              ))}
            </div>

            <div className="mt-3 flex flex-wrap gap-1.5">
              <span className="mr-1 self-center text-[10px] font-semibold uppercase" style={{ color: "var(--muted)" }}>{tx("Contoh", "Samples")}</span>
              {SAMPLES.map((sample) => (
                <button
                  key={sample.id}
                  type="button"
                  className="chip"
                  onClick={() => {
                    setMode(sample.mode);
                    setScenario(sample.text);
                    setClauses((sample.clauses || []).join("\n"));
                    setDomains(sample.domains || []);
                  }}
                >
                  {tx(sample.labelId, sample.labelEn)}
                </button>
              ))}
            </div>

            <div className="mt-3">
              <label className="label" htmlFor="scenario">{tx("Skenario / fakta", "Scenario / facts")}</label>
              <textarea
                id="scenario"
                rows={7}
                className="textarea leading-relaxed"
                value={scenario}
                onChange={(event) => setScenario(event.target.value)}
                placeholder={tx("Jelaskan fakta, pihak, tindakan, dan konteks perjanjian...", "Describe the facts, parties, actions, and agreement context...")}
              />
              <div className="mt-1 text-right text-[9px]" style={{ color: "var(--muted)" }}>{scenario.length}/10.000</div>
            </div>

            <div className="mt-2">
              <label className="label" htmlFor="clauses">{tx("Klausul kontrak (satu per baris, opsional)", "Contract clauses (one per line, optional)")}</label>
              <textarea
                id="clauses"
                rows={3}
                className="textarea leading-relaxed"
                value={clauses}
                onChange={(event) => setClauses(event.target.value)}
                placeholder={tx("Klausul 1\nKlausul 2", "Clause 1\nClause 2")}
              />
            </div>

            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <div>
                <label className="label" htmlFor="compliance-date">{tx("Tanggal penelitian", "Research date")}</label>
                <input id="compliance-date" type="date" className="input" value={asOfDate} onChange={(event) => setAsOfDate(event.target.value)} />
              </div>
              <div>
                <label className="label">{tx("Domain prioritas", "Priority domains")}</label>
                <div className="flex flex-wrap gap-1">
                  {[
                    ["employment_law", tx("Ketenagakerjaan", "Employment")],
                    ["consumer_protection", tx("Konsumen", "Consumer")],
                    ["business_law", tx("Bisnis", "Business")],
                    ["criminal_law", tx("Pidana", "Criminal")],
                  ].map(([id, label]) => (
                    <button key={id} type="button" className={`chip text-[9px] ${domains.includes(id) ? "chip-accent" : ""}`} onClick={() => toggleDomain(id)}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <button type="submit" className="btn btn-primary mt-4 w-full" disabled={isLoading || scenario.trim().length < 10}>
              {isLoading ? <Spinner size={15} /> : <Icon name="shield" size={15} />}
              {isLoading ? tx("Menganalisis kepatuhan...", "Analyzing compliance...") : tx("Analisis kepatuhan", "Analyze compliance")}
            </button>
          </form>

          <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
            <div className="flex items-start gap-2">
              <Icon name="info" size={14} style={{ color: "var(--accent)" }} className="mt-0.5 shrink-0" />
              <p className="text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
                {tx(
                  "Hasil adalah triase risiko berbasis bukti, bukan opini hukum final. Setiap risiko wajib diverifikasi pada teks resmi dan, bila perlu, konsultan hukum.",
                  "Results are evidence-based risk triage, not a final legal opinion. Every finding should be verified against official text and legal counsel where needed.",
                )}
              </p>
            </div>
          </div>
        </Card>

        <div className="min-w-0 space-y-4">
          {error && <ErrorState error={error} onRetry={run} />}
          {!isLoading && !result && !error && (
            <Card>
              <EmptyState
                icon="shield"
                title={tx("Belum ada analisis kepatuhan", "No compliance analysis yet")}
                description={tx(
                  "Isi skenario di kiri. Hasil akan memuat ringkasan risiko, ketentuan yang berlaku, bukti, penjelasan, status verifikasi, dan langkah berikutnya.",
                  "Fill out the scenario on the left. Results include risk summary, applicable provisions, evidence, explanation, verification status, and next steps.",
                )}
              />
            </Card>
          )}
          {isLoading && (
            <Card>
              <div className="flex items-center gap-3">
                <Spinner size={20} />
                <div>
                  <div className="text-xs font-semibold" style={{ color: "var(--ink)" }}>{tx("Menjalankan riset kepatuhan komprehensif", "Running comprehensive compliance research")}</div>
                  <p className="mt-0.5 text-[10px]" style={{ color: "var(--muted)" }}>
                    {tx("Retrieval, audit temporal, deteksi konflik, dan validasi sitasi sedang berjalan.", "Retrieval, temporal audit, conflict detection, and citation validation in progress.")}
                  </p>
                </div>
              </div>
              <div className="mt-4 skeleton h-3 w-3/4" />
              <div className="mt-2 skeleton h-3 w-1/2" />
            </Card>
          )}

          {result && (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                {RISK_ORDER.map((level) => (
                  <div key={level} className="card p-3.5">
                    <div className="text-[9px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{riskLevelLabel(level)}</div>
                    <div className="metric-value mt-1 text-2xl" style={{ color: `var(--${level === "critical" || level === "high" ? "danger" : level === "medium" ? "warning" : level === "low" ? "info" : "muted"})` }}>
                      {riskSummary[level] || 0}
                    </div>
                  </div>
                ))}
              </div>

              <Card>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b pb-3" style={{ borderColor: "var(--border)" }}>
                  <SectionHeading title={tx("Risiko teridentifikasi", "Identified risks")} description={tx(`${risks.length} temuan, diurutkan dari tingkat tertinggi.`, `${risks.length} findings, sorted from highest severity.`)} icon="alert" />
                  <Badge tone={result.verification?.evidence_status === "sufficient" ? "success" : "warning"}>
                    {tx("Bukti", "Evidence")} {result.verification?.evidence_status || "unknown"}
                  </Badge>
                </div>
                <div className="mt-3 space-y-2.5">
                  {risks
                    .slice()
                    .sort((a, b) => RISK_ORDER.indexOf(a.level) - RISK_ORDER.indexOf(b.level))
                    .map((risk, index) => (
                      <div
                        key={index}
                        className="rounded-xl border p-3.5"
                        style={{
                          borderColor: `color-mix(in srgb, var(--${risk.level === "critical" || risk.level === "high" ? "danger" : risk.level === "medium" ? "warning" : risk.level === "low" ? "info" : "muted"}) 25%, transparent)`,
                          background: "var(--surface)",
                        }}
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge tone={toneForStatus(risk.level)}>{riskLevelLabel(risk.level)}</Badge>
                          <Badge tone="neutral">{risk.verification_status}</Badge>
                          <span className="ml-auto text-[9px]" style={{ color: "var(--muted)" }}>{tx("keyakinan", "confidence")} {risk.confidence}</span>
                        </div>
                        <div className="mt-2 text-xs font-semibold" style={{ color: "var(--ink)" }}>{risk.description}</div>
                        {risk.provision && <div className="mt-1 text-[10px] font-mono" style={{ color: "var(--accent)" }}>{risk.provision}</div>}
                        <p className="mt-1.5 text-[11px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>{risk.explanation}</p>
                        <div className="mt-2 rounded-lg border p-2" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
                          <div className="text-[9px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{tx("Langkah berikutnya", "Next step")}</div>
                          <div className="mt-0.5 text-[10px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>{risk.recommended_next_step}</div>
                        </div>
                        {risk.evidence_ids?.filter(Boolean).length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1">
                            {risk.evidence_ids.filter(Boolean).map((docId) => (
                              <button key={docId} type="button" className="chip text-[9px]" onClick={() => navigate("documents", { nodeId: docId })}>
                                <Icon name="link" size={10} /> {docId}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                </div>
              </Card>

              <Card>
                <SectionHeading
                  title={tx("Opini dan dasar analisis", "Opinion and legal basis")}
                  description={tx("Bagian interpretasi adalah keluaran AI, bukan teks resmi. Sumber asli tersedia di bawah.", "The interpretation section is AI output, not official text. Original sources are listed below.")}
                  icon="scale"
                />
                <Markdown
                  content={result.compliance_opinion || ""}
                  onCitation={(citation) => navigate("documents", { query: citation })}
                />
                {result.disclaimer && (
                  <div className="mt-3 rounded-lg border p-2.5 text-[10px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
                    {result.disclaimer}
                  </div>
                )}
              </Card>

              <Card>
                <SectionHeading title={tx("Sumber dan bukti", "Sources and evidence")} description={tx(`${result.applicable_sources?.length || 0} ketentuan diaudit pada ${formatDate(result.temporal_verification?.as_of_date)}.`, `${result.applicable_sources?.length || 0} provisions audited as of ${formatDate(result.temporal_verification?.as_of_date)}.`)} icon="documents" />
                {result.applicable_sources?.length === 0 ? (
                  <EmptyState icon="alert" title={tx("Tidak ada sumber", "No sources")} description={tx("Jangan mengambil keputusan tanpa bukti hukum yang memadai.", "Do not make decisions without sufficient legal evidence.")} />
                ) : (
                  <div className="space-y-1.5">
                    {result.applicable_sources?.map((source) => (
                      <button
                        key={source.doc_id}
                        type="button"
                        className="flex w-full items-start justify-between gap-3 rounded-lg border p-2.5 text-left transition hover:shadow-sm"
                        style={{ borderColor: "var(--border)" }}
                        onClick={() => navigate("documents", { nodeId: source.doc_id, query: source.title })}
                      >
                        <div className="min-w-0">
                          <div className="text-[11px] font-semibold line-clamp-1" style={{ color: "var(--ink)" }}>{source.title}</div>
                          <div className="mt-0.5 text-[10px] font-mono line-clamp-1" style={{ color: "var(--muted)" }}>{source.citation}</div>
                        </div>
                        <div className="flex shrink-0 gap-1">
                          <Badge tone={toneForStatus(source.status)}>{source.status}</Badge>
                          {source.temporal_valid === false && <Badge tone="danger">temporal</Badge>}
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
