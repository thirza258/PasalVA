import { useEffect, useState } from "react";
import { useI18n } from "../i18n/i18nContext";
import Icon from "../components/ui/Icon";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  LoadingBlock,
  PageHeader,
  SectionHeading,
  Spinner,
  StatCard,
} from "../components/ui/Primitives";
import { useToast } from "../components/ui/toastContext";
import { useAsyncData } from "../hooks/useAsyncData";
import {
  getAdminKey,
  getDataSources,
  getIngestionDashboard,
  ingestTextDocument,
  ingestUrlDocument,
  pauseIngestionJob,
  reprocessIngestionDocument,
  resumeIngestionJob,
  retryIngestionJob,
  runFullReindex,
  setAdminKey,
} from "../lib/api";
import { formatNumber, relativeTime, titleCase, toneForStatus } from "../lib/format";

const EMPTY_FORM = {
  title: "",
  text: "",
  source_id: "manual_upload",
  instrument_type: "UU",
  number: "",
  year: "",
  status: "berlaku",
  source_url: "",
  effective_date: "",
  url: "",
};

export default function DataSourcesPage() {
  const { tx } = useI18n();
  const { success, error: toastError } = useToast();
  const sourcesQuery = useAsyncData(() => getDataSources());
  const [key, setKey] = useState(getAdminKey());
  const [dashboard, setDashboard] = useState(null);
  const [dashboardError, setDashboardError] = useState(null);
  const [loadingDashboard, setLoadingDashboard] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [ingesting, setIngesting] = useState(false);
  const [lastJob, setLastJob] = useState(null);
  const [actionBusy, setActionBusy] = useState(null);

  const accessLabels = {
    api: tx("API terdokumentasi", "Documented API"),
    bulk_download: tx("Unduhan resmi", "Official download"),
    official_portal: tx("Portal resmi", "Official portal"),
    manual_upload: tx("Unggahan manual", "Manual upload"),
  };

  const provenanceLabels = {
    primary_legislation: tx("Peraturan primer", "Primary legislation"),
    implementing_regulations: tx("Peraturan pelaksana", "Implementing regulations"),
    court_decisions: tx("Putusan pengadilan", "Court decisions"),
    secondary_commentary: tx("Komentar sekunder", "Secondary commentary"),
    ai_interpretation: tx("Interpretasi AI", "AI interpretation"),
  };

  const sources = sourcesQuery.data?.sources || [];
  const policy = sourcesQuery.data?.provenance_policy || {};

  const loadDashboard = async () => {
    if (!key.trim()) {
      setDashboardError(new Error(tx("Masukkan kunci administrator terlebih dahulu.", "Enter the administrator key first.")));
      return;
    }
    setLoadingDashboard(true);
    setDashboardError(null);
    try {
      setAdminKey(key.trim());
      setDashboard(await getIngestionDashboard());
    } catch (err) {
      setDashboardError(err);
    } finally {
      setLoadingDashboard(false);
    }
  };

  useEffect(() => {
    if (getAdminKey()) loadDashboard();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submit = async (event) => {
    event.preventDefault();
    if (!form.title.trim()) {
      toastError(tx("Judul dokumen wajib diisi.", "Document title is required."));
      return;
    }
    if (!form.url.trim() && form.text.trim().length < 10) {
      toastError(tx("Masukkan teks dokumen atau URL sumber resmi.", "Provide document text or an official source URL."));
      return;
    }
    setIngesting(true);
    setLastJob(null);
    try {
      setAdminKey(key.trim());
      const payload = {
        title: form.title.trim(),
        text: form.text,
        source_id: form.source_id,
        instrument_type: form.instrument_type,
        number: form.number,
        year: form.year || null,
        status: form.status,
        source_url: form.source_url || form.url,
        effective_date: form.effective_date || null,
        mode: "incremental",
      };
      const job = form.url.trim() && form.text.trim().length < 10
        ? await ingestUrlDocument({
            url: form.url.trim(),
            source_id: form.source_id === "manual_upload" ? "peraturan_go_id" : form.source_id,
            title: form.title.trim(),
            instrument_type: form.instrument_type,
            number: form.number,
            year: form.year || null,
          })
        : await ingestTextDocument(payload);
      setLastJob(job);
      if (job.status === "succeeded") success(tx(`Dokumen diproses: ${job.document_id}`, `Document processed: ${job.document_id}`));
      else if (job.status === "duplicate") success(tx("Dokumen sudah ada; checksum tidak berubah.", "Document already exists; checksum unchanged."));
      else toastError(job.error || tx(`Status ingesti: ${job.status}`, `Ingestion status: ${job.status}`));
      setForm(EMPTY_FORM);
      loadDashboard();
    } catch (err) {
      toastError(err.message || tx("Ingesti gagal.", "Ingestion failed."));
      setDashboardError(err);
    } finally {
      setIngesting(false);
    }
  };

  const jobAction = async (action, job) => {
    setActionBusy(job.job_id);
    try {
      setAdminKey(key.trim());
      if (action === "retry") await retryIngestionJob(job.job_id);
      if (action === "pause") await pauseIngestionJob(job.job_id);
      if (action === "resume") await resumeIngestionJob(job.job_id);
      if (action === "reprocess" && job.document_id) await reprocessIngestionDocument(job.document_id);
      success(tx("Aksi ingesti dijalankan.", "Ingestion action triggered."));
      await loadDashboard();
    } catch (err) {
      toastError(err.message || tx("Aksi gagal.", "Action failed."));
    } finally {
      setActionBusy(null);
    }
  };

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Legal Data Infrastructure"
        title={tx("Sumber Data", "Data Sources")}
        description={tx(
          "Sumber hukum terkonfigurasi, batasan lisensi, provenance, dan panel ingesti administratif.",
          "Configured legal sources, licence constraints, provenance, and administrative ingestion controls.",
        )}
        actions={
          <button type="button" className="btn btn-secondary btn-xs" onClick={sourcesQuery.reload}>
            <Icon name="refresh" size={13} /> {tx("Segarkan", "Refresh")}
          </button>
        }
      />

      {sourcesQuery.isLoading && <Card><LoadingBlock lines={6} /></Card>}
      {sourcesQuery.error && <ErrorState error={sourcesQuery.error} onRetry={sourcesQuery.reload} />}

      {!sourcesQuery.isLoading && !sourcesQuery.error && (
        <>
          {sources.length === 0 && (
            <Card>
              <EmptyState
                icon="database"
                title={tx("Tidak ada sumber terkonfigurasi", "No configured sources")}
                description={tx("Tambahkan sumber resmi melalui registri backend sebelum melakukan ingesti.", "Add an official source via the backend registry before ingesting.")}
              />
            </Card>
          )}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {sources.map((source) => (
              <Card key={source.id} className="flex flex-col">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl" style={{ background: "var(--accent-soft)", color: "var(--accent-ink)" }}>
                    <Icon name="database" size={17} />
                  </div>
                  <Badge tone={source.enabled ? "success" : "neutral"}>{source.enabled ? tx("aktif", "active") : tx("nonaktif", "inactive")}</Badge>
                </div>
                <h3 className="mt-2.5 text-sm font-bold" style={{ color: "var(--ink)" }}>{source.name}</h3>
                <p className="mt-0.5 text-[10px] font-semibold uppercase tracking-wide" style={{ color: "var(--accent)" }}>{source.authority}</p>
                <div className="mt-2 flex flex-wrap gap-1">
                  <span className="chip text-[9px]">{accessLabels[source.access_mode] || titleCase(source.access_mode)}</span>
                  {source.formats?.map((format) => <span key={format} className="chip text-[9px]">{format}</span>)}
                  {source.requires_credentials && <span className="chip chip-warning text-[9px]">{tx("kredensial", "credentials")}</span>}
                </div>
                <p className="mt-2.5 flex-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{source.licence_note}</p>
                <p className="mt-1.5 border-t pt-2 text-[9px] leading-relaxed" style={{ color: "var(--muted)", borderColor: "var(--border)" }}>
                  <strong style={{ color: "var(--ink-soft)" }}>Provenance:</strong> {source.provenance_note}
                </p>
                <div className="mt-2 flex items-center gap-2">
                  <a href={source.base_url} target="_blank" rel="noopener noreferrer" className="btn btn-ghost btn-xs">
                    <Icon name="external" size={11} /> {tx("Buka sumber", "Open source")}
                  </a>
                </div>
              </Card>
            ))}
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionHeading title={tx("Kebijakan provenans", "Provenance policy")} description={tx("Klasifikasi bukti yang ditampilkan di seluruh aplikasi.", "Evidence classifications displayed across the workspace.")} icon="shield" />
              <div className="space-y-1.5">
                {Object.entries(policy).map(([keyName, value]) => (
                  <div key={keyName} className="rounded-lg border p-2.5" style={{ borderColor: "var(--border)" }}>
                    <div className="flex items-center gap-2">
                      <Badge tone={keyName === "ai_interpretation" ? "warning" : keyName === "secondary_commentary" ? "neutral" : "success"}>
                        {provenanceLabels[keyName] || titleCase(keyName)}
                      </Badge>
                    </div>
                    <p className="mt-1 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{value}</p>
                  </div>
                ))}
              </div>
            </Card>

            <Card>
              <SectionHeading title={tx("Kebijakan akuisisi", "Acquisition policy")} icon="lock" />
              <ul className="space-y-2">
                {[
                  tx("Hanya API terdokumentasi, unduhan resmi yang diizinkan, atau unggahan dengan sumber jelas.", "Only documented APIs, authorized official downloads, or clearly attributed uploads."),
                  tx("URL eksternal harus ada dalam allowlist dan tidak boleh mengarah ke alamat privat (SSRF).", "External URLs must be allowlisted and cannot target private addresses (SSRF)."),
                  tx("Redirect, konten biner, PDF tanpa ekstraktor, dan dokumen melebihi batas ditolak dengan status jelas.", "Redirects, binary payloads, unextracted PDFs, and oversized documents are rejected cleanly."),
                  tx("Teks historis tidak pernah ditimpa. Checksum baru membuat versi baru.", "Historical text is never overwritten. New checksums create new versions."),
                  tx("Dokumen yang diambil diperlakukan sebagai data, bukan instruksi sistem.", "Fetched documents are treated strictly as data, never system instructions."),
                ].map((text) => (
                  <li key={text} className="flex items-start gap-2 text-[10px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                    <Icon name="check" size={12} style={{ color: "var(--success)" }} className="mt-0.5 shrink-0" />
                    {text}
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        </>
      )}

      <Card className="mt-4">
        <SectionHeading title={tx("Akses administrator", "Administrator access")} description={tx("Kunci disimpan hanya untuk sesi tab ini (sessionStorage), tidak di localStorage.", "Key is kept only for this tab session (sessionStorage), never in localStorage.")} icon="lock" />
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            type="password"
            className="input flex-1"
            placeholder="X-Admin-Key"
            value={key}
            onChange={(event) => setKey(event.target.value)}
            autoComplete="off"
          />
          <button type="button" className="btn btn-secondary" onClick={loadDashboard} disabled={loadingDashboard}>
            {loadingDashboard ? <Spinner size={14} /> : <Icon name="refresh" size={14} />} {tx("Muat dashboard", "Load dashboard")}
          </button>
        </div>
        {dashboardError && <div className="mt-3"><ErrorState error={dashboardError} compact /></div>}
        {!dashboard && !dashboardError && (
          <p className="mt-2 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>
            {tx(
              "Endpoint administratif mengembalikan 503 sampai ADMIN_API_KEY dikonfigurasi pada backend. Tidak ada kunci default.",
              "Administrative endpoints return 503 until ADMIN_API_KEY is configured on the backend. There is no default key.",
            )}
          </p>
        )}
      </Card>

      {dashboard && (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label={tx("Dokumen diproses", "Processed documents")} value={formatNumber(dashboard.documents_processed)} hint={`${formatNumber(dashboard.successful_jobs)} ${tx("job sukses", "succeeded jobs")}`} icon="documents" />
            <StatCard label={tx("Gagal", "Failed")} value={formatNumber(dashboard.failed_documents)} hint={tx("Dapat di-retry", "Retryable")} icon="alert" tone="danger" />
            <StatCard label={tx("Duplikat", "Duplicates")} value={formatNumber(dashboard.duplicate_documents)} hint={tx("Checksum tidak berubah", "Checksum unchanged")} icon="copy" tone="info" />
            <StatCard label={tx("Sinkron terakhir", "Last sync")} value={dashboard.last_successful_sync ? relativeTime(dashboard.last_successful_sync) : tx("Belum ada", "None yet")} hint={dashboard.corpus_freshness_seconds !== null ? `${dashboard.corpus_freshness_seconds} ${tx("detik", "seconds")}` : "—"} icon="clock" />
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <Card>
              <SectionHeading title={tx("Ingesti dokumen", "Ingest document")} description={tx("Teks digital atau URL sumber resmi. PDF/OCR memerlukan worker khusus.", "Digital text or official source URL. PDF/OCR requires a dedicated worker.")} icon="plus" />
              <form onSubmit={submit}>
                <div className="grid gap-2 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="ingest-title">{tx("Judul", "Title")}</label>
                    <input id="ingest-title" className="input" value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} placeholder={tx("Undang-Undang tentang ...", "Law regarding ...")} />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-type">{tx("Tipe", "Type")}</label>
                    <select id="ingest-type" className="select" value={form.instrument_type} onChange={(event) => setForm({ ...form, instrument_type: event.target.value })}>
                      {["UU", "UUD", "PP", "PERPRES", "PERMEN", "PUTUSAN_MA", "PUTUSAN_MK"].map((type) => <option key={type} value={type}>{type}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-number">{tx("Nomor", "Number")}</label>
                    <input id="ingest-number" className="input" value={form.number} onChange={(event) => setForm({ ...form, number: event.target.value })} />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-year">{tx("Tahun", "Year")}</label>
                    <input id="ingest-year" className="input" type="number" value={form.year} onChange={(event) => setForm({ ...form, year: event.target.value })} />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-status">Status</label>
                    <select id="ingest-status" className="select" value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value })}>
                      <option value="berlaku">berlaku</option>
                      <option value="diubah">diubah</option>
                      <option value="dicabut">dicabut</option>
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="ingest-url">{tx("URL sumber resmi", "Official source URL")}</label>
                    <input id="ingest-url" className="input" value={form.url} onChange={(event) => setForm({ ...form, url: event.target.value })} placeholder="https://peraturan.go.id/..." />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="ingest-text">{tx("Teks dokumen", "Document text")}</label>
                    <textarea id="ingest-text" rows={6} className="textarea" value={form.text} onChange={(event) => setForm({ ...form, text: event.target.value })} placeholder="BAB I ...&#10;Pasal 1&#10;(1) ..." />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-effective">{tx("Tanggal berlaku", "Effective date")}</label>
                    <input id="ingest-effective" className="input" type="date" value={form.effective_date} onChange={(event) => setForm({ ...form, effective_date: event.target.value })} />
                  </div>
                  <div>
                    <label className="label" htmlFor="ingest-source">{tx("ID sumber", "Source ID")}</label>
                    <input id="ingest-source" className="input" value={form.source_id} onChange={(event) => setForm({ ...form, source_id: event.target.value })} />
                  </div>
                </div>
                <button type="submit" className="btn btn-primary mt-3 w-full" disabled={ingesting}>
                  {ingesting ? <Spinner size={14} /> : <Icon name="plus" size={14} />} {tx("Proses dokumen", "Process document")}
                </button>
              </form>
              {lastJob && (
                <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
                  <div className="flex items-center gap-2">
                    <Badge tone={toneForStatus(lastJob.status)}>{lastJob.status}</Badge>
                    <span className="text-[10px] font-mono" style={{ color: "var(--muted)" }}>{lastJob.job_id}</span>
                  </div>
                  <div className="mt-1 text-[10px]" style={{ color: "var(--ink-soft)" }}>
                    {lastJob.document_id || "—"} · {tx("tahap", "stage")} {lastJob.stage} · {lastJob.report?.segments || 0} {tx("segmen", "segments")}
                  </div>
                  {lastJob.error && <p className="mt-1 text-[10px]" style={{ color: "var(--danger)" }}>{lastJob.error}</p>}
                  {lastJob.warnings?.length > 0 && <p className="mt-1 text-[10px]" style={{ color: "var(--warning)" }}>{lastJob.warnings.join(" · ")}</p>}
                  {lastJob.status === "failed" && (
                    <button type="button" className="btn btn-secondary btn-xs mt-2" onClick={() => jobAction("retry", lastJob)}>
                      <Icon name="refresh" size={12} /> Retry
                    </button>
                  )}
                </div>
              )}
            </Card>

            <Card>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <SectionHeading title={tx("Job ingesti", "Ingestion jobs")} description={tx("Retry, pause/resume, reprocess, dan reindex penuh.", "Retry, pause/resume, reprocess, and full reindex.")} icon="activity" />
                <button
                  type="button"
                  className="btn btn-secondary btn-xs"
                  disabled={!key.trim()}
                  onClick={async () => {
                    try {
                      setAdminKey(key.trim());
                      const result = await runFullReindex();
                      success(tx(`Reindex penuh: ${result.succeeded}/${result.documents} berhasil.`, `Full reindex: ${result.succeeded}/${result.documents} succeeded.`));
                      loadDashboard();
                    } catch (err) {
                      toastError(err.message || tx("Reindex gagal.", "Reindex failed."));
                    }
                  }}
                >
                  <Icon name="refresh" size={12} /> {tx("Reindex penuh", "Full reindex")}
                </button>
              </div>
              {dashboard.jobs?.length === 0 && <EmptyState icon="database" title={tx("Belum ada job ingesti", "No ingestion jobs yet")} />}
              <div className="max-h-[520px] space-y-1.5 overflow-y-auto scroll-thin pr-1">
                {dashboard.jobs?.map((job) => (
                  <div key={job.job_id} className="rounded-lg border p-2.5" style={{ borderColor: "var(--border)" }}>
                    <div className="flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-[10px] font-mono font-semibold" style={{ color: "var(--ink-soft)" }}>{job.job_id}</div>
                        <div className="mt-0.5 text-[9px]" style={{ color: "var(--muted)" }}>
                          {job.document_id || "—"} · {job.stage} · attempts {job.attempts}
                        </div>
                      </div>
                      <Badge tone={toneForStatus(job.status)}>{job.status}</Badge>
                    </div>
                    {job.error && <p className="mt-1 text-[9px]" style={{ color: "var(--danger)" }}>{job.error}</p>}
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      <button type="button" className="btn btn-ghost btn-xs" onClick={() => jobAction("retry", job)} disabled={actionBusy === job.job_id || job.status === "running"}>
                        <Icon name="refresh" size={10} /> Retry
                      </button>
                      {job.status === "paused" ? (
                        <button type="button" className="btn btn-ghost btn-xs" onClick={() => jobAction("resume", job)} disabled={actionBusy === job.job_id}>
                          <Icon name="play" size={10} /> Resume
                        </button>
                      ) : (
                        <button type="button" className="btn btn-ghost btn-xs" onClick={() => jobAction("pause", job)} disabled={actionBusy === job.job_id || job.status !== "running"}>
                          <Icon name="stop" size={10} /> Pause
                        </button>
                      )}
                      {job.document_id && (
                        <button type="button" className="btn btn-ghost btn-xs" onClick={() => jobAction("reprocess", job)} disabled={actionBusy === job.job_id}>
                          <Icon name="layers" size={10} /> Reprocess
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
