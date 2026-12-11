import { useEffect, useMemo, useRef, useState } from "react";
import Markdown from "../components/ui/Markdown";
import Icon from "../components/ui/Icon";
import {
  Badge,
  Card,
  DataList,
  EmptyState,
  ErrorState,
  LoadingBlock,
  PageHeader,
  SectionHeading,
  Spinner,
  StatusDot,
} from "../components/ui/Primitives";
import { useToast } from "../components/ui/toastContext";
import useSpeechSynthesis from "../hooks/useSpeechSynthesis";
import {
  analyzeLegalQuestion,
  getHistorySession,
  getPipelineStages,
  validateLegalQuery,
} from "../lib/api";
import {
  downloadText,
  duration,
  formatDate,
  formatNumber,
  sourceClassLabel,
  sourceKindLabel,
  titleCase,
  toneForStatus,
} from "../lib/format";

const PRESETS = [
  {
    label: "PHK & mutasi",
    query: "Apakah perusahaan boleh melakukan PHK terhadap karyawan yang menolak mutasi ke luar kota?",
    domains: ["employment_law"],
    depth: "comprehensive",
  },
  {
    label: "KUHP lama vs baru",
    query: "Apakah Pasal 310 KUHP lama tentang pencemaran nama baik masih berlaku pada akhir tahun 2026?",
    domains: ["criminal_law"],
    depth: "standard",
  },
  {
    label: "Klausula baku",
    query: "Apakah klausula baku pada struk pembelian yang menyatakan barang tidak dapat ditukar sah menurut hukum?",
    domains: ["consumer_protection"],
    depth: "standard",
  },
  {
    label: "Pesangon efisiensi",
    query: "Bagaimana hak uang pesangon dan kompensasi bagi pekerja yang mengalami PHK karena efisiensi perusahaan?",
    domains: ["employment_law"],
    depth: "comprehensive",
  },
];

const DOMAINS = [
  { id: "employment_law", label: "Ketenagakerjaan" },
  { id: "criminal_law", label: "Pidana" },
  { id: "cyber_law", label: "ITE / Siber" },
  { id: "consumer_protection", label: "Perlindungan Konsumen" },
  { id: "administrative_law", label: "Administrasi" },
  { id: "business_law", label: "Bisnis" },
  { id: "constitutional_law", label: "Konstitusi" },
];

const DEPTHS = [
  { id: "quick", label: "Jawaban Cepat", hint: "4 bukti · 2 subtugas" },
  { id: "standard", label: "Riset Standar", hint: "8 bukti · 4 subtugas" },
  { id: "comprehensive", label: "Riset Komprehensif", hint: "14 bukti · 6 subtugas" },
];

const SOURCE_FILTERS = [
  { id: "official", label: "Sumber resmi" },
  { id: "verified", label: "Terverifikasi" },
  { id: "primary", label: "Peraturan primer" },
  { id: "implementing", label: "Peraturan pelaksana" },
  { id: "court", label: "Putusan pengadilan" },
  { id: "secondary", label: "Sekunder" },
  { id: "demonstration", label: "Demonstrasi" },
];

const FALLBACK_STAGES = [
  "Pemahaman Pertanyaan",
  "Dekomposisi Isu Hukum",
  "Perencanaan Riset",
  "Retrieval Hibrida",
  "Retrieval Hierarkis",
  "Ekspansi Graf Pengetahuan",
  "Fusion & Reranking Bukti",
  "Verifikasi Keabsahan Hukum",
  "Tinjauan Multi-Agen",
  "Sintesis Jawaban",
];

const SECTION_ICONS = {
  executive_summary: "sparkles",
  legal_issues: "search",
  applicable_regulations: "documents",
  relevant_articles: "fileText",
  legal_interpretation: "scale",
  regulatory_relationships: "graph",
  potential_conflicts: "alert",
  legal_risks: "shield",
  conclusion: "check",
  sources_and_references: "link",
};

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

async function copyToClipboard(text) {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  document.execCommand("copy");
  area.remove();
}

function resultToMarkdown(result) {
  if (!result) return "";
  const lines = [
    `# Opini Hukum PasalVA`,
    "",
    `**Pertanyaan:** ${result.query}`,
    `**Tanggal penelitian:** ${result.research_date}`,
    `**Kedalaman:** ${result.research_depth}`,
    `**Execution ID:** ${result.execution_id}`,
    `**Corpus:** ${result.corpus_version || "—"}`,
    "",
    result.answer || "",
    "",
    "## Bukti Terverifikasi",
  ];
  (result.sources || []).forEach((source) => {
    lines.push(`- ${source.citation} (${source.status || "status tidak diketahui"})`);
  });
  lines.push("", "## Disclaimer", result.disclaimer || "Alat riset hukum; bukan pengganti nasihat hukum profesional.");
  return lines.join("\n");
}

