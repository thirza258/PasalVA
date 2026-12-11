// Single place where the backend lives.
//
// Requests are relative by default and proxied to the backend by Vite in
// development and by nginx in production; set VITE_API_BASE_URL to point
// somewhere else.
const API_BASE = (import.meta.env?.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

const ADMIN_KEY_STORAGE = "pasalva.adminKey";

export const apiUrl = (path) => `${API_BASE}${path}`;

export function setAdminKey(value) {
  try {
    if (value) sessionStorage.setItem(ADMIN_KEY_STORAGE, value);
    else sessionStorage.removeItem(ADMIN_KEY_STORAGE);
  } catch {
    // Storage can be unavailable in private mode. The in-memory fallback is
    // deliberately not persisted.
  }
}

export function getAdminKey() {
  try {
    return sessionStorage.getItem(ADMIN_KEY_STORAGE) || "";
  } catch {
    return "";
  }
}

async function readError(response) {
  try {
    const body = await response.json();
    const detail = body?.error?.message || body?.detail;
    if (detail) return typeof detail === "string" ? detail : JSON.stringify(detail);
    return `Request failed (${response.status})`;
  } catch {
    return `Request failed (${response.status})`;
  }
}

async function request(path, { method = "GET", body, signal, headers = {}, admin = false } = {}) {
  const finalHeaders = { ...headers };
  let payload = body;
  if (body !== undefined && !(body instanceof FormData)) {
    finalHeaders["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (admin) {
    const key = getAdminKey();
    if (key) finalHeaders["X-Admin-Key"] = key;
  }
  const response = await fetch(apiUrl(path), {
    method,
    headers: finalHeaders,
    body: payload,
    signal,
  });
  if (!response.ok) {
    const error = new Error(await readError(response));
    error.status = response.status;
    throw error;
  }
  return response;
}

async function json(path, options) {
  const response = await request(path, options);
  return response.json();
}

function queryString(params = {}) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") return;
    if (Array.isArray(value)) value.forEach((v) => search.append(key, v));
    else search.append(key, String(value));
  });
  const text = search.toString();
  return text ? `?${text}` : "";
}

// --- Legacy chat / voice ---------------------------------------------------

export async function askQuestion(query, { signal } = {}) {
  return json("/chat/query", { method: "POST", body: { query }, signal });
}

export async function askByVoice(audioBlob, { signal } = {}) {
  const formData = new FormData();
  formData.append("audio", audioBlob, "recording.wav");
  return json("/chat/voice", { method: "POST", body: formData, signal });
}

export async function synthesizeSpeech(text, { signal } = {}) {
  const response = await request("/chat/tts", {
    method: "POST",
    body: { text },
    signal,
  });
  return response.blob();
}

// --- Research --------------------------------------------------------------

export async function analyzeLegalQuestion(
  query,
  {
    asOfDate,
    history,
    jurisdiction = "Indonesia",
    domains = [],
    depth = "standard",
    sourceRestrictions = [],
    signal,
  } = {},
) {
  return json("/legal/analyze", {
    method: "POST",
    signal,
    body: {
      query,
      as_of_date: asOfDate || null,
      history: history || null,
      jurisdiction,
      domains,
      depth,
      source_restrictions: sourceRestrictions,
    },
  });
}

export async function validateLegalQuery(query, { asOfDate, signal } = {}) {
  return json("/legal/query/validate", {
    method: "POST",
    body: { query, as_of_date: asOfDate || null },
    signal,
  });
}

export async function planLegalResearch(query, { asOfDate, depth, domains, signal } = {}) {
  return json("/legal/plan", {
    method: "POST",
    body: {
      query,
      as_of_date: asOfDate || null,
      depth: depth || "standard",
      domains: domains || [],
    },
    signal,
  });
}

// --- Documents -------------------------------------------------------------

export async function getHierarchicalDocuments(
  { q, instrumentType, year, status, authority, institution, limit = 1000, signal } = {},
) {
  return json(
    `/legal/documents${queryString({
      q,
      instrument_type: instrumentType,
      year,
      status,
      authority,
      institution,
      limit,
    })}`,
    { signal },
  );
}

export async function getInstruments({ signal } = {}) {
  return json("/legal/documents/instruments", { signal });
}

export async function getInstrumentHierarchy(instrumentId, { signal } = {}) {
  return json(`/legal/documents/hierarchy/${encodeURIComponent(instrumentId)}`, {
    signal,
  });
}

export async function getDocumentDetail(nodeId, { signal } = {}) {
  return json(`/legal/documents/${encodeURIComponent(nodeId)}`, { signal });
}

export async function compareDocuments(left, right, { signal } = {}) {
  return json(
    `/legal/documents/compare${queryString({ left, right })}`,
    { signal },
  );
}

// --- Knowledge graph -------------------------------------------------------

export async function getLegalKnowledgeGraph(
  { relations, regulationType, domain, includeInverse = false, signal } = {},
) {
  const relationValue = Array.isArray(relations) ? relations.join(",") : relations;
  return json(
    `/legal/graph${queryString({
      relations: relationValue,
      regulation_type: regulationType,
      domain,
      include_inverse: includeInverse,
    })}`,
    { signal },
  );
}

export async function getGraphNodeDetail(nodeId, { signal } = {}) {
  return json(`/legal/graph/nodes/${encodeURIComponent(nodeId)}`, { signal });
}

