import { useEffect, useMemo, useState } from "react";
import { useI18n } from "../i18n/i18nContext";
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
  Tabs,
} from "../components/ui/Primitives";
import { useAsyncData } from "../hooks/useAsyncData";
import {
  compareDocuments,
  getDocumentDetail,
  getHierarchicalDocuments,
  getInstrumentHierarchy,
  getInstruments,
} from "../lib/api";
import { sourceKindLabel, titleCase, toneForStatus } from "../lib/format";

function TreeNode({ label, count, active, onClick, icon = "fileText" }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[11px] transition"
      style={{
        background: active ? "var(--accent-soft)" : "transparent",
        color: active ? "var(--accent-ink)" : "var(--ink-soft)",
      }}
    >
      <Icon name={icon} size={13} className="shrink-0" />
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {count !== undefined && <span className="text-[9px]" style={{ color: "var(--muted)" }}>{count}</span>}
    </button>
  );
}

export default function DocumentsPage({ navigate, initialParams = {} }) {
  const { tx } = useI18n();
  const [mode, setMode] = useState("browse");
  const [search, setSearch] = useState(initialParams.query || "");
  const [instrumentType, setInstrumentType] = useState("");
  const [year, setYear] = useState("");
  const [status, setStatus] = useState("");
  const [authority, setAuthority] = useState("");
  const [institution, setInstitution] = useState("");
  const [selectedInstrument, setSelectedInstrument] = useState(initialParams.instrumentId || "");
  const [selectedNode, setSelectedNode] = useState(null);
  const [detailError, setDetailError] = useState(null);
  const [compareLeft, setCompareLeft] = useState("");
  const [compareRight, setCompareRight] = useState("");
  const [comparison, setComparison] = useState(null);
  const [compareError, setCompareError] = useState(null);
  const [isComparing, setIsComparing] = useState(false);

  const instrumentsQuery = useAsyncData(() => getInstruments());
  const documentsQuery = useAsyncData(
    ({ signal }) =>
      getHierarchicalDocuments({
        q: search || undefined,
        instrumentType: instrumentType || undefined,
        year: year || undefined,
        status: status || undefined,
        authority: authority || undefined,
        institution: institution || undefined,
        limit: 2000,
        signal,
      }),
    [search, instrumentType, year, status, authority, institution],
  );

  const instruments = useMemo(
    () => instrumentsQuery.data?.instruments || [],
    [instrumentsQuery.data],
  );
  const documents = documentsQuery.data?.documents || [];
  const filters = documentsQuery.data?.filters || { types: [], years: [], statuses: [], authorities: [] };

  const hierarchyQuery = useAsyncData(
    ({ signal }) => getInstrumentHierarchy(selectedInstrument, { signal }),
    [selectedInstrument],
    { enabled: Boolean(selectedInstrument && mode === "browse") },
  );
  const hierarchy = hierarchyQuery.data || null;

  const activeInstrument = instruments.find((item) => item.instrument_id === selectedInstrument);

  useEffect(() => {
    if (!initialParams.nodeId) return;
    setDetailError(null);
    getDocumentDetail(initialParams.nodeId)
      .then((detail) => {
        setSelectedNode(detail);
        setSelectedInstrument(detail.node?.instrument_id || "");
      })
      .catch(() => {
        setDetailError(new Error(tx(
          "Ketentuan dari tautan tidak ditemukan; menampilkan hasil pencarian.",
          "Provision from link was not found; showing search results.",
        )));
        if (initialParams.query) setSearch(initialParams.query);
      });
  }, [initialParams.nodeId, initialParams.query, tx]);

  useEffect(() => {
    if (initialParams.instrumentId) setSelectedInstrument(initialParams.instrumentId);
  }, [initialParams.instrumentId]);

  const openNode = async (nodeId) => {
    setDetailError(null);
    try {
      const detail = await getDocumentDetail(nodeId);
      setSelectedNode(detail);
    } catch (err) {
      setDetailError(err);
    }
  };

  const runComparison = async () => {
    if (!compareLeft || !compareRight || compareLeft === compareRight) {
      setCompareError(new Error(tx("Pilih dua instrumen yang berbeda.", "Select two different instruments.")));
      return;
    }
    setIsComparing(true);
    setCompareError(null);
    try {
      setComparison(await compareDocuments(compareLeft, compareRight));
    } catch (err) {
      setCompareError(err);
    } finally {
      setIsComparing(false);
    }
  };

  const filteredInstruments = useMemo(() => {
    if (!search) return instruments;
    const needle = search.toLowerCase();
    return instruments.filter(
      (item) =>
        item.title?.toLowerCase().includes(needle) ||
        item.instrument_id?.toLowerCase().includes(needle) ||
        item.articles?.some((article) => article.toLowerCase().includes(needle)),
    );
  }, [instruments, search]);

  const tree = hierarchy?.chapters || [];
  const hasEmpty = !documentsQuery.isLoading && documents.length === 0;

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Hierarchical Legal Library"
        title={tx("Penjelajah Dokumen", "Document Explorer")}
        description={tx(
          "Navigasi Instrument → Bab → Pasal → Ayat → Huruf dengan provenance, status keberlakuan, versi, dan perbandingan antarperaturan.",
          "Navigate Instrument → Chapter → Article → Paragraph → Sub-item with provenance, effective status, versions, and cross-regulation comparison.",
        )}
        actions={
          <Tabs
            active={mode}
            onChange={(next) => setMode(next)}
            tabs={[
              { id: "browse", label: tx("Jelajahi", "Browse") },
              { id: "compare", label: tx("Bandingkan", "Compare") },
            ]}
          />
        }
      />

      {detailError && (
        <div className="mb-4">
          <ErrorState error={detailError} compact />
        </div>
      )}

      {mode === "browse" ? (
        <div className="grid gap-4 xl:grid-cols-[280px_minmax(0,1fr)_minmax(340px,420px)]">
          <Card padded={false} className="overflow-hidden">
            <div className="border-b p-4" style={{ borderColor: "var(--border)" }}>
              <div className="relative">
                <Icon name="search" size={14} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--muted)" }} />
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder={tx("Cari peraturan, pasal, kata kunci...", "Search regulations, articles, keywords...")}
                  className="input pl-9"
                  aria-label={tx("Cari dokumen", "Search documents")}
                />
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <select className="select" value={instrumentType} onChange={(event) => setInstrumentType(event.target.value)} aria-label={tx("Filter tipe", "Filter type")}>
                  <option value="">{tx("Semua tipe", "All types")}</option>
                  {filters.types.map((type) => <option key={type} value={type}>{type}</option>)}
                </select>
                <select className="select" value={year} onChange={(event) => setYear(event.target.value)} aria-label={tx("Filter tahun", "Filter year")}>
                  <option value="">{tx("Semua tahun", "All years")}</option>
                  {filters.years.map((value) => <option key={value} value={value}>{value}</option>)}
                </select>
                <select className="select" value={status} onChange={(event) => setStatus(event.target.value)} aria-label={tx("Filter status", "Filter status")}>
                  <option value="">{tx("Semua status", "All statuses")}</option>
                  {filters.statuses.map((value) => <option key={value} value={value}>{titleCase(value)}</option>)}
                </select>
                <select className="select" value={authority} onChange={(event) => setAuthority(event.target.value)} aria-label={tx("Filter otoritas", "Filter authority")}>
                  <option value="">{tx("Semua otoritas", "All authorities")}</option>
                  {filters.authorities.map((value) => <option key={value} value={value}>{titleCase(value)}</option>)}
                </select>
                <select className="select" value={institution} onChange={(event) => setInstitution(event.target.value)} aria-label={tx("Filter institusi penerbit", "Filter issuing institution")}>
                  <option value="">{tx("Semua institusi", "All institutions")}</option>
                  {(filters.institutions || []).map((value) => <option key={value} value={value}>{value}</option>)}
                </select>
              </div>
              {(search || instrumentType || year || status || authority || institution) && (
                <button
                  type="button"
                  className="btn btn-ghost btn-xs mt-2 w-full"
                  onClick={() => {
                    setSearch("");
                    setInstrumentType("");
                    setYear("");
                    setStatus("");
                    setAuthority("");
                    setInstitution("");
                  }}
                >
                  <Icon name="close" size={12} /> {tx("Bersihkan filter", "Clear filters")}
                </button>
              )}
            </div>
            <div className="max-h-[calc(100dvh-240px)] overflow-y-auto scroll-thin p-2">
              {instrumentsQuery.isLoading && <LoadingBlock lines={5} className="p-3" />}
              {instrumentsQuery.error && <ErrorState error={instrumentsQuery.error} onRetry={instrumentsQuery.reload} compact />}
              {!instrumentsQuery.isLoading && filteredInstruments.length === 0 && (
                <EmptyState icon="documents" title={tx("Tidak ada instrumen", "No instruments")} description={tx("Ubah filter atau impor dokumen melalui Sumber Data.", "Adjust filters or import documents via Data Sources.")} />
              )}
              {filteredInstruments.map((item) => (
                <button
                  key={item.instrument_id}
                  type="button"
                  onClick={() => {
                    setSelectedInstrument(item.instrument_id);
                    setSelectedNode(null);
                  }}
                  className="mb-1 w-full rounded-xl border p-2.5 text-left transition"
                  style={{
                    borderColor: selectedInstrument === item.instrument_id ? "color-mix(in srgb, var(--accent) 35%, transparent)" : "transparent",
                    background: selectedInstrument === item.instrument_id ? "var(--accent-soft)" : "transparent",
                  }}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-[11px] font-semibold line-clamp-2" style={{ color: "var(--ink)" }}>{item.title}</div>
                      <div className="mt-0.5 text-[9px]" style={{ color: "var(--muted)" }}>
                        {item.type} {item.number}/{item.year} · {item.article_count} {tx("pasal", "articles")}
                        {item.issuing_institution ? ` · ${item.issuing_institution}` : ""}
                      </div>
                    </div>
                    <Badge tone={toneForStatus(item.status)}>{item.status}</Badge>
                  </div>
                  <div className="mt-1.5 flex items-center gap-1.5">
                    <span className="chip text-[8px]">{sourceKindLabel(item.data_origin)}</span>
                    <span className="text-[8px]" style={{ color: "var(--muted)" }}>{item.chapter_count} {tx("bab", "chapters")}</span>
                  </div>
                </button>
              ))}
            </div>
          </Card>

          <Card padded={false} className="min-h-[420px] overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3" style={{ borderColor: "var(--border)" }}>
              <div>
                <div className="text-xs font-bold" style={{ color: "var(--ink)" }}>
                  {activeInstrument?.title || (search ? tx(`Hasil pencarian “${search}”`, `Search results for “${search}”`) : tx("Pilih instrumen", "Select an instrument"))}
                </div>
                <div className="text-[10px]" style={{ color: "var(--muted)" }}>
                  {activeInstrument ? `${activeInstrument.type} ${activeInstrument.number}/${activeInstrument.year} · ${activeInstrument.status}` : `${documents.length} ${tx("ketentuan cocok", "matching provisions")}`}
                </div>
              </div>
              {activeInstrument && (
                <Badge tone={activeInstrument.data_origin === "verified" ? "success" : "neutral"}>
                  {sourceKindLabel(activeInstrument.data_origin)}
                </Badge>
              )}
            </div>
            <div className="max-h-[calc(100dvh-220px)] overflow-y-auto scroll-thin p-3">
              {documentsQuery.isLoading && <LoadingBlock lines={8} />}
              {documentsQuery.error && <ErrorState error={documentsQuery.error} onRetry={documentsQuery.reload} />}

              {selectedInstrument && hierarchyQuery.isLoading && <LoadingBlock lines={6} className="p-3" />}
              {selectedInstrument && hierarchyQuery.error && <ErrorState error={hierarchyQuery.error} onRetry={hierarchyQuery.reload} compact />}

              {selectedInstrument && hierarchy && !search && (
                <div className="space-y-3">
                  {tree.map((chapter) => (
                    <div key={chapter.chapter}>
                      <div className="mb-1 flex items-center gap-2 px-1">
                        <Icon name="book" size={13} style={{ color: "var(--accent)" }} />
                        <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--ink)" }}>{chapter.chapter || tx("Tanpa Bab", "No Chapter")}</div>
                      </div>
                      <div className="space-y-1 pl-2">
                        {chapter.articles.map((article) => (
                          <details key={article.article} className="rounded-lg border" style={{ borderColor: "var(--border)" }}>
                            <summary className="cursor-pointer list-none px-2.5 py-2 text-[11px] font-semibold" style={{ color: "var(--ink-soft)" }}>
                              {article.article} <span className="font-normal" style={{ color: "var(--muted)" }}>· {article.paragraphs.length} {tx("bagian", "items")}</span>
                            </summary>
                            <div className="border-t p-1.5" style={{ borderColor: "var(--border)" }}>
                              {article.paragraphs.map((paragraph) => (
                                <TreeNode
                                  key={paragraph.id}
                                  label={[paragraph.article, paragraph.paragraph, paragraph.subparagraph].filter(Boolean).join(" ")}
                                  active={selectedNode?.node?.id === paragraph.id}
                                  onClick={() => openNode(paragraph.id)}
                                  icon="fileText"
                                />
                              ))}
                            </div>
                          </details>
                        ))}
                      </div>
                    </div>
                  ))}
                  {tree.length === 0 && <EmptyState icon="documents" title={tx("Hierarki tidak tersedia", "Hierarchy unavailable")} description={tx("Instrumen ini tidak memiliki bab/pasal terstruktur.", "This instrument has no structured chapters/articles.")} />}
                </div>
              )}

              {(!selectedInstrument || search) && (
                <div className="space-y-1.5">
                  {hasEmpty && <EmptyState icon="search" title={tx("Tidak ada ketentuan cocok", "No matching provisions")} description={tx("Coba kata kunci lain atau longgarkan filter.", "Try another keyword or broaden the filters.")} />}
                  {documents.map((document) => (
                    <button
                      key={document.id}
                      type="button"
                      onClick={() => openNode(document.id)}
                      className="w-full rounded-lg border p-2.5 text-left transition hover:shadow-sm"
                      style={{
                        borderColor: selectedNode?.node?.id === document.id ? "color-mix(in srgb, var(--accent) 40%, transparent)" : "var(--border)",
                        background: selectedNode?.node?.id === document.id ? "var(--accent-soft)" : "var(--surface)",
                      }}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="text-[11px] font-semibold line-clamp-2" style={{ color: "var(--ink)" }}>{document.instrument_title}</div>
                        <Badge tone={toneForStatus(document.status)}>{document.status}</Badge>
                      </div>
                      <div className="mt-1 text-[10px] font-mono" style={{ color: "var(--accent)" }}>{document.article} {document.paragraph}</div>
                      <p className="mt-1 line-clamp-2 text-[10px] leading-relaxed" style={{ color: "var(--muted)" }}>{document.text}</p>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </Card>

          <Card padded={false} className="overflow-hidden">
            <div className="border-b px-4 py-3" style={{ borderColor: "var(--border)" }}>
              <div className="text-xs font-bold" style={{ color: "var(--ink)" }}>{tx("Detail ketentuan", "Provision detail")}</div>
              <div className="text-[10px]" style={{ color: "var(--muted)" }}>
                {tx("Teks asli, provenance, versi, dan hubungan antarperaturan", "Original text, provenance, versions, and cross-regulation links")}
              </div>
            </div>
            <div className="max-h-[calc(100dvh-220px)] overflow-y-auto scroll-thin p-4">
              {!selectedNode && (
                <EmptyState
                  icon="fileText"
                  title={tx("Pilih pasal", "Select an article")}
                  description={tx("Detail pasal menampilkan seluruh ayat, sumber resmi, status temporal, riwayat versi, dan peraturan terkait.", "Article details show all paragraphs, official source, temporal status, version history, and related regulations.")}
                />
              )}
              {selectedNode && (
                <div className="space-y-4 animate-fade-up">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={toneForStatus(selectedNode.node?.status)}>{selectedNode.node?.status}</Badge>
                      <Badge tone={selectedNode.node?.data_origin === "verified" ? "success" : "neutral"}>
                        {sourceKindLabel(selectedNode.node?.data_origin)}
                      </Badge>
                      <Badge tone="info">{selectedNode.node?.instrument_type}</Badge>
                    </div>
                    <h2 className="mt-2 text-sm font-bold leading-snug" style={{ color: "var(--ink)" }}>{selectedNode.node?.instrument_title}</h2>
                    <div className="mt-1 text-[11px] font-mono" style={{ color: "var(--accent)" }}>{selectedNode.node?.citation}</div>
                  </div>

                  <div className="rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
                    <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{tx("Teks hukum", "Statutory text")}</div>
                    <p className="mt-1.5 whitespace-pre-wrap text-xs leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                      {selectedNode.node?.text}
                    </p>
                  </div>

                  <DataList
                    items={[
                      [tx("Instrumen", "Instrument"), `${selectedNode.node?.instrument_type} ${selectedNode.node?.number}/${selectedNode.node?.year}`],
                      [tx("Bab", "Chapter"), selectedNode.node?.chapter],
                      [tx("Pasal", "Article"), selectedNode.node?.article],
                      [tx("Ayat / huruf", "Paragraph / item"), [selectedNode.node?.paragraph, selectedNode.node?.subparagraph].filter(Boolean).join(" ")],
                      [tx("Berlaku sejak", "Effective from"), selectedNode.node?.effective_from],
                      [tx("Berakhir", "Effective until"), selectedNode.node?.effective_until],
                      [tx("Otoritas sumber", "Source authority"), selectedNode.source_provenance?.authority],
                      [tx("Versi parser", "Parser origin"), selectedNode.source_provenance?.data_origin],
                    ]}
                  />

                  {selectedNode.paragraphs?.length > 1 && (
                    <div>
                      <SectionHeading title={tx("Konteks pasal", "Article context")} description={tx("Ayat-ayat dalam pasal yang sama, bukan seluruh instrumen.", "Paragraphs within the same article, not the entire instrument.")} />
                      <div className="space-y-1.5">
                        {selectedNode.paragraphs.map((paragraph) => (
                          <button
                            key={paragraph.id}
                            type="button"
                            onClick={() => openNode(paragraph.id)}
                            className="w-full rounded-lg border p-2.5 text-left text-[10px] leading-relaxed transition hover:bg-[var(--surface-muted)]"
                            style={{ borderColor: "var(--border)", color: "var(--ink-soft)" }}
                          >
                            <span className="font-semibold" style={{ color: "var(--accent)" }}>{paragraph.paragraph || paragraph.article}</span>{" "}
                            {paragraph.text}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  <div>
                    <SectionHeading title={tx("Status dan perubahan", "Status and amendments")} icon="history" />
                    {selectedNode.graph?.warnings?.length > 0 ? (
                      <ul className="space-y-1">
                        {selectedNode.graph.warnings.map((warning, index) => (
                          <li key={index} className="flex items-start gap-1.5 text-[10px] leading-relaxed" style={{ color: "var(--warning)" }}>
                            <Icon name="alert" size={11} className="mt-0.5 shrink-0" /> {warning}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-[10px]" style={{ color: "var(--muted)" }}>{tx("Tidak ada peringatan perubahan atau pencabutan terdeteksi.", "No amendment or repeal warnings detected.")}</p>
                    )}
                    {selectedNode.graph?.amendments?.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {selectedNode.graph.amendments.map((amendment) => (
                          <button key={amendment.id} type="button" className="chip" onClick={() => navigate("graph", { nodeId: amendment.id })}>
                            {amendment.label}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  {selectedNode.related_instruments?.length > 0 && (
                    <div>
                      <SectionHeading title={tx("Peraturan terkait", "Related instruments")} icon="link" />
                      <div className="flex flex-wrap gap-1.5">
                        {selectedNode.related_instruments.map((instrument) => (
                          <button
                            key={instrument}
                            type="button"
                            className="chip hover:opacity-80"
                            onClick={() => setSelectedInstrument(instrument)}
                          >
                            {instrument}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {selectedNode.versions?.length > 0 && (
                    <div>
                      <SectionHeading title={tx("Versi historis", "Historical versions")} description={tx("Teks lama tidak pernah ditimpa.", "Previous text is never overwritten.")} icon="layers" />
                      <div className="space-y-1.5">
                        {selectedNode.versions.map((version, index) => (
                          <div key={index} className="rounded-lg border p-2 text-[10px]" style={{ borderColor: "var(--border)", color: "var(--muted)" }}>
                            {version.effective_from || tx("tanggal tidak tercatat", "date unrecorded")} · {version.status}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2 border-t pt-3" style={{ borderColor: "var(--border)" }}>
                    {selectedNode.node?.source_url && (
                      <a href={selectedNode.node.source_url} target="_blank" rel="noopener noreferrer" className="btn btn-secondary btn-xs">
                        <Icon name="external" size={12} /> {tx("Sumber resmi", "Official source")}
                      </a>
                    )}
                    <button type="button" className="btn btn-ghost btn-xs" onClick={() => navigate("research", { initialQuery: tx(`Analisis ${selectedNode.node?.citation}`, `Analyze ${selectedNode.node?.citation}`) })}>
                      <Icon name="research" size={12} /> {tx("Riset ketentuan ini", "Research this provision")}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </Card>
        </div>
      ) : (
        <div className="space-y-4">
          <Card>
            <SectionHeading
              title={tx("Bandingkan versi peraturan", "Compare regulation versions")}
              description={tx("Pilih dua instrumen (misalnya UU lama dan UU perubahan) untuk melihat ketentuan ditambahkan, diubah, dan dihapus.", "Select two instruments (e.g., original law and amending law) to see added, modified, and removed provisions.")}
              icon="layers"
            />
            <div className="grid gap-3 md:grid-cols-[1fr_1fr_auto]">
              <div>
                <label className="label" htmlFor="compare-left">{tx("Versi kiri", "Left version")}</label>
                <select id="compare-left" className="select" value={compareLeft} onChange={(event) => setCompareLeft(event.target.value)}>
                  <option value="">{tx("Pilih instrumen...", "Select instrument...")}</option>
                  {instruments.map((item) => (
                    <option key={item.instrument_id} value={item.instrument_id}>
                      {item.title} ({item.type} {item.number}/{item.year})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="compare-right">{tx("Versi kanan", "Right version")}</label>
                <select id="compare-right" className="select" value={compareRight} onChange={(event) => setCompareRight(event.target.value)}>
                  <option value="">{tx("Pilih instrumen...", "Select instrument...")}</option>
                  {instruments.map((item) => (
                    <option key={item.instrument_id} value={item.instrument_id}>
                      {item.title} ({item.type} {item.number}/{item.year})
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end">
                <button type="button" className="btn btn-primary w-full md:w-auto" onClick={runComparison} disabled={isComparing || !compareLeft || !compareRight}>
                  {isComparing ? <Icon name="refresh" size={14} className="animate-spin" /> : <Icon name="layers" size={14} />}
                  {tx("Bandingkan", "Compare")}
                </button>
              </div>
            </div>
            {compareError && <div className="mt-3"><ErrorState error={compareError} compact /></div>}
          </Card>

          {comparison && (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                {[
                  [tx("Ditambahkan", "Added"), comparison.summary?.added, "var(--success)"],
                  [tx("Diubah", "Modified"), comparison.summary?.modified, "var(--warning)"],
                  [tx("Dihapus", "Removed"), comparison.summary?.removed, "var(--danger)"],
                  [tx("Tidak berubah", "Unchanged"), comparison.summary?.unchanged, "var(--muted)"],
                ].map(([label, value, color]) => (
                  <div key={label} className="card p-4">
                    <div className="text-[10px] font-bold uppercase tracking-wide" style={{ color: "var(--muted)" }}>{label}</div>
                    <div className="metric-value mt-1" style={{ color }}>{value ?? 0}</div>
                  </div>
                ))}
              </div>

              {[[tx("Ditambahkan", "Added"), comparison.added, "success"], [tx("Diubah", "Modified"), comparison.modified, "warning"], [tx("Dihapus", "Removed"), comparison.removed, "danger"]].map(([label, entries, tone]) => (
                <Card key={label}>
                  <SectionHeading title={label} description={`${entries?.length || 0} ${tx("ketentuan", "provisions")}`} />
                  {entries?.length === 0 ? (
                    <EmptyState icon="check" title={tx(`Tidak ada ketentuan ${label.toLowerCase()}`, `No ${label.toLowerCase()} provisions`)} />
                  ) : (
                    <div className="space-y-2">
                      {entries.map((entry, index) => {
                        const node = entry.left || entry.right || entry;
                        return (
                          <div key={index} className="rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
                            <div className="flex flex-wrap items-center gap-2">
                              <Badge tone={tone}>{label}</Badge>
                              <span className="text-[11px] font-semibold" style={{ color: "var(--ink)" }}>{node.article} {node.paragraph}</span>
                              <span className="text-[10px]" style={{ color: "var(--muted)" }}>{node.instrument_title}</span>
                            </div>
                            <p className="mt-1.5 text-[11px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>{node.text}</p>
                            {entry.left && entry.right && (
                              <div className="mt-1 flex flex-wrap gap-x-3 text-[9px]" style={{ color: "var(--muted)" }}>
                                <span>{tx("Kiri: berlaku", "Left: effective")} {entry.left.effective_from || "—"} – {entry.left.effective_until || "—"} ({entry.left.status})</span>
                                <span>{tx("Kanan: berlaku", "Right: effective")} {entry.right.effective_from || "—"} – {entry.right.effective_until || "—"} ({entry.right.status})</span>
                              </div>
                            )}
                            {entry.diff && (
                              <pre className="mt-2 max-h-36 overflow-auto whitespace-pre-wrap rounded-lg border p-2 text-[9px] leading-relaxed" style={{ borderColor: "var(--border)", color: "var(--muted)", background: "var(--surface)" }}>
                                {entry.diff.join("\n")}
                              </pre>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </Card>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}
