import { useEffect, useMemo, useRef, useState } from "react";
import { useI18n } from "../i18n/i18nContext";
import Markdown from "../components/ui/Markdown";
import Icon from "../components/ui/Icon";
import {
  Badge,
  Card,
  DataList,
  EmptyState,
  ErrorState,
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
    id: "phk",
    labelId: "PHK & mutasi",
    labelEn: "Dismissal & transfer",
    query: "Apakah perusahaan boleh melakukan PHK terhadap karyawan yang menolak mutasi ke luar kota?",
    domains: ["employment_law"],
    depth: "comprehensive",
  },
  {
    id: "kuhp",
    labelId: "KUHP lama vs baru",
    labelEn: "Old vs new Criminal Code",
    query: "Apakah Pasal 310 KUHP lama tentang pencemaran nama baik masih berlaku pada akhir tahun 2026?",
    domains: ["criminal_law"],
    depth: "standard",
  },
  {
    id: "klausula",
    labelId: "Klausula baku",
    labelEn: "Standard clauses",
    query: "Apakah klausula baku pada struk pembelian yang menyatakan barang tidak dapat ditukar sah menurut hukum?",
    domains: ["consumer_protection"],
    depth: "standard",
  },
  {
    id: "pesangon",
    labelId: "Pesangon efisiensi",
    labelEn: "Efficiency severance",
    query: "Bagaimana hak uang pesangon dan kompensasi bagi pekerja yang mengalami PHK karena efisiensi perusahaan?",
    domains: ["employment_law"],
    depth: "comprehensive",
  },
];