function printResult(result) {
  const markdown = resultToMarkdown(result);
  const safe = markdown
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
  const popup = window.open("", "_blank", "width=900,height=700");
  if (!popup) return false;
  popup.document.write(`<!doctype html><html lang="id"><head><meta charset="utf-8"><title>PasalVA — Opini Hukum</title>
  <style>body{font-family:Georgia,serif;line-height:1.6;color:#172019;max-width:760px;margin:40px auto;padding:0 24px}h1,h2{font-family:system-ui,sans-serif}pre{white-space:pre-wrap;font-family:inherit}footer{margin-top:40px;border-top:1px solid #ccc;padding-top:12px;font-size:12px;color:#666}</style>
  </head><body><pre>${safe}</pre><footer>Dihasilkan oleh PasalVA. Bukan nasihat hukum profesional.</footer></body></html>`);
  popup.document.close();
  popup.focus();
  setTimeout(() => popup.print(), 200);
  return true;
}

function StatusBadge({ status }) {
  return <Badge tone={toneForStatus(status)} dot>{titleCase(status || "unknown")}</Badge>;
}

export default function ResearchPage({ navigate, initialQuery, initialSession, settings }) {
  const { success, error: toastError } = useToast();
  const { isSpeaking, isTTSProcessing, speak, stop, error: ttsError } = useSpeechSynthesis();
  const [query, setQuery] = useState(initialQuery || "");
  const [asOfDate, setAsOfDate] = useState(settings?.defaultDate || todayIso());
  const [jurisdiction, setJurisdiction] = useState("Indonesia");
  const [domains, setDomains] = useState(settings?.defaultDomains || []);
  const [depth, setDepth] = useState(settings?.defaultDepth || "standard");
  const [sourceFilters, setSourceFilters] = useState([]);
  const [validation, setValidation] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [activeStage, setActiveStage] = useState(-1);
  const [stageContracts, setStageContracts] = useState([]);
  const [openSections, setOpenSections] = useState({});
  const [showEvidence, setShowEvidence] = useState(settings?.showEvidencePanel !== false);
  const [selectedEvidence, setSelectedEvidence] = useState(null);
  const abortRef = useRef(null);
  const sessionLoaded = useRef(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  useEffect(() => {
    const controller = new AbortController();
    getPipelineStages({ signal: controller.signal })
      .then((data) => setStageContracts(data.stages || []))
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (initialQuery) setQuery(initialQuery);
  }, [initialQuery]);

  // Reopen a saved session. Overview passes the list summary; fetch the full
  // snapshot so the user sees exactly what was produced at that time.
  useEffect(() => {
    if (!initialSession?.id || sessionLoaded.current === initialSession.id) return;
    sessionLoaded.current = initialSession.id;
    if (initialSession.snapshot) {
      setResult(initialSession.snapshot);
      setQuery(initialSession.query || "");
      setAsOfDate(initialSession.research_date || asOfDate);
      return;
    }
    const controller = new AbortController();
    getHistorySession(initialSession.id, { signal: controller.signal })
      .then((session) => {
        if (session?.snapshot) {
          setResult(session.snapshot);
          setQuery(session.query || "");
          setAsOfDate(session.research_date || asOfDate);
        }
      })
      .catch(() => {});
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialSession]);

  // Debounced pre-flight validation. It never blocks typing and never makes a
  // request for an empty query.
  useEffect(() => {
    if (query.trim().length < 8) {
      setValidation(null);
      return undefined;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      validateLegalQuery(query, { asOfDate, signal: controller.signal })
        .then(setValidation)
        .catch(() => {});
    }, 550);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, asOfDate]);

  useEffect(() => {
    if (!isLoading) return undefined;
    setActiveStage(0);
    const timer = setInterval(() => {
      setActiveStage((current) => (current < 8 ? current + 1 : current));
    }, 850);
    return () => clearInterval(timer);
  }, [isLoading]);

  useEffect(() => {
    if (!result) return;
    const sections = result.sections?.sections || {};
    const initial = {};
    Object.keys(sections).forEach((key) => {
      initial[key] = true;
    });
    setOpenSections(initial);
    setSelectedEvidence(null);
    setShowEvidence(true);
  }, [result]);

  const stages = useMemo(() => {
    if (result?.pipeline?.stages?.length) return result.pipeline.stages;
    if (stageContracts.length) {
      return stageContracts.map((contract) => ({
        ...contract,
        status: "pending",
        summary: "",
        duration_ms: 0,
        evidence_count: 0,
        warnings: [],
      }));
    }
    return FALLBACK_STAGES.map((label, index) => ({
      stage: `stage_${index}`,
      label,
      status: "pending",
      summary: "",
      duration_ms: 0,
      evidence_count: 0,
      warnings: [],
    }));
  }, [result, stageContracts]);

  const evidence = result?.evidence || [];
  const verificationByDoc = useMemo(
    () =>
      Object.fromEntries(
        (result?.verification?.verified_items || []).map((item) => [item.doc_id, item]),
      ),
    [result],
  );
  const sections = result?.sections?.sections || {};
  const sectionLabels = result?.sections?.labels || {};
  const sectionOrder = result?.sections?.order || Object.keys(sections);

  const toggleDomain = (id) =>
    setDomains((current) => (current.includes(id) ? current.filter((d) => d !== id) : [...current, id]));
  const toggleSource = (id) =>
    setSourceFilters((current) => (current.includes(id) ? current.filter((d) => d !== id) : [...current, id]));

  const runResearch = async (event) => {
    event?.preventDefault?.();
    const cleaned = query.trim();
    if (cleaned.length < 4) {
      setError(new Error("Tuliskan pertanyaan hukum yang lebih spesifik."));
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setIsLoading(true);
    setError(null);
    setResult(null);
    try {
      const data = await analyzeLegalQuestion(cleaned, {
        asOfDate,
        domains,
        depth,
        jurisdiction,
        sourceRestrictions: sourceFilters,
        signal: controller.signal,
      });
      setResult(data);
      success("Riset selesai. Jawaban dan bukti dapat diperiksa di panel kanan.");
    } catch (err) {
      if (err.name !== "AbortError") {
        setError(err);
        toastError(err.message || "Riset hukum gagal dijalankan.");
      }
    } finally {
      setIsLoading(false);
      setActiveStage(-1);
    }
  };

  const openCitation = (citation) => {
    setSelectedEvidence(null);
    setShowEvidence(true);
    const match = evidence.find(
      (item) =>
        citation.toLowerCase().includes(String(item.article || "").toLowerCase()) ||
        String(item.citation || "").toLowerCase().includes(citation.toLowerCase()),
    );
    if (match) setSelectedEvidence(match);
    else navigate("documents", { query: typeof citation === "string" ? citation : citation?.citation });
  };

  const openEvidence = (item) => {
    setSelectedEvidence(item);
    setShowEvidence(true);
  };

  const handleCopy = async () => {
    try {
      await copyToClipboard(result.answer || "");
      success("Jawaban disalin ke clipboard.");
    } catch {
      toastError("Clipboard tidak tersedia di browser ini.");
    }
  };

  const handleExport = () => {
    downloadText(`pasalva-opini-${result.execution_id || "riset"}.md`, resultToMarkdown(result));
    success("Ekspor Markdown dimulai.");
  };

  const handlePrint = () => {
    if (!printResult(result)) toastError("Popup diblokir. Izinkan popup untuk ekspor PDF.");
    else success("Dialog cetak dibuka. Pilih “Simpan sebagai PDF”.");
  };

  const handleSpeak = () => {
    if (isSpeaking) stop();
    else speak((result?.answer || "").slice(0, 4500));
  };

  const validationIssues = validation?.issues || [];
  const validationWarnings = validation?.warnings || [];
  const canRun = query.trim().length >= 4 && !isLoading;

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Legal Research Workspace"
        title="Riset Hukum"
        description="Pertanyaan, bukti, verifikasi, dan kesimpulan dipisahkan secara eksplisit. Pipeline tidak menampilkan rantai pemikiran privat."
        actions={
          result ? (
            <button type="button" className="btn btn-secondary btn-xs" onClick={() => setResult(null)}>
              <Icon name="plus" size={14} /> Riset baru
            </button>
          ) : null
        }
      />

      <div className={`research-grid ${showEvidence ? "" : "research-grid-no-aside"}`}>
        <div className="min-w-0 space-y-5">
          <Card>
            <form onSubmit={runResearch}>
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <div className="label">Pertanyaan hukum</div>
                  <textarea
                    rows={4}
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="Contoh: Apakah perusahaan boleh melakukan PHK terhadap karyawan yang menolak mutasi ke luar kota?"
                    className="textarea text-sm leading-relaxed min-h-[110px]"
                    aria-describedby="query-validation"
                  />
                </div>
              </div>

              <div id="query-validation" className="mt-2 space-y-1">
                {validationIssues.map((issue) => (
                  <p key={issue.code} className="flex items-center gap-1.5 text-[11px]" style={{ color: "var(--danger)" }}>
                    <Icon name="alert" size={12} /> {issue.message}
                  </p>
                ))}
                {validationWarnings.map((warning) => (
                  <p key={warning} className="flex items-center gap-1.5 text-[11px]" style={{ color: "var(--warning)" }}>
                    <Icon name="info" size={12} /> {warning}
                  </p>
                ))}
                {validation?.suggested_depth && query.trim().length > 8 && (
                  <p className="text-[10px]" style={{ color: "var(--muted)" }}>
                    Kedalaman disarankan: {titleCase(validation.suggested_depth)}. {query.trim().length} karakter.
                  </p>
                )}
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5">
                <span className="mr-1 self-center text-[10px] font-semibold uppercase tracking-wide" style={{ color: "var(--muted)" }}>Preset</span>
                {PRESETS.map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    className="chip hover:opacity-80"
                    onClick={() => {
                      setQuery(preset.query);
                      setDomains(preset.domains || []);
                      setDepth(preset.depth || "standard");
                    }}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>

              <div className="mt-4 grid gap-3 md:grid-cols-3">
                <div>
                  <label className="label" htmlFor="research-date">Tanggal penelitian</label>
                  <div className="relative">
                    <input
                      id="research-date"
                      type="date"
                      value={asOfDate}
                      onChange={(event) => setAsOfDate(event.target.value)}
                      className="input pr-8"
                    />
                    <Icon name="calendar" size={14} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2" style={{ color: "var(--muted)" }} />
                  </div>
                  <p className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    Keberlakuan dihitung per tanggal ini.
                  </p>
                </div>
                <div>
                  <label className="label" htmlFor="jurisdiction">Yurisdiksi</label>
                  <select id="jurisdiction" className="select" value={jurisdiction} onChange={(event) => setJurisdiction(event.target.value)}>
                    <option value="Indonesia">Indonesia</option>
                  </select>
                  <p className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    Yurisdiksi lain belum didukung.
                  </p>
                </div>
                <div>
                  <label className="label" htmlFor="depth">Kedalaman riset</label>
                  <select id="depth" className="select" value={depth} onChange={(event) => setDepth(event.target.value)}>
                    {DEPTHS.map((option) => (
                      <option key={option.id} value={option.id}>{option.label} — {option.hint}</option>
                    ))}
                  </select>
                  <p className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    Mengontrol batas retrieval, graf, dan subtugas.
                  </p>
                </div>
              </div>

              <div className="mt-4">
                <div className="label">Domain hukum</div>
                <div className="flex flex-wrap gap-1.5">
                  {DOMAINS.map((domain) => (
                    <button
                      key={domain.id}
                      type="button"
                      onClick={() => toggleDomain(domain.id)}
                      className={`chip ${domains.includes(domain.id) ? "chip-accent" : ""}`}
                    >
                      {domains.includes(domain.id) && <Icon name="check" size={11} />}
                      {domain.label}
                    </button>
                  ))}
                </div>
              </div>

              <details className="mt-3">
                <summary className="cursor-pointer text-[11px] font-semibold" style={{ color: "var(--muted)" }}>
                  Batasan sumber dan opsi lanjutan
                </summary>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {SOURCE_FILTERS.map((source) => (
                    <button
                      key={source.id}
                      type="button"
                      onClick={() => toggleSource(source.id)}
                      className={`chip ${sourceFilters.includes(source.id) ? "chip-accent" : ""}`}
                    >
                      {sourceFilters.includes(source.id) && <Icon name="check" size={11} />}
                      {source.label}
                    </button>
                  ))}
                </div>
                <p className="mt-1.5 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
                  Filter tidak pernah membuat daftar bukti kosong secara diam-diam; jika tidak ada yang cocok, pipeline kembali ke seluruh bukti dan mencatatnya.
                </p>
              </details>

              <div className="mt-4 flex flex-col gap-2 border-t pt-3 sm:flex-row sm:items-center sm:justify-between" style={{ borderColor: "var(--border)" }}>
                <div className="flex items-center gap-2 text-[10px]" style={{ color: "var(--muted)" }}>
                  <Icon name="lock" size={12} />
                  Hasil disimpan ke riwayat dengan execution ID.
                </div>
                <button type="submit" className="btn btn-primary text-sm px-5" disabled={!canRun}>
                  {isLoading ? <Spinner size={15} /> : <Icon name="play" size={15} />}
                  {isLoading ? "Menjalankan pipeline..." : "Jalankan riset"}
                </button>
              </div>
            </form>
          </Card>

          {error && <ErrorState error={error} onRetry={runResearch} />}

          {(isLoading || result) && (
            <Card>
              <SectionHeading
                title="Timeline pipeline"
                description="Sepuluh tahap dengan status, durasi, jumlah bukti, peringatan, dan retry. Ringkasan saja, tanpa chain-of-thought privat."
                icon="activity"
                action={
                  result && (
                    <Badge tone={result.guardrails?.abstained ? "warning" : "success"}>
                      {result.guardrails?.abstained ? "Abstain terkendali" : "Selesai"}
                    </Badge>
                  )
                }
              />
              <div className="space-y-0">
                {stages.map((stage, index) => {
                  const status = isLoading
                    ? index < activeStage
                      ? "succeeded"
                      : index === activeStage
                        ? "running"
                        : "pending"
                    : stage.status;
                  const isRunning = status === "running";
                  return (
                    <div key={stage.stage || index} className="timeline-line relative flex gap-3 pb-3">
                      <div
                        className="relative z-10 mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border"
                        style={{
                          background: status === "pending" ? "var(--surface-muted)" : "var(--surface)",
                          borderColor:
                            status === "succeeded"
                              ? "color-mix(in srgb, var(--success) 40%, transparent)"
                              : status === "failed"
                                ? "color-mix(in srgb, var(--danger) 40%, transparent)"
                                : status === "degraded"
                                  ? "color-mix(in srgb, var(--warning) 40%, transparent)"
                                  : "var(--border)",
                          color:
                            status === "succeeded"
                              ? "var(--success)"
                              : status === "failed"
                                ? "var(--danger)"
                                : status === "degraded"
                                  ? "var(--warning)"
                                  : status === "running"
                                    ? "var(--accent)"
                                    : "var(--muted)",
                        }}
                      >
                        {isRunning ? <Spinner size={14} /> : status === "succeeded" ? <Icon name="check" size={14} /> : status === "failed" ? <Icon name="alert" size={14} /> : <span className="text-[10px] font-bold">{index + 1}</span>}
                      </div>
                      <div className="min-w-0 flex-1 pt-0.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-semibold" style={{ color: status === "pending" ? "var(--muted)" : "var(--ink)" }}>
                              {stage.label || FALLBACK_STAGES[index]}
                            </span>
                            {status !== "pending" && <StatusBadge status={status} />}
                          </div>
                          <div className="flex items-center gap-2 text-[10px]" style={{ color: "var(--muted)" }}>
                            {stage.duration_ms > 0 && <span>{duration(stage.duration_ms)}</span>}
                            {stage.evidence_count > 0 && <span>· {stage.evidence_count} bukti</span>}
                            {stage.retry_count > 0 && <span>· retry {stage.retry_count}</span>}
                          </div>
                        </div>
                        {stage.summary && (
                          <p className="mt-0.5 text-[11px] leading-relaxed" style={{ color: "var(--muted)" }}>
                            {stage.summary}
                          </p>
                        )}
                        {stage.warnings?.length > 0 && (
                          <div className="mt-1 space-y-0.5">
                            {stage.warnings.slice(0, 2).map((warning, warningIndex) => (
                              <p key={warningIndex} className="flex items-start gap-1 text-[10px]" style={{ color: "var(--warning)" }}>
                                <Icon name="alert" size={11} className="mt-0.5 shrink-0" /> {warning}
                              </p>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}

          {result && (
            <>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <div className="card p-4">
                  <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>Status bukti</div>
                  <div className="mt-1.5 flex items-center gap-2 text-sm font-bold" style={{ color: "var(--ink)" }}>
                    <StatusDot status={result.assessment?.decision} />
                    {titleCase(result.assessment?.decision || result.verification?.evidence_status)}
                  </div>
                  <div className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    Skor {result.assessment?.overall_score ?? "—"} · cakupan {Math.round((result.verification?.coverage || 0) * 100)}%
                  </div>
                </div>
                <div className="card p-4">
                  <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>Keabsahan temporal</div>
                  <div className="mt-1.5 flex items-center gap-2 text-sm font-bold" style={{ color: "var(--ink)" }}>
                    <StatusDot status={result.temporal_verification?.status} />
                    {titleCase(result.temporal_verification?.status || "unverified")}
                  </div>
                  <div className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    Per {formatDate(result.research_date)} · {result.temporal_verification?.currently_in_force || 0}/{result.temporal_verification?.checked || 0} berlaku
                  </div>
                </div>
                <div className="card p-4">
                  <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>Presisi sitasi</div>
                  <div className="mt-1.5 text-sm font-bold" style={{ color: "var(--ink)" }}>
                    {Math.round((result.citation_validation?.citation_precision || 0) * 100)}%
                  </div>
                  <div className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    {result.citation_validation?.valid ? "Validasi lulus" : "Perlu perhatian"}
                  </div>
                </div>
                <div className="card p-4">
                  <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>Eksekusi</div>
                  <div className="mt-1.5 text-sm font-bold" style={{ color: "var(--ink)" }}>{duration(result.elapsed_ms)}</div>
                  <div className="mt-1 truncate text-[10px] font-mono" style={{ color: "var(--muted)" }} title={result.execution_id}>
                    {result.execution_id}
                  </div>
                </div>
              </div>

              {result.retrieval_diagnostics?.corrective_retrieval?.attempted && (
                <div className="rounded-xl border p-3" style={{ borderColor: "color-mix(in srgb, var(--info) 28%, transparent)", background: "var(--info-soft)" }}>
                  <p className="text-[10px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                    <strong style={{ color: "var(--info)" }}>Corrective retrieval dijalankan.</strong>{" "}
                    {result.retrieval_diagnostics.corrective_retrieval.added || 0} bukti tambahan ditemukan untuk isu yang belum tercakup; auditor menilai ulang bukti sebelum sintesis.
                  </p>
                </div>
              )}

              {result.guardrails?.abstained && (
                <div className="rounded-xl border p-4" style={{ borderColor: "color-mix(in srgb, var(--warning) 32%, transparent)", background: "var(--warning-soft)" }}>
                  <div className="flex items-start gap-2.5">
                    <Icon name="alert" size={18} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" />
                    <div>
                      <div className="text-xs font-bold" style={{ color: "var(--warning)" }}>Sistem memilih abstain</div>
                      <p className="mt-1 text-[11px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                        Bukti tidak cukup, sitasi tidak lolos validasi, atau terdapat konflik yang belum terselesaikan. Jawaban definitif tidak diberikan. Periksa bukti di panel kanan atau ubah tanggal/pertanyaan.
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {result.verification?.source_conflicts?.length > 0 && (
                <div className="rounded-xl border p-4" style={{ borderColor: "color-mix(in srgb, var(--danger) 30%, transparent)", background: "var(--danger-soft)" }}>
                  <div className="flex items-start gap-2.5">
                    <Icon name="alert" size={17} style={{ color: "var(--danger)" }} className="mt-0.5 shrink-0" />
                    <div className="space-y-1">
                      <div className="text-xs font-bold" style={{ color: "var(--danger)" }}>Konflik peraturan terdeteksi</div>
                      {result.verification.source_conflicts.map((conflict, index) => (
                        <p key={index} className="text-[11px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                          <strong>{conflict.type}:</strong> {conflict.description}
                        </p>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              <Card>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3" style={{ borderColor: "var(--border)" }}>
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-sm font-bold" style={{ color: "var(--ink)" }}>Opini hukum terstruktur</h2>
                      <Badge tone={result.research_depth === "comprehensive" ? "accent" : "neutral"}>{result.research_depth}</Badge>
                    </div>
                    <p className="mt-0.5 text-[10px]" style={{ color: "var(--muted)" }}>
                      Teks statutori dan interpretasi AI dibedakan. Sitasi dapat diklik untuk membuka bukti.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 no-print">
                    <button type="button" className="btn btn-ghost btn-xs" onClick={handleCopy} title="Salin jawaban">
                      <Icon name="copy" size={13} /> Salin
                    </button>
                    <button type="button" className="btn btn-ghost btn-xs" onClick={handleExport} title="Ekspor Markdown">
                      <Icon name="download" size={13} /> MD
                    </button>
                    <button type="button" className="btn btn-ghost btn-xs" onClick={handlePrint} title="Ekspor PDF melalui dialog cetak">
                      <Icon name="printer" size={13} /> PDF
                    </button>
                    <button type="button" className="btn btn-ghost btn-xs" onClick={handleSpeak} disabled={isTTSProcessing}>
                      <Icon name={isSpeaking ? "stop" : "volume"} size={13} />
                      {isSpeaking ? "Berhenti" : "Dengarkan"}
                    </button>
                    <button type="button" className="btn btn-secondary btn-xs" onClick={runResearch} disabled={isLoading}>
                      <Icon name="refresh" size={13} /> Ulangi
                    </button>
                  </div>
                </div>

                <div className="mt-4 space-y-2">
                  {sectionOrder.map((key) => {
                    const values = sections[key] || [];
                    const isOpen = openSections[key] !== false;
                    const isInterpretation = key === "legal_interpretation";
                    return (
                      <div key={key} className="rounded-xl border" style={{ borderColor: "var(--border)", background: "var(--surface)" }}>
                        <button
                          type="button"
                          className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left"
                          onClick={() => setOpenSections((current) => ({ ...current, [key]: !isOpen }))}
                          aria-expanded={isOpen}
                        >
                          <span className="flex items-center gap-2.5 text-xs font-bold" style={{ color: "var(--ink)" }}>
                            <span className="flex h-6 w-6 items-center justify-center rounded-md" style={{ background: "var(--surface-muted)", color: "var(--accent)" }}>
                              <Icon name={SECTION_ICONS[key] || "fileText"} size={13} />
                            </span>
                            {sectionLabels[key] || titleCase(key)}
                            {isInterpretation && <Badge tone="info">Interpretasi AI</Badge>}
                          </span>
                          <Icon name={isOpen ? "chevronDown" : "chevronRight"} size={15} style={{ color: "var(--muted)" }} />
                        </button>
                        {isOpen && (
                          <div className="border-t px-4 pb-4 pt-2" style={{ borderColor: "var(--border)" }}>
                            {values.length === 0 ? (
                              <p className="text-xs italic" style={{ color: "var(--muted)" }}>Tidak ada temuan pada bagian ini.</p>
                            ) : (
                              <Markdown content={Array.isArray(values) ? values.join("\n\n") : String(values)} onCitation={openCitation} />
                            )}
                            {isInterpretation && values.length > 0 && (
                              <p className="mt-2 rounded-lg border-l-2 pl-2.5 text-[10px] leading-relaxed" style={{ borderColor: "var(--accent)", color: "var(--muted)" }}>
                                Bagian ini adalah interpretasi yang dihasilkan AI, bukan teks resmi peraturan. Periksa kutipan asli di panel bukti.
                              </p>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                {result.guardrails?.limitations?.length > 0 && (
                  <div className="mt-4 rounded-xl border p-3.5" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
                    <div className="flex items-center gap-2 text-[11px] font-bold" style={{ color: "var(--ink)" }}>
                      <Icon name="info" size={14} style={{ color: "var(--accent)" }} /> Batasan dan peringatan
                    </div>
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
                      {result.guardrails.limitations.map((item, index) => <li key={index}>{item}</li>)}
                    </ul>
                  </div>
                )}

                {ttsError && (
                  <p className="mt-2 text-[10px]" style={{ color: "var(--warning)" }}>
                    Audio tidak tersedia: {ttsError}
                  </p>
                )}
                <div className="mt-4 flex flex-wrap items-center gap-3 border-t pt-3 text-[10px]" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
                  <span>Corpus <span className="font-mono">{result.corpus_version || "—"}</span></span>
                  <span>·</span>
                  <span>{result.configuration?.llm_provider} / {result.configuration?.llm_model}</span>
                  <span>·</span>
                  <span>Fusion {result.configuration?.fusion_mode}</span>
                  <span>·</span>
                  <span>{formatNumber(evidence.length)} bukti</span>
                </div>

                <div className="mt-3 rounded-lg border px-3 py-2 text-[10px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
                  {result.disclaimer || "Alat riset hukum; bukan pengganti nasihat hukum profesional."}
                </div>
              </Card>
            </>
          )}

          {!isLoading && !result && !error && (
            <Card>
              <EmptyState
                icon="research"
                title="Belum ada riset yang dijalankan"
                description="Pipeline akan menampilkan sepuluh tahap, bukti yang dapat diperiksa, status temporal, validasi sitasi, dan batasan jawaban."
              />
            </Card>
          )}
        </div>

        <aside className={showEvidence ? "" : "hidden"}>
          <div className="sticky top-[72px] space-y-3">
            <Card padded={false} className="overflow-hidden">
              <div className="flex items-center justify-between border-b px-4 py-3" style={{ borderColor: "var(--border)" }}>
                <div>
                  <div className="text-xs font-bold" style={{ color: "var(--ink)" }}>Inspektur bukti</div>
                  <div className="text-[10px]" style={{ color: "var(--muted)" }}>
                    {evidence.length} dokumen · klik untuk detail
                  </div>
                </div>
                <button type="button" className="btn btn-ghost btn-xs xl:hidden" onClick={() => setShowEvidence(false)} aria-label="Tutup panel bukti">
                  <Icon name="close" size={14} />
                </button>
              </div>
              <div className="max-h-[calc(100dvh-180px)] overflow-y-auto scroll-thin p-3">
                {!result && (
                  <EmptyState
                    icon="layers"
                    title="Bukti akan tampil di sini"
                    description="Setiap dokumen menampilkan sumber, status, kanal retrieval, skor, dan kutipan asli."
                  />
                )}
                {result && evidence.length === 0 && (
                  <EmptyState icon="alert" title="Tidak ada bukti" description="Pipeline tidak menemukan dokumen yang dapat diverifikasi." />
                )}
                {result && evidence.length > 0 && (
                  <div className="space-y-2">
                    {evidence.map((item, index) => {
                      const verified = verificationByDoc[item.doc_id];
                      const selected = selectedEvidence?.doc_id === item.doc_id;
                      return (
                        <div key={`${item.doc_id}-${index}`}>
                          <button
                            type="button"
                            onClick={() => openEvidence(item)}
                            className="w-full rounded-xl border p-3 text-left transition hover:shadow-sm"
                            style={{
                              borderColor: selected ? "color-mix(in srgb, var(--accent) 45%, transparent)" : "var(--border)",
                              background: selected ? "var(--accent-soft)" : "var(--surface)",
                            }}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0 flex-1">
                                <div className="text-[11px] font-semibold line-clamp-2" style={{ color: "var(--ink)" }}>
                                  {item.title || item.doc_id}
                                </div>
                                <div className="mt-1 text-[10px] font-mono line-clamp-1" style={{ color: "var(--muted)" }}>
                                  {item.citation}
                                </div>
                              </div>
                              <Badge tone={toneForStatus(item.status)}>{item.status || "—"}</Badge>
                            </div>
                            <div className="mt-2 flex flex-wrap gap-1">
                              <span className="chip text-[9px]">{sourceClassLabel(item.source_class)}</span>
                              <span className="chip text-[9px]">{sourceKindLabel(item.data_origin)}</span>
                              <span className="chip text-[9px]">{item.type || "sumber"}</span>
                              {item.retrieval_channel && <span className="chip text-[9px]">{item.retrieval_channel}</span>}
                              {verified?.temporal_valid === false && <span className="chip chip-danger text-[9px]">temporal</span>}
                            </div>
                            <p className="mt-2 line-clamp-2 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
                              {item.text_excerpt}
                            </p>
                          </button>
                          {selected && (
                            <div className="mt-2 rounded-xl border p-3.5 animate-fade-up" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
                              <div className="flex items-center justify-between gap-2">
                                <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>Detail bukti</div>
                                <button type="button" className="btn btn-ghost btn-xs" onClick={() => setSelectedEvidence(null)} aria-label="Tutup detail">
                                  <Icon name="close" size={12} />
                                </button>
                              </div>
                              <DataList
                                columns={1}
                                items={[
                                  ["Regulasi", item.title],
                                  ["Kelas sumber", sourceClassLabel(item.source_class)],
                                  ["Tipe", item.type],
                                  ["Nomor / tahun", [item.number, item.year].filter(Boolean).join(" / ")],
                                  ["Pasal / ayat", [item.article, item.paragraph].filter(Boolean).join(" ")],
                                  ["Status hukum", item.status],
                                  ["Berlaku sejak", item.effective_from],
                                  ["Berakhir", item.effective_until],
                                  ["Kanal retrieval", item.retrieval_channel],
                                  ["Skor retrieval", item.retrieval_score],
                                  ["Skor reranker", item.reranker_score ?? "tidak tersedia"],
                                  ["Otoritas", item.source_authority],
                                  ["Provenans", item.provenance || item.data_origin],
                                  ["Versi dokumen", item.document_version],
                                  ["Verifikasi", verified ? `${verified.temporal_valid ? "temporal valid" : "temporal bermasalah"} · skor ${verified.relevance_score}` : "tidak ada audit item"],
                                  ["Status temporal", item.temporal_valid === false ? `Tidak berlaku — ${item.temporal_reason || "periksa tanggal"}` : item.temporal_valid === true ? "Berlaku pada tanggal penelitian" : "Tidak terverifikasi"],
                                ]}
                              />
                              <div className="mt-3">
                                <div className="label">Kutipan asli</div>
                                <p className="max-h-52 overflow-y-auto rounded-lg border p-2.5 text-[10px] leading-relaxed scroll-thin" style={{ borderColor: "var(--border)", background: "var(--surface)", color: "var(--ink-soft)" }}>
                                  {item.text_excerpt || "Tidak ada teks."}
                                </p>
                              </div>
                              {verified?.warnings?.length > 0 && (
                                <div className="mt-2 space-y-1">
                                  {verified.warnings.map((warning, warningIndex) => (
                                    <p key={warningIndex} className="text-[10px]" style={{ color: "var(--warning)" }}>⚠ {warning}</p>
                                  ))}
                                </div>
                              )}
                              <div className="mt-3 flex flex-wrap gap-1.5">
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-xs"
                                  onClick={() => navigate("documents", { nodeId: item.doc_id, query: item.title })}
                                >
                                  <Icon name="documents" size={12} /> Buka dokumen
                                </button>
                                {item.source_url && (
                                  <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="btn btn-ghost btn-xs">
                                    <Icon name="external" size={12} /> Sumber resmi
                                  </a>
                                )}
                              </div>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </Card>

            {result?.temporal_verification?.warnings?.length > 0 && (
              <Card>
                <SectionHeading title="Peringatan temporal" icon="clock" />
                <ul className="space-y-1.5">
                  {result.temporal_verification.warnings.slice(0, 6).map((warning, index) => (
                    <li key={index} className="flex items-start gap-1.5 text-[10px] leading-relaxed" style={{ color: "var(--warning)" }}>
                      <Icon name="alert" size={11} className="mt-0.5 shrink-0" /> {warning}
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
        </aside>
      </div>

      {result && (
        <button
          type="button"
          className="btn btn-secondary fixed bottom-4 right-4 z-20 no-print"
          onClick={() => setShowEvidence(true)}
        >
          <Icon name="layers" size={15} /> Bukti ({evidence.length})
        </button>
      )}
    </div>
  );
}