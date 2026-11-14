// Single place where the backend lives.
//
// Every hook used to hardcode `http://localhost:8000`, which meant the app
// could only ever run on one developer's machine — not in Docker, not behind
// nginx, not on any other host. Requests are relative by default and proxied
// to the backend by Vite in development and by nginx in production; set
// VITE_API_BASE_URL to point somewhere else.
const API_BASE = (import.meta.env?.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export const apiUrl = (path) => `${API_BASE}${path}`;

async function readError(response) {
  try {
    const body = await response.json();
    return body.detail || `Request failed (${response.status})`;
  } catch {
    return `Request failed (${response.status})`;
  }
}

/** POST a JSON query and return the answer payload. */
export async function askQuestion(query, { signal } = {}) {
  const response = await fetch(apiUrl("/chat/query"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
    signal,
  });

  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

/** POST recorded audio and return transcript + answer + spoken reply. */
export async function askByVoice(audioBlob, { signal } = {}) {
  const formData = new FormData();
  formData.append("audio", audioBlob, "recording.wav");

  const response = await fetch(apiUrl("/chat/voice"), {
    method: "POST",
    body: formData,
    signal,
  });

  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

/** POST text and return spoken audio as a Blob. */
export async function synthesizeSpeech(text, { signal } = {}) {
  const response = await fetch(apiUrl("/chat/tts"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
    signal,
  });

  if (!response.ok) throw new Error(await readError(response));
  return response.blob();
}

/** POST legal question for full multi-agent analysis. */
export async function analyzeLegalQuestion(query, { asOfDate, history, signal } = {}) {
  const response = await fetch(apiUrl("/legal/analyze"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, as_of_date: asOfDate, history }),
    signal,
  });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

/** POST legal question to get research plan and issue breakdown. */
export async function planLegalResearch(query, { signal } = {}) {
  const response = await fetch(apiUrl("/legal/plan"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
    signal,
  });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

/** GET legal knowledge graph nodes, edges, and statistics. */
export async function getLegalKnowledgeGraph({ signal } = {}) {
  const response = await fetch(apiUrl("/legal/graph"), { signal });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

/** GET hierarchical legal documents and provisions. */
export async function getHierarchicalDocuments({ signal } = {}) {
  const response = await fetch(apiUrl("/legal/documents"), { signal });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

/** POST case scenario or contract clause for compliance check. */
export async function checkCompliance(scenarioText, { signal } = {}) {
  const response = await fetch(apiUrl("/legal/compliance"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenario_text: scenarioText }),
    signal,
  });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

/** POST to run Indonesian Legal RAG Benchmark. */
export async function runLegalBenchmark(maxSamples = null, { signal } = {}) {
  const response = await fetch(apiUrl("/legal/benchmark/run"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ max_samples: maxSamples }),
    signal,
  });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}
