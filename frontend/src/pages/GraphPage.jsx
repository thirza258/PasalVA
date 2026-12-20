import { useEffect, useMemo, useRef, useState } from "react";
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
  StatusDot,
} from "../components/ui/Primitives";
import { useAsyncData } from "../hooks/useAsyncData";
import { getGraphNodeDetail, getGraphPath, getLegalKnowledgeGraph, validateLegalGraph } from "../lib/api";
import { sourceKindLabel, titleCase, toneForStatus, truncate } from "../lib/format";

const TYPE_COLORS = {
  regulation: "var(--accent)",
  article: "var(--info)",
  court_decision: "var(--warning)",
  legal_concept: "#8b5cf6",
};

const RELATIONS = [
  "AMENDS",
  "REPEALS",
  "IMPLEMENTS",
  "INTERPRETS",
  "REFERENCES",
  "SUPERSEDES",
  "RELATED_TO",
];

function buildLayout(nodes) {
  const groups = {
    regulation: [],
    article: [],
    court_decision: [],
    legal_concept: [],
  };
  nodes.forEach((node) => {
    (groups[node.type] || groups.legal_concept).push(node);
  });
  const positions = {};
  const columns = [
    ["regulation", 150],
    ["article", 500],
    ["court_decision", 830],
    ["legal_concept", 1080],
  ];
  columns.forEach(([type, x]) => {
    const list = groups[type] || [];
    list.sort((a, b) => String(a.label).localeCompare(String(b.label)));
    list.forEach((node, index) => {
      const spacing = list.length > 1 ? 620 / (list.length - 1) : 0;
      positions[node.id] = {
        x,
        y: list.length > 1 ? 90 + index * spacing : 380,
        node,
      };
    });
  });
  return positions;
}