export async function getGraphPath(source, target, { signal } = {}) {
  return json(
    `/legal/graph/path${queryString({ source, target })}`,
    { signal },
  );
}

export async function validateLegalGraph({ signal } = {}) {
  return json("/legal/graph/validate", { signal });
}

// --- Compliance ------------------------------------------------------------

export async function checkCompliance(
  scenarioText,
  {
    contractClauses,
    targetDomains,
    mode = "scenario",
    asOfDate,
    signal,
  } = {},
) {
  return json("/legal/compliance", {
    method: "POST",
    signal,
    body: {
      scenario_text: scenarioText,
      contract_clauses: contractClauses || [],
      target_domains: targetDomains || [],
      mode,
      as_of_date: asOfDate || null,
    },
  });
}

// --- Benchmark -------------------------------------------------------------

export async function runLegalBenchmark(maxSamples = null, { signal, baselineRunId } = {}) {
  return json("/legal/benchmark/run", {
    method: "POST",
    body: { max_samples: maxSamples, baseline_run_id: baselineRunId || null },
    signal,
  });
}

export async function getBenchmarkHistory({ limit = 20, signal } = {}) {
  return json(`/legal/benchmark/history${queryString({ limit })}`, { signal });
}

export async function getBenchmarkRun(runId, { signal } = {}) {
  return json(`/legal/benchmark/${encodeURIComponent(runId)}`, { signal });
}

export async function compareBenchmarks(left, right, { signal } = {}) {
  return json(
    `/legal/benchmark/compare${queryString({ left, right })}`,
    { signal },
  );
}

// --- Platform --------------------------------------------------------------

export async function getPlatformOverview({ signal } = {}) {
  return json("/legal/overview", { signal });
}

export async function getDataSources({ signal } = {}) {
  return json("/legal/sources", { signal });
}

export async function getMonitoring({ signal } = {}) {
  return json("/legal/monitoring", { signal });
}

export async function getModels({ signal } = {}) {
  return json("/legal/models", { signal });
}

export async function getPipelineStages({ signal } = {}) {
  return json("/legal/pipeline/stages", { signal });
}

export async function getHealth({ signal } = {}) {
  return json("/health", { signal });
}

export async function getReadiness({ signal } = {}) {
  return json("/ready", { signal });
}

// --- History ---------------------------------------------------------------

export async function listHistory({ q, projectId, limit = 50, signal } = {}) {
  return json(
    `/history${queryString({ q, project_id: projectId, limit })}`,
    { signal },
  );
}

export async function getHistorySession(sessionId, { signal } = {}) {
  return json(`/history/${encodeURIComponent(sessionId)}`, { signal });
}

export async function updateHistorySession(
  sessionId,
  { title, notes, projectId },
  { signal } = {},
) {
  return json(`/history/${encodeURIComponent(sessionId)}`, {
    method: "PATCH",
    body: { title, notes, project_id: projectId },
    signal,
  });
}

export async function deleteHistorySession(sessionId, { signal } = {}) {
  return json(`/history/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
    signal,
  });
}

export async function createHistoryProject(name, { signal } = {}) {
  return json("/history/projects", { method: "POST", body: { name }, signal });
}

export async function compareHistorySessions(left, right, { signal } = {}) {
  return json(`/history/compare${queryString({ left, right })}`, { signal });
}

export async function exportHistorySession(sessionId, { signal } = {}) {
  const response = await request(`/history/${encodeURIComponent(sessionId)}/export`, {
    signal,
  });
  return response.text();
}

// --- Admin / ingestion -----------------------------------------------------

export async function getIngestionDashboard({ signal } = {}) {
  return json("/admin/ingestion/dashboard", { admin: true, signal });
}

export async function getIngestionSources({ signal } = {}) {
  return json("/admin/ingestion/sources", { admin: true, signal });
}

export async function ingestTextDocument(payload, { signal } = {}) {
  return json("/admin/ingestion/documents", {
    method: "POST",
    body: payload,
    admin: true,
    signal,
  });
}

export async function ingestUrlDocument(payload, { signal } = {}) {
  return json("/admin/ingestion/documents/from-url", {
    method: "POST",
    body: payload,
    admin: true,
    signal,
  });
}

export async function runFullReindex() {
  return json("/admin/ingestion/reindex", { method: "POST", admin: true });
}

export async function retryIngestionJob(jobId) {
  return json(`/admin/ingestion/jobs/${encodeURIComponent(jobId)}/retry`, {
    method: "POST",
    admin: true,
  });
}

export async function pauseIngestionJob(jobId) {
  return json(`/admin/ingestion/jobs/${encodeURIComponent(jobId)}/pause`, {
    method: "POST",
    admin: true,
  });
}

export async function resumeIngestionJob(jobId) {
  return json(`/admin/ingestion/jobs/${encodeURIComponent(jobId)}/resume`, {
    method: "POST",
    admin: true,
  });
}

export async function reprocessIngestionDocument(documentId) {
  return json(
    `/admin/ingestion/documents/${encodeURIComponent(documentId)}/reprocess`,
    { method: "POST", admin: true },
  );
}

export async function testModelConnectivity(role = "adjudicator") {
  return json("/admin/models/test", {
    method: "POST",
    body: { role },
    admin: true,
  });
}

export async function estimateModelCost(role, inputTokens, outputTokens) {
  return json("/admin/models/cost-estimate", {
    method: "POST",
    body: { role, input_tokens: inputTokens, output_tokens: outputTokens },
    admin: true,
  });
}