// Typed client. Calls only AgriWise's own API (same origin, proxied under /api).

export type Language = "en" | "hi";

export type Health = {
  status: "ok";
  data_mode: "demo" | "real";
  providers: { satellite: string; speech_to_text: string; text_to_speech: string };
  version: string;
};

export type Village = { village_id: string; name_en: string; name_hi: string; aliases: string[] };

export type Evidence = {
  provenance: "demo" | "real";
  source: string;
  source_id: string;
  label: string;
  observed_at: string;
  metric: string;
  ndvi_mean: number;
  cloud_fraction: number;
  valid_pixel_fraction: number;
  quality_flag: string;
  includes_non_crop_land: boolean;
};

export type Readback = { status: "ok" | "unsupported"; readback_id: string | null; text: string; language: Language };

export type Answer = {
  status: "ok" | "unsupported" | "not_prepared" | "no_observation";
  answer_id: string | null;
  answer_text: string | null;
  language: Language;
  evidence: Evidence[];
  limitations: string[];
};

export class ApiError extends Error {
  constructor(public code: string) {
    super(code);
  }
}

export const C1 = "field_processing";
export const C1_NOTICE_VERSION = "c1-v4";
export const C3 = "stt";
export const C3_NOTICE_VERSION = "c3-v2";
export const GREENERY = "village_greenery";

async function call<T>(path: string, init: RequestInit, token?: string): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`/api${path}`, { ...init, headers });
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError((body as { error?: string }).error ?? "SERVICE_UNAVAILABLE");
  return body as T;
}

const post = <T>(path: string, body: unknown, token?: string) =>
  call<T>(path, { method: "POST", body: JSON.stringify(body) }, token);

export async function getHealth(): Promise<Health> {
  const body = await call<Health>("/health", { method: "GET" });
  if (body.data_mode !== "demo" && body.data_mode !== "real") throw new ApiError("SERVICE_UNAVAILABLE");
  return body;
}

export const startSession = () => post<{ token: string }>("/sessions", {}).then((b) => b.token);
export const deleteSession = (token: string) => call<void>("/sessions/current", { method: "DELETE" }, token);
export const listVillages = () => call<{ villages: Village[] }>("/villages", { method: "GET" }).then((b) => b.villages);

export const grantConsent = (token: string, type: string, notice_version: string) =>
  post<void>("/sessions/current/consents", { type, notice_version }, token);

export const setPreferences = (token: string, prefs: { spoken_replies?: boolean; language?: Language }) =>
  call<void>("/sessions/current/preferences", { method: "PUT", body: JSON.stringify(prefs) }, token);

// Stage 1: simulated transcription only (no real audio).
export const transcribeSimulated = (token: string, phraseId: string) =>
  post<{ transcript: string; simulated: true }>("/speech/transcribe", { simulated_phrase_id: phraseId }, token)
    .then((b) => b.transcript);

// Whisper engine (rollback only): real audio as recorded. Sent only after C3.
// The blob is sent once and not kept; the transcript comes back to the phone only.
export async function transcribeAudio(token: string, blob: Blob, language: "auto" | Language, signal: AbortSignal):
  Promise<{ transcript: string; low_confidence: boolean }> {
  const res = await fetch(`/api/speech/transcribe?language=${language}`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": blob.type || "audio/webm" },
    body: blob,
    signal,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError((body as { error?: string }).error ?? "SERVICE_UNAVAILABLE");
  return body as { transcript: string; low_confidence: boolean };
}

// Qwen3-ASR engine: 16 kHz mono 16-bit PCM converted in the browser, sent once after C3; nothing is kept.
export const QWEN_ENGINE = "local_qwen3_asr_0_6b";
// detected_language: development diagnostic (e.g. "Hindi"), shown on the "I heard" screen only; never stored.
export async function transcribePcm(token: string, pcm: Int16Array, language: "auto" | Language, signal: AbortSignal):
  Promise<{ transcript: string; low_confidence: boolean; detected_language?: string | null }> {
  const res = await fetch(`/api/speech/transcribe?language=${language}&rate=16000`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "audio/pcm" },
    body: pcm,
    signal,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError((body as { error?: string }).error ?? "SERVICE_UNAVAILABLE");
  return body as { transcript: string; low_confidence: boolean; detected_language?: string | null };
}

export const createArea =(token: string, villageId: string) =>
  post<{ area_id: string }>("/areas", {
    village_id: villageId,
    confirmed_at: new Date().toISOString(),
    c1_notice_version: C1_NOTICE_VERSION,
  }, token).then((b) => b.area_id);

export const getReadback = (token: string, areaId: string, language: Language) =>
  post<Readback>("/readback", { area_id: areaId, intent: GREENERY, language }, token);

export const askQuestion = (token: string, areaId: string, language: Language, questionText: string) =>
  post<Answer>("/answers", { area_id: areaId, intent: GREENERY, language, question_text: questionText }, token);

export const synthesize = (token: string, kind: "readback" | "answer" | "fixed", ref: string, language: Language) =>
  post<{ simulated: boolean }>("/speech/synthesize", { kind, ref, language }, token);