export default function GraphPage({ navigate, initialParams = {} }) {
  const { tx } = useI18n();
  const { data, error, isLoading, reload } = useAsyncData(() => getLegalKnowledgeGraph());
  const [validation, setValidation] = useState(null);
  const [search, setSearch] = useState("");
  const [relationFilter, setRelationFilter] = useState("");
  const [domainFilter, setDomainFilter] = useState("");
  const [nodeTypeFilter, setNodeTypeFilter] = useState("");
  const [regulationFilter, setRegulationFilter] = useState("");
  const [selectedId, setSelectedId] = useState(initialParams.nodeId || null);
  const [nodeDetail, setNodeDetail] = useState(null);
  const [detailError, setDetailError] = useState(null);
  const [selectedEdge, setSelectedEdge] = useState(null);
  const [pathSource, setPathSource] = useState("");
  const [pathTarget, setPathTarget] = useState("");
  const [path, setPath] = useState(null);
  const [pathError, setPathError] = useState(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const dragRef = useRef(null);
  const svgRef = useRef(null);

  const typeLabels = {
    regulation: tx("Peraturan", "Regulation"),
    article: tx("Pasal", "Article"),
    court_decision: tx("Putusan", "Ruling"),
    legal_concept: tx("Konsep", "Concept"),
  };

  const nodes = useMemo(() => data?.nodes || [], [data]);
  const edges = useMemo(() => data?.edges || [], [data]);
  const domains = useMemo(
    () => [...new Set(nodes.map((node) => node.properties?.domain).filter(Boolean))].sort(),
    [nodes],
  );
  const regulationTypes = useMemo(
    () =>
      [
        ...new Set(
          nodes
            .map((node) => node.properties?.regulation_type)
            .filter(Boolean),
        ),
      ].sort(),
    [nodes],
  );
  const layout = useMemo(() => buildLayout(nodes), [nodes]);

  useEffect(() => {
    validateLegalGraph().then(setValidation).catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedId) return undefined;
    const controller = new AbortController();
    getGraphNodeDetail(selectedId, { signal: controller.signal })
      .then(setNodeDetail)
      .catch((err) => {
        if (err.name !== "AbortError") setDetailError(err);
      });
    return () => controller.abort();
  }, [selectedId]);

  const visibleNodeIds = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const direct = nodes.filter((node) => {
      if (nodeTypeFilter && node.type !== nodeTypeFilter) return false;
      if (regulationFilter && node.properties?.regulation_type !== regulationFilter) return false;
      if (domainFilter && node.properties?.domain !== domainFilter) return false;
      if (needle) {
        const haystack = `${node.id} ${node.label} ${node.title}`.toLowerCase();
        if (!haystack.includes(needle)) return false;
      }
      return true;
    });
    if (!needle && !nodeTypeFilter && !domainFilter && !regulationFilter) {
      return new Set(nodes.map((node) => node.id));
    }
    const ids = new Set(direct.map((node) => node.id));
    // Include one-hop neighbours so the filtered graph is not fragmented.
    edges.forEach((edge) => {
      if (ids.has(edge.source)) ids.add(edge.target);
      if (ids.has(edge.target)) ids.add(edge.source);
    });
    return ids;
  }, [nodes, edges, search, domainFilter, nodeTypeFilter, regulationFilter]);

  const visibleEdges = useMemo(
    () =>
      edges.filter(
        (edge) =>
          visibleNodeIds.has(edge.source) &&
          visibleNodeIds.has(edge.target) &&
          (!relationFilter || edge.relation === relationFilter),
      ),
    [edges, visibleNodeIds, relationFilter],
  );

  const pathEdgeKeys = useMemo(() => {
    if (!path) return new Set();
    return new Set(path.edges.map((edge) => `${edge.source}|${edge.target}|${edge.relation}`));
  }, [path]);
  const pathNodeIds = useMemo(() => new Set((path?.nodes || []).map((node) => node.id)), [path]);

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handleWheel = (event) => {
    event.preventDefault();
    setZoom((current) => Math.min(2.4, Math.max(0.45, current + (event.deltaY > 0 ? -0.08 : 0.08))));
  };

  const handlePointerDown = (event) => {
    if (event.button !== 0) return;
    dragRef.current = { x: event.clientX, y: event.clientY, panX: pan.x, panY: pan.y, moved: false };
    setIsDragging(true);
    svgRef.current?.setPointerCapture?.(event.pointerId);
  };

  const handlePointerMove = (event) => {
    const drag = dragRef.current;
    if (!drag) return;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 2) drag.moved = true;
    setPan({ x: drag.panX + dx, y: drag.panY + dy });
  };

  const handlePointerUp = (event) => {
    if (dragRef.current?.moved) {
      // Suppress the click that follows a drag.
      const suppress = (clickEvent) => clickEvent.stopPropagation();
      svgRef.current?.addEventListener("click", suppress, { once: true, capture: true });
    }
    dragRef.current = null;
    setIsDragging(false);
    if (svgRef.current?.hasPointerCapture?.(event.pointerId)) {
      svgRef.current.releasePointerCapture(event.pointerId);
    }
  };

  const runPath = async () => {
    if (!pathSource || !pathTarget || pathSource === pathTarget) {
      setPathError(new Error(tx("Pilih dua node yang berbeda.", "Select two different nodes.")));
      return;
    }
    setPathError(null);
    try {
      const result = await getGraphPath(pathSource, pathTarget);
      setPath(result);
      setSelectedEdge(null);
    } catch (err) {
      setPath(null);
      setPathError(err);
    }
  };

  const openNode = (id) => {
    setDetailError(null);
    setSelectedId(id);
    setSelectedEdge(null);
    setPath(null);
  };

  if (isLoading) {
    return (
      <div>
        <PageHeader eyebrow="Knowledge Graph" title={tx("Graf Pengetahuan Hukum", "Legal Knowledge Graph")} description={tx("Memuat node dan relasi...", "Loading nodes and relations...")} />
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div className="skeleton h-[560px] rounded-2xl" />
          <LoadingBlock lines={10} />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div>
        <PageHeader eyebrow="Knowledge Graph" title={tx("Graf Pengetahuan Hukum", "Legal Knowledge Graph")} />
        <ErrorState error={error} onRetry={reload} />
      </div>
    );
  }

  if (!data || nodes.length === 0) {
    return (
      <div>
        <PageHeader eyebrow="Knowledge Graph" title={tx("Graf Pengetahuan Hukum", "Legal Knowledge Graph")} />
        <Card><EmptyState icon="graph" title={tx("Graf belum memiliki data", "Graph has no data yet")} description={tx("Impor peraturan atau sinkronkan graf dari pipeline ingesti.", "Import regulations or sync the graph from the ingestion pipeline.")} /></Card>
      </div>
    );
  }

  return (
    <div className="animate-fade-up">
      <PageHeader
        eyebrow="Knowledge Graph"
        title={tx("Graf Pengetahuan Hukum", "Legal Knowledge Graph")}
        description={tx(
          "Relasi amendemen, pencabutan, implementasi, interpretasi, dan referensi dengan provenans yang dapat diperiksa.",
          "Amendment, repeal, implementation, interpretation, and reference edges with inspectable provenance.",
        )}
        actions={
          <>
            <button type="button" className="btn btn-secondary btn-xs" onClick={resetView}>
              <Icon name="refresh" size={13} /> {tx("Reset tampilan", "Reset view")}
            </button>
            <button type="button" className="btn btn-secondary btn-xs" onClick={reload}>
              <Icon name="activity" size={13} /> {tx("Segarkan data", "Refresh data")}
            </button>
          </>
        }
      />

      {data.demonstration_data && (
        <div className="mb-4 flex items-start gap-2.5 rounded-xl border p-3.5" style={{ borderColor: "color-mix(in srgb, var(--warning) 30%, transparent)", background: "var(--warning-soft)" }}>
          <Icon name="alert" size={16} style={{ color: "var(--warning)" }} className="mt-0.5 shrink-0" />
          <div>
            <div className="text-[11px] font-bold" style={{ color: "var(--warning)" }}>{tx("Graf memuat data demonstrasi", "Graph contains demonstration data")}</div>
            <p className="mt-0.5 text-[10px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
              {tx(
                "Node bergaris putus-putus berasal dari seed demonstrasi, bukan hasil ingesti resmi. Edge dengan status verified hanya berasal dari provenans resmi.",
                "Dashed nodes come from demonstration seed data, not official ingestion. Edges marked verified come strictly from official provenance.",
              )}
            </p>
          </div>
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_390px]">
        <div className="min-w-0 space-y-3">
          <Card padded={false} className="overflow-hidden">
            <div className="flex flex-wrap items-center gap-2 border-b p-3" style={{ borderColor: "var(--border)" }}>
              <div className="relative min-w-[180px] flex-1">
                <Icon name="search" size={14} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--muted)" }} />
                <input
                  className="input pl-9"
                  placeholder={tx("Cari node: UU, pasal, putusan...", "Search nodes: law, article, ruling...")}
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  aria-label={tx("Cari node graf", "Search graph nodes")}
                />
              </div>
              <select className="select w-auto min-w-[140px]" value={relationFilter} onChange={(event) => setRelationFilter(event.target.value)} aria-label={tx("Filter relasi", "Filter relation")}>
                <option value="">{tx("Semua relasi", "All relations")}</option>
                {RELATIONS.map((relation) => <option key={relation} value={relation}>{relation}</option>)}
              </select>
              <select className="select w-auto min-w-[130px]" value={nodeTypeFilter} onChange={(event) => setNodeTypeFilter(event.target.value)} aria-label={tx("Filter jenis node", "Filter node type")}>
                <option value="">{tx("Semua node", "All nodes")}</option>
                {Object.entries(typeLabels).map(([type, label]) => <option key={type} value={type}>{label}</option>)}
              </select>
              <select className="select w-auto min-w-[130px]" value={regulationFilter} onChange={(event) => setRegulationFilter(event.target.value)} aria-label={tx("Filter jenis regulasi", "Filter regulation type")}>
                <option value="">{tx("Semua regulasi", "All regulations")}</option>
                {regulationTypes.map((type) => <option key={type} value={type}>{type}</option>)}
              </select>
              <select className="select w-auto min-w-[130px]" value={domainFilter} onChange={(event) => setDomainFilter(event.target.value)} aria-label={tx("Filter domain", "Filter domain")}>
                <option value="">{tx("Semua domain", "All domains")}</option>
                {domains.map((domain) => <option key={domain} value={domain}>{titleCase(domain)}</option>)}
              </select>
            </div>

            <div className="relative graph-canvas" style={{ height: "min(64vh, 620px)" }}>
              <svg
                ref={svgRef}
                viewBox="0 0 1200 800"
                width="100%"
                height="100%"
                role="img"
                aria-label={tx("Visualisasi graf pengetahuan hukum interaktif", "Interactive legal knowledge graph visualization")}
                onWheel={handleWheel}
                onPointerDown={handlePointerDown}
                onPointerMove={handlePointerMove}
                onPointerUp={handlePointerUp}
                onPointerLeave={handlePointerUp}
                style={{ touchAction: "none", cursor: isDragging ? "grabbing" : "grab" }}
              >
                <defs>
                  <marker id="arrow" viewBox="0 0 10 10" refX="24" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                    <path d="M 0 0 L 10 5 L 0 10 z" fill="var(--border-strong)" />
                  </marker>
                  <marker id="arrow-active" viewBox="0 0 10 10" refX="24" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                    <path d="M 0 0 L 10 5 L 0 10 z" fill="var(--accent)" />
                  </marker>
                </defs>
                <g transform={`translate(${pan.x} ${pan.y}) scale(${zoom})`}>
                  {visibleEdges.map((edge, edgeIndex) => {
                    const source = layout[edge.source];
                    const target = layout[edge.target];
                    if (!source || !target) return null;
                    const key = `${edge.source}|${edge.target}|${edge.relation}`;
                    const active = pathEdgeKeys.has(key);
                    return (
                      <g key={`${key}-${edgeIndex}`} className="graph-edge">
                        <line
                          x1={source.x}
                          y1={source.y}
                          x2={target.x}
                          y2={target.y}
                          stroke={active ? "var(--accent)" : "var(--border-strong)"}
                          strokeWidth={active ? 2.5 : 1.1}
                          strokeDasharray={edge.verification_status === "verified" ? undefined : "4 4"}
                          markerEnd={active ? "url(#arrow-active)" : "url(#arrow)"}
                          opacity={active ? 1 : 0.58}
                        />
                        <line
                          x1={source.x}
                          y1={source.y}
                          x2={target.x}
                          y2={target.y}
                          stroke="transparent"
                          strokeWidth={12}
                          style={{ cursor: "pointer" }}
                          onClick={(event) => {
                            event.stopPropagation();
                            setSelectedEdge({ ...edge, source_node: source.node, target_node: target.node });
                            setSelectedId(null);
                          }}
                        >
                          <title>{edge.relation}: {edge.description}</title>
                        </line>
                        <text
                          x={(source.x + target.x) / 2}
                          y={(source.y + target.y) / 2 - 4}
                          textAnchor="middle"
                          fontSize="8"
                          fill="var(--muted)"
                          style={{ pointerEvents: "none" }}
                        >
                          {edge.relation}
                        </text>
                      </g>
                    );
                  })}

                  {nodes.filter((node) => visibleNodeIds.has(node.id)).map((node) => {
                    const position = layout[node.id];
                    if (!position) return null;
                    const isSelected = selectedId === node.id;
                    const isPath = pathNodeIds.has(node.id);
                    const color = TYPE_COLORS[node.type] || "var(--muted)";
                    const demo = node.properties?.data_origin !== "verified";
                    const radius = node.type === "regulation" ? 21 : node.type === "article" ? 16 : node.type === "court_decision" ? 18 : 13;
                    return (
                      <g
                        key={node.id}
                        transform={`translate(${position.x} ${position.y})`}
                        className="graph-node"
                        onClick={(event) => {
                          event.stopPropagation();
                          openNode(node.id);
                        }}
                      >
                        <circle
                          r={radius + (isSelected || isPath ? 5 : 0)}
                          fill={isSelected || isPath ? "color-mix(in srgb, var(--accent) 15%, transparent)" : "transparent"}
                        />
                        <circle
                          r={radius}
                          fill={`color-mix(in srgb, ${color} 16%, var(--surface))`}
                          stroke={isSelected ? "var(--accent)" : color}
                          strokeWidth={isSelected ? 2.6 : 1.5}
                          strokeDasharray={demo ? "3 3" : undefined}
                        />
                        <text textAnchor="middle" y={radius * 0.32} fontSize={radius * 0.75} fill={color} style={{ fontWeight: 700 }}>
                          {node.type === "court_decision" ? "§" : node.type === "legal_concept" ? "◆" : node.type === "article" ? "¶" : "L"}
                        </text>
                        <text
                          textAnchor="middle"
                          y={radius + 14}
                          fontSize="9.5"
                          fill={isSelected ? "var(--ink)" : "var(--ink-soft)"}
                          style={{ fontWeight: isSelected ? 700 : 500, pointerEvents: "none" }}
                        >
                          {truncate(node.label, 28)}
                        </text>
                        <title>{node.title || node.label}{demo ? tx(" · data demonstrasi", " · demonstration data") : tx(" · terverifikasi", " · verified")}</title>
                      </g>
                    );
                  })}
                </g>
              </svg>

              <div className="absolute left-3 top-3 flex flex-wrap gap-2 rounded-xl border px-2.5 py-2 text-[9px] backdrop-blur" style={{ borderColor: "var(--border)", background: "color-mix(in srgb, var(--surface) 88%, transparent)" }}>
                {Object.entries(typeLabels).map(([type, label]) => (
                  <span key={type} className="flex items-center gap-1" style={{ color: "var(--muted)" }}>
                    <span className="h-2 w-2 rounded-full" style={{ background: TYPE_COLORS[type] }} /> {label}
                  </span>
                ))}
              </div>
              <div className="absolute bottom-3 left-3 rounded-lg border px-2 py-1 text-[9px]" style={{ borderColor: "var(--border)", background: "color-mix(in srgb, var(--surface) 88%, transparent)", color: "var(--muted)" }}>
                {tx(`Zoom ${Math.round(zoom * 100)}% · seret untuk menggeser · gulir untuk zoom`, `Zoom ${Math.round(zoom * 100)}% · drag to pan · scroll to zoom`)}
              </div>
              <div className="absolute right-3 top-3 flex gap-1">
                <button type="button" className="btn btn-secondary btn-xs" onClick={() => setZoom((z) => Math.min(2.4, z + 0.15))} aria-label={tx("Perbesar", "Zoom in")}>+</button>
                <button type="button" className="btn btn-secondary btn-xs" onClick={() => setZoom((z) => Math.max(0.45, z - 0.15))} aria-label={tx("Perkecil", "Zoom out")}>−</button>
              </div>
            </div>
          </Card>

          <Card>
            <SectionHeading title={tx("Jalur relasi terpendek", "Shortest relation path")} description={tx("BFS deterministik atas edge primer; jalur disorot pada kanvas.", "Deterministic BFS over primary edges; path is highlighted on the canvas.")} icon="link" />
            <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
              <select className="select" value={pathSource} onChange={(event) => setPathSource(event.target.value)} aria-label={tx("Node awal", "Source node")}>
                <option value="">{tx("Node awal...", "Start node...")}</option>
                {nodes.map((node) => <option key={node.id} value={node.id}>{truncate(node.label, 48)}</option>)}
              </select>
              <select className="select" value={pathTarget} onChange={(event) => setPathTarget(event.target.value)} aria-label={tx("Node tujuan", "Target node")}>
                <option value="">{tx("Node tujuan...", "Target node...")}</option>
                {nodes.map((node) => <option key={node.id} value={node.id}>{truncate(node.label, 48)}</option>)}
              </select>
              <button type="button" className="btn btn-secondary" onClick={runPath}>
                <Icon name="graph" size={14} /> {tx("Cari jalur", "Find path")}
              </button>
            </div>
            {pathError && <div className="mt-2"><ErrorState error={pathError} compact /></div>}
            {path && (
              <div className="mt-3 rounded-xl border p-3" style={{ borderColor: "var(--border)", background: "var(--surface-muted)" }}>
                <div className="mb-2 flex items-center gap-2 text-[11px] font-semibold" style={{ color: "var(--ink)" }}>
                  <Badge tone="accent">{path.length} {tx("langkah", "steps")}</Badge>
                  {path.nodes.map((node, index) => (
                    <span key={node.id} className="flex items-center gap-1">
                      {index > 0 && <Icon name="arrowRight" size={12} style={{ color: "var(--muted)" }} />}
                      <button type="button" className="hover:underline" onClick={() => openNode(node.id)} style={{ color: "var(--ink-soft)" }}>{truncate(node.label, 24)}</button>
                    </span>
                  ))}
                </div>
                {path.edges.map((edge, index) => (
                  <div key={index} className="text-[10px]" style={{ color: "var(--muted)" }}>
                    {edge.relation} · {edge.verification_status}
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <aside className="space-y-3">
          <Card>
            <SectionHeading title={tx("Detail node", "Node detail")} description={tx("Pilih node pada kanvas atau dari daftar.", "Select a node on the canvas or from a list.")} icon="graph" />
            {!selectedId && !selectedEdge && (
              <EmptyState icon="graph" title={tx("Belum ada node dipilih", "No node selected")} description={tx("Klik node untuk melihat status, tetangga, rantai amendemen, dan bukti relasi.", "Click a node to view status, neighbors, amendment chain, and edge evidence.")} />
            )}
            {detailError && <ErrorState error={detailError} compact />}
            {selectedId && nodeDetail && (
              <div className="space-y-3 animate-fade-up">
                <div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge tone="info">{typeLabels[nodeDetail.node?.type] || nodeDetail.node?.type}</Badge>
                    <Badge tone={toneForStatus(nodeDetail.node?.status)}>{nodeDetail.node?.status}</Badge>
                    <Badge tone={nodeDetail.node?.properties?.data_origin === "verified" ? "success" : "warning"}>
                      {sourceKindLabel(nodeDetail.node?.properties?.data_origin)}
                    </Badge>
                  </div>
                  <h3 className="mt-2 text-sm font-bold" style={{ color: "var(--ink)" }}>{nodeDetail.node?.label}</h3>
                  <p className="mt-1 text-[11px] leading-relaxed" style={{ color: "var(--muted)" }}>{nodeDetail.node?.title}</p>
                </div>
                <DataList
                  items={[
                    ["ID", nodeDetail.node?.id],
                    [tx("Tahun", "Year"), nodeDetail.node?.year],
                    [tx("Nomor", "Number"), nodeDetail.node?.number],
                    [tx("Berlaku sejak", "Effective from"), nodeDetail.node?.effective_date],
                    ["Domain", nodeDetail.node?.properties?.domain],
                    [tx("Provenans", "Provenance"), nodeDetail.node?.properties?.provenance],
                  ]}
                />
                {nodeDetail.validity?.warnings?.length > 0 && (
                  <div className="space-y-1">
                    {nodeDetail.validity.warnings.map((warning, index) => (
                      <p key={index} className="text-[10px] leading-relaxed" style={{ color: "var(--warning)" }}>⚠ {warning}</p>
                    ))}
                  </div>
                )}
                {nodeDetail.amendment_chain?.chain?.length > 1 && (
                  <div>
                    <div className="label">{tx("Rantai amendemen", "Amendment chain")}</div>
                    <div className="space-y-1">
                      {nodeDetail.amendment_chain.chain.map((node, index) => (
                        <button key={node.id} type="button" className="flex w-full items-center gap-2 rounded-lg px-2 py-1 text-left text-[10px] hover:bg-[var(--surface-muted)]" onClick={() => openNode(node.id)}>
                          <span className="flex h-4 w-4 items-center justify-center rounded-full text-[8px] font-bold" style={{ background: "var(--accent-soft)", color: "var(--accent-ink)" }}>{index + 1}</span>
                          <span className="min-w-0 flex-1 truncate" style={{ color: "var(--ink-soft)" }}>{node.label}</span>
                          <Badge tone={toneForStatus(node.status)}>{node.status}</Badge>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                <div>
                  <div className="label">{tx("Relasi", "Relations")} ({nodeDetail.neighbors?.length || 0})</div>
                  <div className="max-h-56 space-y-1 overflow-y-auto scroll-thin pr-1">
                    {(nodeDetail.neighbors || []).map((neighbor, index) => (
                      <button
                        key={index}
                        type="button"
                        className="w-full rounded-lg border px-2 py-1.5 text-left text-[10px] transition hover:bg-[var(--surface-muted)]"
                        style={{ borderColor: "var(--border)" }}
                        onClick={() => setSelectedEdge({ ...neighbor.edge, source_node: nodeDetail.node, target_node: neighbor.node })}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold" style={{ color: "var(--ink-soft)" }}>{neighbor.edge.relation}</span>
                          <StatusDot status={neighbor.edge.verification_status === "verified" ? "ok" : "warning"} />
                        </div>
                        <div className="mt-0.5 truncate" style={{ color: "var(--muted)" }}>{neighbor.node.label}</div>
                      </button>
                    ))}
                  </div>
                </div>
                <div className="flex flex-wrap gap-1.5 border-t pt-3" style={{ borderColor: "var(--border)" }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    onClick={() => navigate("documents", { nodeId: nodeDetail.node?.id, query: nodeDetail.node?.label })}
                  >
                    <Icon name="documents" size={12} /> {tx("Buka dokumen", "Open document")}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-xs"
                    onClick={() => navigate("research", { initialQuery: tx(`Analisis hubungan hukum ${nodeDetail.node?.label}`, `Analyze legal relationships of ${nodeDetail.node?.label}`) })}
                  >
                    <Icon name="research" size={12} /> {tx("Riset hubungan", "Research relation")}
                  </button>
                </div>
              </div>
            )}
            {selectedEdge && (
              <div className="space-y-3 animate-fade-up">
                <div className="flex items-center gap-2">
                  <Badge tone={selectedEdge.verification_status === "verified" ? "success" : "warning"}>{selectedEdge.verification_status}</Badge>
                  <Badge tone="neutral">{selectedEdge.relation}</Badge>
                </div>
                <div className="text-[11px] leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                  {selectedEdge.source_node?.label} <span style={{ color: "var(--accent)" }}>→ {selectedEdge.relation} →</span> {selectedEdge.target_node?.label}
                </div>
                <p className="text-[11px] leading-relaxed" style={{ color: "var(--muted)" }}>{selectedEdge.description}</p>
                <DataList
                  items={[
                    [tx("Sumber asli", "Original source"), selectedEdge.original_source],
                    [tx("Kutipan pendukung", "Supporting excerpt"), selectedEdge.supporting_excerpt],
                    [tx("Tanggal berlaku", "Effective date"), selectedEdge.effective_date],
                    [tx("Metode ekstraksi", "Extraction method"), selectedEdge.extraction_method],
                    [tx("Status verifikasi", "Verification status"), selectedEdge.verification_status],
                    [tx("Asal data", "Data origin"), selectedEdge.data_origin],
                  ]}
                />
                <button type="button" className="btn btn-ghost btn-xs" onClick={() => setSelectedEdge(null)}>
                  <Icon name="chevronLeft" size={12} /> {tx("Kembali ke node", "Back to node")}
                </button>
              </div>
            )}
          </Card>

          {validation && (
            <Card>
              <SectionHeading title={tx("Konsistensi graf", "Graph consistency")} icon="shield" />
              <div className="flex items-center gap-2 text-[11px] font-semibold" style={{ color: validation.valid ? "var(--success)" : "var(--danger)" }}>
                <StatusDot status={validation.valid ? "ok" : "failed"} />
                {validation.valid ? tx("Lolos pemeriksaan", "Passed checks") : tx("Perlu perhatian", "Needs attention")}
              </div>
              <div className="mt-1.5 text-[10px]" style={{ color: "var(--muted)" }}>
                {validation.checked_nodes} node · {validation.checked_edges} edge · backend {validation.storage_backend}
              </div>
              {validation.errors?.length > 0 && (
                <details className="mt-2">
                  <summary className="cursor-pointer text-[10px] font-semibold" style={{ color: "var(--warning)" }}>
                    {validation.errors.length} {tx("temuan", "findings")}
                  </summary>
                  <ul className="mt-1 space-y-1">
                    {validation.errors.slice(0, 8).map((item, index) => (
                      <li key={index} className="text-[9px]" style={{ color: "var(--muted)" }}>
                        {item.type}{item.node ? ` · ${item.node}` : ""}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </Card>
          )}
        </aside>
      </div>
    </div>
  );
}
