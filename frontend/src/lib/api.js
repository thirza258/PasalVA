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