const FALLBACK_STAGES_ID = [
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

const FALLBACK_STAGES_EN = [
  "Query Understanding",
  "Legal Issue Decomposition",
  "Research Planning",
  "Hybrid Retrieval",
  "Hierarchical Retrieval",
  "Knowledge Graph Expansion",
  "Evidence Fusion & Reranking",
  "Legal Validity Verification",
  "Multi-Agent Review",
  "Answer Synthesis",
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

const SECTION_LABELS_EN = {
  executive_summary: "Executive Summary",
  legal_issues: "Legal Issues",
  applicable_regulations: "Applicable Regulations",
  relevant_articles: "Relevant Articles",
  legal_interpretation: "Legal Interpretation",
  regulatory_relationships: "Regulatory Relationships",
  potential_conflicts: "Potential Conflicts",
  legal_risks: "Legal Risks",
  conclusion: "Conclusion",
  sources_and_references: "Sources & References",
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

function resultToMarkdown(result, tx) {
  if (!result) return "";
  const lines = [
    `# ${tx("Opini Hukum PasalVA", "PasalVA Legal Opinion")}`,
    "",
    `**${tx("Pertanyaan", "Question")}:** ${result.query}`,
    `**${tx("Tanggal penelitian", "Research date")}:** ${result.research_date}`,
    `**${tx("Kedalaman", "Depth")}:** ${result.research_depth}`,
    `**Execution ID:** ${result.execution_id}`,
    `**Corpus:** ${result.corpus_version || "—"}`,
    "",
    result.answer || "",
    "",
    `## ${tx("Bukti Terverifikasi", "Verified Evidence")}`,
  ];
  (result.sources || []).forEach((source) => {
    lines.push(`- ${source.citation} (${source.status || tx("status tidak diketahui", "unknown status")})`);
  });
  lines.push("", "## Disclaimer", result.disclaimer || tx("Alat riset hukum; bukan pengganti nasihat hukum profesional.", "Legal research tool; not a substitute for professional legal advice."));
  return lines.join("\n");
}

function printResult(result, locale, tx) {
  const markdown = resultToMarkdown(result, tx);
  const safe = markdown
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
  const popup = window.open("", "_blank", "width=900,height=700");
  if (!popup) return false;
  popup.document.write(`<!doctype html><html lang="${locale}"><head><meta charset="utf-8"><title>${tx("PasalVA — Opini Hukum", "PasalVA — Legal Opinion")}</title>
  <style>body{font-family:Georgia,serif;line-height:1.6;color:#172019;max-width:760px;margin:40px auto;padding:0 24px}h1,h2{font-family:system-ui,sans-serif}pre{white-space:pre-wrap;font-family:inherit}footer{margin-top:40px;border-top:1px solid #ccc;padding-top:12px;font-size:12px;color:#666}</style>
  </head><body><pre>${safe}</pre><footer>${tx("Dihasilkan oleh PasalVA. Bukan nasihat hukum profesional.", "Generated by PasalVA. Not professional legal advice.")}</footer></body></html>`);
  popup.document.close();
  popup.focus();
  setTimeout(() => popup.print(), 200);
  return true;
}

function StatusBadge({ status }) {
  return <Badge tone={toneForStatus(status)} dot>{titleCase(status || "unknown")}</Badge>;
}

export default function ResearchPage({ navigate, initialQuery, initialSession, settings }) {
  const { locale, isEnglish, tx } = useI18n();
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

  const domainOptions = [
    { id: "employment_law", label: tx("Ketenagakerjaan", "Employment") },
    { id: "criminal_law", label: tx("Pidana", "Criminal") },
    { id: "cyber_law", label: tx("ITE / Siber", "Cyber / ITE") },
    { id: "consumer_protection", label: tx("Perlindungan Konsumen", "Consumer Protection") },
    { id: "administrative_law", label: tx("Administrasi", "Administrative") },
    { id: "business_law", label: tx("Bisnis", "Business") },
    { id: "constitutional_law", label: tx("Konstitusi", "Constitutional") },
  ];

  const depthOptions = [
    { id: "quick", label: tx("Jawaban Cepat", "Quick Answer"), hint: tx("4 bukti · 2 subtugas", "4 evidence · 2 subtasks") },
    { id: "standard", label: tx("Riset Standar", "Standard Research"), hint: tx("8 bukti · 4 subtugas", "8 evidence · 4 subtasks") },
    { id: "comprehensive", label: tx("Riset Komprehensif", "Comprehensive Research"), hint: tx("14 bukti · 6 subtugas", "14 evidence · 6 subtasks") },
  ];

  const sourceFilterOptions = [
    { id: "official", label: tx("Sumber resmi", "Official sources") },
    { id: "verified", label: tx("Terverifikasi", "Verified") },
    { id: "primary", label: tx("Peraturan primer", "Primary legislation") },
    { id: "implementing", label: tx("Peraturan pelaksana", "Implementing regulations") },
    { id: "court", label: tx("Putusan pengadilan", "Court decisions") },
    { id: "secondary", label: tx("Sekunder", "Secondary") },
    { id: "demonstration", label: tx("Demonstrasi", "Demonstration") },
  ];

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

  const fallbackStages = isEnglish ? FALLBACK_STAGES_EN : FALLBACK_STAGES_ID;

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
    return fallbackStages.map((label, index) => ({
      stage: `stage_${index}`,
      label,
      status: "pending",
      summary: "",
      duration_ms: 0,
      evidence_count: 0,
      warnings: [],
    }));
  }, [result, stageContracts, fallbackStages]);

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
      setError(new Error(tx("Tuliskan pertanyaan hukum yang lebih spesifik.", "Enter a more specific legal question.")));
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
      success(tx("Riset selesai. Jawaban dan bukti dapat diperiksa di panel kanan.", "Research complete. Answer and evidence can be inspected in the right panel."));
    } catch (err) {
      if (err.name !== "AbortError") {
        setError(err);
        toastError(err.message || tx("Riset hukum gagal dijalankan.", "Legal research failed to run."));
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
      success(tx("Jawaban disalin ke clipboard.", "Answer copied to clipboard."));
    } catch {
      toastError(tx("Clipboard tidak tersedia di browser ini.", "Clipboard is unavailable in this browser."));
    }
  };

  const handleExport = () => {
    downloadText(`pasalva-opini-${result.execution_id || "riset"}.md`, resultToMarkdown(result, tx));
    success(tx("Ekspor Markdown dimulai.", "Markdown export started."));
  };

  const handlePrint = () => {
    if (!printResult(result, locale, tx)) toastError(tx("Popup diblokir. Izinkan popup untuk ekspor PDF.", "Popup blocked. Allow popups to export PDF."));
    else success(tx("Dialog cetak dibuka. Pilih “Simpan sebagai PDF”.", "Print dialog opened. Choose “Save as PDF”."));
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
        title={tx("Riset Hukum", "Legal Research")}
        description={tx(
          "Pertanyaan, bukti, verifikasi, dan kesimpulan dipisahkan secara eksplisit. Pipeline tidak menampilkan rantai pemikiran privat.",
          "Question, evidence, verification, and conclusion are explicitly separated. The pipeline never exposes private chain-of-thought.",
        )}
        actions={
          result ? (
            <button type="button" className="btn btn-secondary btn-xs" onClick={() => setResult(null)}>
              <Icon name="plus" size={14} /> {tx("Riset baru", "New research")}
            </button>
          ) : null
        }
      />

      <div className={`research-grid ${showEvidence ? "" : "research-grid-no-aside"}`}>
        <div className="min-w-0 space-y-5">
          <Card>
            <form onSubmit={runResearch}>
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="w-full">
                  <div className="label">{tx("Pertanyaan hukum", "Legal question")}</div>
                  <textarea
                    rows={4}
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder={tx(
                      "Contoh: Apakah perusahaan boleh melakukan PHK terhadap karyawan yang menolak mutasi ke luar kota?",
                      "Example: May an employer terminate an employee who refuses a transfer to another city?",
                    )}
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
                    {tx("Kedalaman disarankan:", "Suggested depth:")} {titleCase(validation.suggested_depth)}. {query.trim().length} {tx("karakter.", "characters.")}
                  </p>
                )}
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5">
                <span className="mr-1 self-center text-[10px] font-semibold uppercase tracking-wide" style={{ color: "var(--muted)" }}>Preset</span>
                {PRESETS.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    className="chip hover:opacity-80"
                    onClick={() => {
                      setQuery(preset.query);
                      setDomains(preset.domains || []);
                      setDepth(preset.depth || "standard");
                    }}
                  >
                    {tx(preset.labelId, preset.labelEn)}
                  </button>
                ))}
              </div>

              <div className="mt-4 grid gap-3 md:grid-cols-3">
                <div>
                  <label className="label" htmlFor="research-date">{tx("Tanggal penelitian", "Research date")}</label>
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
                    {tx("Keberlakuan dihitung per tanggal ini.", "Validity is evaluated as of this date.")}
                  </p>
                </div>
                <div>
                  <label className="label" htmlFor="jurisdiction">{tx("Yurisdiksi", "Jurisdiction")}</label>
                  <select id="jurisdiction" className="select" value={jurisdiction} onChange={(event) => setJurisdiction(event.target.value)}>
                    <option value="Indonesia">Indonesia</option>
                  </select>
                  <p className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    {tx("Yurisdiksi lain belum didukung.", "Other jurisdictions are not supported yet.")}
                  </p>
                </div>
                <div>
                  <label className="label" htmlFor="depth">{tx("Kedalaman riset", "Research depth")}</label>
                  <select id="depth" className="select" value={depth} onChange={(event) => setDepth(event.target.value)}>
                    {depthOptions.map((option) => (
                      <option key={option.id} value={option.id}>{option.label} — {option.hint}</option>
                    ))}
                  </select>
                  <p className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    {tx("Mengontrol batas retrieval, graf, dan subtugas.", "Controls retrieval, graph, and subtask limits.")}
                  </p>
                </div>
              </div>

              <div className="mt-4">
                <div className="label">{tx("Domain hukum", "Legal domains")}</div>
                <div className="flex flex-wrap gap-1.5">
                  {domainOptions.map((domain) => (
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
                  {tx("Batasan sumber dan opsi lanjutan", "Source restrictions and advanced options")}
                </summary>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {sourceFilterOptions.map((source) => (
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
                  {tx(
                    "Filter tidak pernah membuat daftar bukti kosong secara diam-diam; jika tidak ada yang cocok, pipeline kembali ke seluruh bukti dan mencatatnya.",
                    "Filters never silently leave evidence empty; if none match, the pipeline falls back to all evidence and records it.",
                  )}
                </p>
              </details>

              <div className="mt-4 flex flex-col gap-2 border-t pt-3 sm:flex-row sm:items-center sm:justify-between" style={{ borderColor: "var(--border)" }}>
                <div className="flex items-center gap-2 text-[10px]" style={{ color: "var(--muted)" }}>
                  <Icon name="lock" size={12} />
                  {tx("Hasil disimpan ke riwayat dengan execution ID.", "Results are saved to history with an execution ID.")}
                </div>
                <button type="submit" className="btn btn-primary text-sm px-5" disabled={!canRun}>
                  {isLoading ? <Spinner size={15} /> : <Icon name="play" size={15} />}
                  {isLoading ? tx("Menjalankan pipeline...", "Running pipeline...") : tx("Jalankan riset", "Run research")}
                </button>
              </div>
            </form>
          </Card>

          {error && <ErrorState error={error} onRetry={runResearch} />}

          {(isLoading || result) && (
            <Card>
              <SectionHeading
                title={tx("Timeline pipeline", "Pipeline timeline")}
                description={tx(
                  "Sepuluh tahap dengan status, durasi, jumlah bukti, peringatan, dan retry. Ringkasan saja, tanpa chain-of-thought privat.",
                  "Ten stages with status, duration, evidence count, warnings, and retries. Summaries only, no private chain-of-thought.",
                )}
                icon="activity"
                action={
                  result && (
                    <Badge tone={result.guardrails?.abstained ? "warning" : "success"}>
                      {result.guardrails?.abstained ? tx("Abstain terkendali", "Controlled abstention") : tx("Selesai", "Completed")}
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
                              {stage.label || fallbackStages[index]}
                            </span>
                            {status !== "pending" && <StatusBadge status={status} />}
                          </div>
                          <div className="flex items-center gap-2 text-[10px]" style={{ color: "var(--muted)" }}>
                            {stage.duration_ms > 0 && <span>{duration(stage.duration_ms)}</span>}
                            {stage.evidence_count > 0 && <span>· {stage.evidence_count} {tx("bukti", "evidence")}</span>}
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
                  <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{tx("Status bukti", "Evidence status")}</div>
                  <div className="mt-1.5 flex items-center gap-2 text-sm font-bold" style={{ color: "var(--ink)" }}>
                    <StatusDot status={result.assessment?.decision} />
                    {titleCase(result.assessment?.decision || result.verification?.evidence_status)}
                  </div>
                  <div className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    {tx("Skor", "Score")} {result.assessment?.overall_score ?? "—"} · {tx("cakupan", "coverage")} {Math.round((result.verification?.coverage || 0) * 100)}%
                  </div>
                </div>
                <div className="card p-4">
                  <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{tx("Keabsahan temporal", "Temporal validity")}</div>
                  <div className="mt-1.5 flex items-center gap-2 text-sm font-bold" style={{ color: "var(--ink)" }}>
                    <StatusDot status={result.temporal_verification?.status} />
                    {titleCase(result.temporal_verification?.status || "unverified")}
                  </div>
                  <div className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    {tx("Per", "As of")} {formatDate(result.research_date)} · {result.temporal_verification?.currently_in_force || 0}/{result.temporal_verification?.checked || 0} {tx("berlaku", "in force")}
                  </div>
                </div>
                <div className="card p-4">
                  <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{tx("Presisi sitasi", "Citation precision")}</div>
                  <div className="mt-1.5 text-sm font-bold" style={{ color: "var(--ink)" }}>
                    {Math.round((result.citation_validation?.citation_precision || 0) * 100)}%
                  </div>
                  <div className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
                    {result.citation_validation?.valid ? tx("Validasi lulus", "Validation passed") : tx("Perlu perhatian", "Needs review")}
                  </div>
                </div>
                <div className="card p-4">
                  <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{tx("Eksekusi", "Execution")}</div>
                  <div className="mt-1.5 text-sm font-bold" style={{ color: "var(--ink)" }}>{duration(result.elapsed_ms)}</div>
                  <div className="mt-1 truncate text-[10px] font-mono" style={{ color: "var(--muted)" }} title={result.execution_id}>
                    {result.execution_id}
                  </div>
                </div>
              </div>

              {result.retrieval_diagnostics?.corrective_retrieval?.attempted && (
                <div className="rounded-xl border p-3" style={{ borderColor: "color-mix(in srgb, var(--info) 28%, transparent)", background: "var(--info-soft)" }}>
                  <p className="text-[10px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                    <strong style={{ color: "var(--info)" }}>{tx("Corrective retrieval dijalankan.", "Corrective retrieval ran.")}</strong>{" "}
                    {result.retrieval_diagnostics.corrective_retrieval.added || 0}{" "}
                    {tx(
                      "bukti tambahan ditemukan untuk isu yang belum tercakup; auditor menilai ulang bukti sebelum sintesis.",
                      "additional evidence items found for uncovered issues; auditor re-evaluated evidence before synthesis.",
                    )}
                  </p>
                </div>
              )}

              {result.guardrails?.abstained && (
                <div className="rounded-xl border p-4" style={{ borderColor: "color-mix(in srgb, var(--warning) 32%, transparent)", background: "var(--warning-soft)" }}>
                  <div className="flex items-start gap-2.5">
                    <Icon name="alert" size={18} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" />
                    <div>
                      <div className="text-xs font-bold" style={{ color: "var(--warning)" }}>{tx("Sistem memilih abstain", "System chose to abstain")}</div>
                      <p className="mt-1 text-[11px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                        {tx(
                          "Bukti tidak cukup, sitasi tidak lolos validasi, atau terdapat konflik yang belum terselesaikan. Jawaban definitif tidak diberikan. Periksa bukti di panel kanan atau ubah tanggal/pertanyaan.",
                          "Evidence is insufficient, citations failed validation, or unresolved conflicts exist. No definitive answer was issued. Inspect evidence on the right or adjust date/query.",
                        )}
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
                      <div className="text-xs font-bold" style={{ color: "var(--danger)" }}>{tx("Konflik peraturan terdeteksi", "Regulatory conflicts detected")}</div>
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
                      <h2 className="text-sm font-bold" style={{ color: "var(--ink)" }}>{tx("Opini hukum terstruktur", "Structured legal opinion")}</h2>
                      <Badge tone={result.research_depth === "comprehensive" ? "accent" : "neutral"}>{result.research_depth}</Badge>
                    </div>
                    <p className="mt-0.5 text-[10px]" style={{ color: "var(--muted)" }}>
                      {tx("Teks statutori dan interpretasi AI dibedakan. Sitasi dapat diklik untuk membuka bukti.", "Statutory text and AI interpretation are separated. Click citations to open evidence.")}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 no-print">
                    <button type="button" className="btn btn-ghost btn-xs" onClick={handleCopy} title={tx("Salin jawaban", "Copy answer")}>
                      <Icon name="copy" size={13} /> {tx("Salin", "Copy")}
                    </button>
                    <button type="button" className="btn btn-ghost btn-xs" onClick={handleExport} title={tx("Ekspor Markdown", "Export Markdown")}>
                      <Icon name="download" size={13} /> MD
                    </button>
                    <button type="button" className="btn btn-ghost btn-xs" onClick={handlePrint} title={tx("Ekspor PDF melalui dialog cetak", "Export PDF via print dialog")}>
                      <Icon name="printer" size={13} /> PDF
                    </button>
                    <button type="button" className="btn btn-ghost btn-xs" onClick={handleSpeak} disabled={isTTSProcessing}>
                      <Icon name={isSpeaking ? "stop" : "volume"} size={13} />
                      {isSpeaking ? tx("Berhenti", "Stop") : tx("Dengarkan", "Listen")}
                    </button>
                    <button type="button" className="btn btn-secondary btn-xs" onClick={runResearch} disabled={isLoading}>
                      <Icon name="refresh" size={13} /> {tx("Ulangi", "Rerun")}
                    </button>
                  </div>
                </div>

                <div className="mt-4 space-y-2">
                  {sectionOrder.map((key) => {
                    const values = sections[key] || [];
                    const isOpen = openSections[key] !== false;
                    const isInterpretation = key === "legal_interpretation";
                    const label = isEnglish
                      ? SECTION_LABELS_EN[key] || titleCase(key)
                      : sectionLabels[key] || titleCase(key);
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
                            {label}
                            {isInterpretation && <Badge tone="info">{tx("Interpretasi AI", "AI Interpretation")}</Badge>}
                          </span>
                          <Icon name={isOpen ? "chevronDown" : "chevronRight"} size={15} style={{ color: "var(--muted)" }} />
                        </button>
                        {isOpen && (
                          <div className="border-t px-4 pb-4 pt-2" style={{ borderColor: "var(--border)" }}>
                            {values.length === 0 ? (
                              <p className="text-xs italic" style={{ color: "var(--muted)" }}>{tx("Tidak ada temuan pada bagian ini.", "No findings in this section.")}</p>
                            ) : (
                              <Markdown content={Array.isArray(values) ? values.join("\n\n") : String(values)} onCitation={openCitation} />
                            )}
                            {isInterpretation && values.length > 0 && (
                              <p className="mt-2 rounded-lg border-l-2 pl-2.5 text-[10px] leading-relaxed" style={{ borderColor: "var(--accent)", color: "var(--muted)" }}>
                                {tx(
                                  "Bagian ini adalah interpretasi yang dihasilkan AI, bukan teks resmi peraturan. Periksa kutipan asli di panel bukti.",
                                  "This section is AI-generated interpretation, not official statutory text. Check the original excerpts in the evidence panel.",
                                )}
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
                      <Icon name="info" size={14} style={{ color: "var(--accent)" }} /> {tx("Batasan dan peringatan", "Limitations and warnings")}
                    </div>
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
                      {result.guardrails.limitations.map((item, index) => <li key={index}>{item}</li>)}
                    </ul>
                  </div>
                )}

                {ttsError && (
                  <p className="mt-2 text-[10px]" style={{ color: "var(--warning)" }}>
                    {tx("Audio tidak tersedia:", "Audio unavailable:")} {ttsError}
                  </p>
                )}
                <div className="mt-4 flex flex-wrap items-center gap-3 border-t pt-3 text-[10px]" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
                  <span>Corpus <span className="font-mono">{result.corpus_version || "—"}</span></span>
                  <span>·</span>
                  <span>{result.configuration?.llm_provider} / {result.configuration?.llm_model}</span>
                  <span>·</span>
                  <span>Fusion {result.configuration?.fusion_mode}</span>
                  <span>·</span>
                  <span>{formatNumber(evidence.length)} {tx("bukti", "evidence")}</span>
                </div>

                <div className="mt-3 rounded-lg border px-3 py-2 text-[10px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
                  {result.disclaimer || tx("Alat riset hukum; bukan pengganti nasihat hukum profesional.", "Legal research tool; not a substitute for professional legal advice.")}
                </div>
              </Card>
            </>
          )}

          {!isLoading && !result && !error && (
            <Card>
              <EmptyState
                icon="research"
                title={tx("Belum ada riset yang dijalankan", "No research run yet")}
                description={tx(
                  "Pipeline akan menampilkan sepuluh tahap, bukti yang dapat diperiksa, status temporal, validasi sitasi, dan batasan jawaban.",
                  "The pipeline displays ten stages, inspectable evidence, temporal status, citation validation, and answer limitations.",
                )}
              />
            </Card>
          )}
        </div>

        <aside className={showEvidence ? "" : "hidden"}>
          <div className="sticky top-[72px] space-y-3">
            <Card padded={false} className="overflow-hidden">
              <div className="flex items-center justify-between border-b px-4 py-3" style={{ borderColor: "var(--border)" }}>
                <div>
                  <div className="text-xs font-bold" style={{ color: "var(--ink)" }}>{tx("Inspektur bukti", "Evidence inspector")}</div>
                  <div className="text-[10px]" style={{ color: "var(--muted)" }}>
                    {evidence.length} {tx("dokumen · klik untuk detail", "documents · click for detail")}
                  </div>
                </div>
                <button type="button" className="btn btn-ghost btn-xs xl:hidden" onClick={() => setShowEvidence(false)} aria-label={tx("Tutup panel bukti", "Close evidence panel")}>
                  <Icon name="close" size={14} />
                </button>
              </div>
              <div className="max-h-[calc(100dvh-180px)] overflow-y-auto scroll-thin p-3">
                {!result && (
                  <EmptyState
                    icon="layers"
                    title={tx("Bukti akan tampil di sini", "Evidence will appear here")}
                    description={tx("Setiap dokumen menampilkan sumber, status, kanal retrieval, skor, dan kutipan asli.", "Each document shows source, status, retrieval channel, score, and original excerpt.")}
                  />
                )}
                {result && evidence.length === 0 && (
                  <EmptyState icon="alert" title={tx("Tidak ada bukti", "No evidence")} description={tx("Pipeline tidak menemukan dokumen yang dapat diverifikasi.", "The pipeline found no verifiable documents.")} />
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
                              <span className="chip text-[9px]">{item.type || tx("sumber", "source")}</span>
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
                                <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{tx("Detail bukti", "Evidence detail")}</div>
                                <button type="button" className="btn btn-ghost btn-xs" onClick={() => setSelectedEvidence(null)} aria-label={tx("Tutup detail", "Close detail")}>
                                  <Icon name="close" size={12} />
                                </button>
                              </div>
                              <DataList
                                columns={1}
                                items={[
                                  [tx("Regulasi", "Regulation"), item.title],
                                  [tx("Kelas sumber", "Source class"), sourceClassLabel(item.source_class)],
                                  [tx("Tipe", "Type"), item.type],
                                  [tx("Nomor / tahun", "Number / year"), [item.number, item.year].filter(Boolean).join(" / ")],
                                  [tx("Pasal / ayat", "Article / paragraph"), [item.article, item.paragraph].filter(Boolean).join(" ")],
                                  [tx("Status hukum", "Legal status"), item.status],
                                  [tx("Berlaku sejak", "Effective from"), item.effective_from],
                                  [tx("Berakhir", "Effective until"), item.effective_until],
                                  [tx("Kanal retrieval", "Retrieval channel"), item.retrieval_channel],
                                  [tx("Skor retrieval", "Retrieval score"), item.retrieval_score],
                                  [tx("Skor reranker", "Reranker score"), item.reranker_score ?? tx("tidak tersedia", "unavailable")],
                                  [tx("Otoritas", "Authority"), item.source_authority],
                                  [tx("Provenans", "Provenance"), item.provenance || item.data_origin],
                                  [tx("Versi dokumen", "Document version"), item.document_version],
                                  [tx("Verifikasi", "Verification"), verified ? `${verified.temporal_valid ? tx("temporal valid", "temporally valid") : tx("temporal bermasalah", "temporal issue")} · ${tx("skor", "score")} ${verified.relevance_score}` : tx("tidak ada audit item", "no item audit")],
                                  [tx("Status temporal", "Temporal status"), item.temporal_valid === false ? `${tx("Tidak berlaku", "Not in force")} — ${item.temporal_reason || tx("periksa tanggal", "check date")}` : item.temporal_valid === true ? tx("Berlaku pada tanggal penelitian", "In force on research date") : tx("Tidak terverifikasi", "Unverified")],
                                ]}
                              />
                              <div className="mt-3">
                                <div className="label">{tx("Kutipan asli", "Original excerpt")}</div>
                                <p className="max-h-52 overflow-y-auto rounded-lg border p-2.5 text-[10px] leading-relaxed scroll-thin" style={{ borderColor: "var(--border)", background: "var(--surface)", color: "var(--ink-soft)" }}>
                                  {item.text_excerpt || tx("Tidak ada teks.", "No text.")}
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
                                  <Icon name="documents" size={12} /> {tx("Buka dokumen", "Open document")}
                                </button>
                                {item.source_url && (
                                  <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="btn btn-ghost btn-xs">
                                    <Icon name="external" size={12} /> {tx("Sumber resmi", "Official source")}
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
                <SectionHeading title={tx("Peringatan temporal", "Temporal warnings")} icon="clock" />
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
          <Icon name="layers" size={15} /> {tx("Bukti", "Evidence")} ({evidence.length})
        </button>
      )}
    </div>
  );
}
