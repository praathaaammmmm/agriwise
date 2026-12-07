import type { ConvContext } from "../features/conversation/conversation-core.js";
// Typed client. Calls only AgriWise's own API (same origin, proxied under /api).

export type Language = "en" | "hi";

export type Health = {
  status: "ok";
  data_mode: "demo" | "real";
  providers: { satellite: string; speech_to_text: string; text_to_speech: string; llm?: string };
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
  status: "ok" | "unsupported" | "not_prepared" | "no_observation" | "follow_up";
  // Demo conversation: optional supporting details, and a follow-up slot when context is missing.
  details?: string[];
  follow_up?: string | null;
  // Demo conversation: follow-up suggestions and the validated context to send with the next turn.
  suggestions?: { id: string; text: string }[];
  saved?: boolean;
  demo_script?: boolean; prompt_id?: string;
  cards?: ((IrrigationDecision & { type: "irrigation_decision" }) | (CropOptions & { type: "crop_options" }))[];
  // Real mode: what kind of information each part of the answer is (your records, latest prices, forecast, snapshot).
  parts?: { type: string; kind: "field" | "live" | "forecast" | "snapshot" | "combined" | "general"; label: string; status: string }[];
  context?: ConvContext | null;
  answer_id: string | null;
  answer_text: string | null;
  language: Language;
  evidence: Evidence[];
  limitations: string[];
  // Real-data mode (PLAN.md 5e): which registry data was used and what is not available.
  data_used?: DataEntry[];
  not_available?: { data_type: string; reason: string }[];
  method?: string;
  area?: { note?: string; credit?: string };
};

export type DataEntry = {
  data_type: string;
  status: "available";
  provenance: "real" | "demo" | "farmer";
  label: string | null;
  source: string | null;
  credit: string | null;
  // Values are already included in the answer response from the saved snapshot or demo fixture.
  // The browser does not fetch satellite data or imagery.
  values?: Record<string, unknown>;
};

export class ApiError extends Error {
  constructor(public code: string) {
    super(code);
  }
}

export const C1 = "field_processing";
export const C1_NOTICE_VERSION = "c1-v6";
export const C3 = "stt";
export const C3_NOTICE_VERSION = "c3-v2";
export const C6 = "external_map_tiles";
export const C6_NOTICE_VERSION = "c6-v1";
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
export const getConsents = (token: string) =>
  call<Record<string, { notice_version: string; current: boolean }>>("/sessions/current/consents", { method: "GET" }, token);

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

export const askQuestion = (token: string, areaId: string, language: Language, questionText: string, context?: ConvContext | null,
  fieldId?: string | null, saveQuestion = false, demoScript = false) =>
  post<Answer>("/answers", { area_id: areaId, intent: GREENERY, language, question_text: questionText,
    ...(context ? { context } : {}), ...(fieldId ? { field_id: fieldId } : {}), ...(saveQuestion ? { save_question: true } : {}),
    ...(demoScript ? { demo_script: true } : {}) }, token);

export const synthesize = (token: string, kind: "readback" | "answer" | "fixed", ref: string, language: Language) =>
  post<{ simulated: boolean }>("/speech/synthesize", { kind, ref, language }, token);

// Local Piper TTS (optional). Returns the WAV for one stored answer; held in memory only.
// Turning spoken replies on is the farmer's own tap on "Listen".
export async function speakAnswer(token: string, answerId: string, signal: AbortSignal): Promise<Blob> {
  await setPreferences(token, { spoken_replies: true });
  const res = await fetch("/api/speech/synthesize", {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ kind: "answer", ref: answerId }),
    signal,
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError((body as { error?: string }).error ?? "TTS_UNAVAILABLE");
  }
  return res.blob();
}

// --- Farmer profile, fields and field dashboard (session memory on the API; needs C1) -----------
export type Profile = { display_name: string | null; language: Language; reply_mode: "auto" | Language; location?: string | null };
export type Field = {
  field_id: string; name: string; crop: string; sowing_date?: string | null; water_source?: string; created_at?: string | null; updated_at?: string | null;
  village_id: string; village_name_en?: string; village_name_hi?: string;
  location: "farmer_boundary" | "approximate_village_area"; area_ha: number | null; area_label: string; has_boundary: boolean;
};
export type SatelliteBlock =
  | { status: "unavailable"; provenance: "demo" | "real"; reason: string | null; reason_text: string | null }
  | {
      status: "available"; provenance: "demo" | "real"; observed_at: string; scene_id: string | null;
      indicator: { name: string; value: number; unit: string; plain: string };
      quality: { cloud_fraction: number; valid_pixel_fraction: number; pixel_count: number | null; plain: string };
      coverage: string; source: string | null; credit: string | null; image_url: string | null; limitations: string[];
    };
export type Dashboard = {
  mode: "demo" | "real"; label: string; field: Field; coverage_note: string; satellite: SatelliteBlock;
  history: { observed_at: string; ndvi: number; cloud_fraction: number; valid_pixel_fraction: number; provenance: string }[];
  history_note: string; report: { title: string; text: string; provenance: string }[];
  trend?: { trend_supported: boolean; points: number; span_days: number; text: string };
  unavailable: { data_type: string; name: string; reason: string | null; reason_text: string | null }[]; credits: string[];
  area_data?: AreaSummary;
  field_data?: FieldMeasurements;
};
export type SatelliteStatus = { mode: "demo" | "real"; observation: string; image: boolean; text: string; observed_at?: string | null; fetched_on?: string | null };

const put = <T>(path: string, body: unknown, token: string) => call<T>(path, { method: "PUT", body: JSON.stringify(body) }, token);
const get = <T>(path: string, token?: string) => call<T>(path, { method: "GET" }, token);
export const getProfile = (token: string) => get<Profile>("/profile", token);
export const saveProfile = (token: string, p: Profile) => put<Profile>("/profile", p, token);
export const listFields = (token: string) => get<{ fields: Field[]; crops: string[]; max_fields: number }>("/fields", token);
export const addField = (token: string, f: { name: string; crop: string; village_id: string; sowing_date?: string; water_source?: string }) => post<Field>("/fields", f, token);
export const deleteField = (token: string, id: string) => call<void>(`/fields/${id}`, { method: "DELETE" }, token);
export const getDashboard = (token: string, id: string) => get<Dashboard>(`/fields/${id}/dashboard`, token);
export const getSatelliteStatus = () => get<SatelliteStatus>("/satellite/status");

// --- Operator area data (validated snapshot; no farmer data) -----------------------------------------
export type NdviDate = { observed_at: string; scene_id: string; ndvi_mean: number; cloud_fraction: number; valid_pixel_fraction: number; pixel_count: number };
export type SoilProp = { key: string; name: string; value: number; unit: string; depth: string; statistic: string; axis_min: number; axis_max: number };
export type WeatherValue = { parameter: string; unit: string; statistic: string; value: number };
export type AreaSummary = {
  mode: "demo" | "real"; label?: string; fetched_on?: string;
  area?: { name: string; label: string; credit: string; square_km: number; bounds?: [number, number, number, number] | null };
  sections: {
    ndvi?: { dates: NdviDate[]; source: string; credit: string; notes: string[] };
    soil?: { source: string; credit: string; resolution_m: number; properties: SoilProp[]; notes: string[] };
    weather?: { source: string; credit: string; period_start: string; period_end: string; values: WeatherValue[]; notes: string[] };
    land_cover?: { source: string; credit: string; map_year: number; shares: { class_name: string; fraction: number }[]; notes: string[] };
  };
  unavailable?: { data_type: string; text: string }[];
};
export const getAreaSummary = () => call<AreaSummary>("/area/summary", { method: "GET" });

// --- Live mandi prices (official Agmarknet via data.gov.in, fetched by the API; real mode only) ----------
export type MandiRow = { district: string; market: string; commodity: string; variety: string | null; grade: string | null;
  arrival_date: string; age_days: number; min_price: number; max_price: number; modal_price: number };
export type MarketPrices =
  | { status: "ok"; rows: MandiRow[]; source: string; credit: string; unit: string; source_updated: string | null;
      fetched_at: string | null; today_ist: string; max_age_days: number; districts: string[] }
  | { status: "unavailable" | "demo"; reason?: string; text: string };
export const getMarketPrices = () => call<MarketPrices>("/market/prices", { method: "GET" });

// --- Area forecast (Open-Meteo, fetched by the API; real mode only) ----------------------------------------
export type ForecastDay = { date: string; temperature_2m_max: number; temperature_2m_min: number; precipitation_sum: number; precipitation_probability_max: number };
export type Forecast =
  | { status: "ok"; days: ForecastDay[]; units: Record<string, string>; grid_point: { lat: number; lon: number };
      issued_fetch_utc: string; source: string; credit: string; model: string }
  | { status: "unavailable" | "demo"; reason?: string; text: string };
export const getForecast = () => call<Forecast>("/weather/forecast", { method: "GET" });

// --- Farmer-entered field measurements (session memory; never mixed with area estimates) ------------------
export type IrrigationReading = { id: string; date: string; source: string; amount_mm: number | null; duration_hours: number | null;
  field_water_cm: number | null; crop_stage?: string | null; provenance: "farmer" };
export type SoilTest = { id: string; sample_date: string; depth_cm: number; lab: string | null; values: Record<string, number>; provenance: "farmer" };
export type FieldMeasurements = { label: string; irrigation: IrrigationReading[]; soil_tests: SoilTest[];
  soil_test_fields: Record<string, { label: string; unit: string; min: number; max: number }>; water_sources: string[]; crop_stages?: string[] };
export const getMeasurements = (token: string, fieldId: string) => call<FieldMeasurements>(`/fields/${fieldId}/measurements`, { method: "GET" }, token);
export const addIrrigation = (token: string, fieldId: string, rows: Record<string, unknown>[]) =>
  post<FieldMeasurements & { added: number }>(`/fields/${fieldId}/irrigation`, { rows }, token);
export const addSoilTests = (token: string, fieldId: string, rows: Record<string, unknown>[]) =>
  post<FieldMeasurements & { added: number }>(`/fields/${fieldId}/soil-tests`, { rows }, token);
export const deleteMeasurement = (token: string, fieldId: string, kind: "irrigation" | "soil-tests", id: string) =>
  call<void>(`/fields/${fieldId}/${kind}/${id}`, { method: "DELETE" }, token);

// --- Field editing, boundary and activity (session memory on the API; geometry never leaves AgriWise) ---------
export type Polygon = { type: "Polygon"; coordinates: number[][][] };
export const updateField = (token: string, id: string, body: Record<string, unknown>) =>
  call<Field>(`/fields/${id}`, { method: "PATCH", body: JSON.stringify(body) }, token);
export const getBoundary = (token: string, id: string) =>
  call<{ boundary: (Polygon & { area_ha: number }) | null }>(`/fields/${id}/boundary`, { method: "GET" }, token);
export type ActivityEvent = { date: string; kind: "field" | "field_edit" | "field_removed" | "boundary" | "sowing" | "irrigation" | "soil_test"
    | "satellite" | "irrigation_removed" | "soil_tests_removed" | "restore";
  field_id: string | null; field: string | null; title: string; text: string; provenance: "farmer" | "real" | "demo";
  source?: string; credit?: string };
export const getActivity = (token: string) => call<{ events: ActivityEvent[] }>("/activity", { method: "GET" }, token);

// --- Farmer profiles, device backup, opt-in saved questions ------------------------------------------------
export type FarmerSummary = { farmer_id: string; display_name: string | null; location: string | null; language: Language; fields: number; active: boolean };
export const listFarmers = (token: string) => call<{ farmers: FarmerSummary[]; max: number; storage: string }>("/farmers", { method: "GET" }, token);
export const createFarmer = (token: string, p: Partial<Profile>) => post<{ farmers: FarmerSummary[] }>("/farmers", p, token);
export const activateFarmer = (token: string, id: string) => post<{ farmers: FarmerSummary[]; profile: Profile }>(`/farmers/${id}/activate`, {}, token);
export const removeFarmer = (token: string, id: string) => call<{ farmers: FarmerSummary[] }>(`/farmers/${id}`, { method: "DELETE" }, token);
export const exportFarm = (token: string) => call<Record<string, unknown>>("/export", { method: "GET" }, token);
export const importFarm = (token: string, data: unknown) => post<{ restored: { farmers: number; fields: number } }>("/import", data, token);
export const C5 = "question_history";
export const C5_NOTICE_VERSION = "c5-v1";
export type SavedQuestion = { id: string; at: string; question: string; answer: string; language: Language; field: string | null };
export const listSaved = (token: string) => call<{ enabled: boolean; items: SavedQuestion[] }>("/saved-questions", { method: "GET" }, token);
export const deleteSaved = (token: string, id: string) => call<void>(`/saved-questions/${id}`, { method: "DELETE" }, token);
export const withdrawConsent = (token: string, type: string) => call<void>(`/sessions/current/consents/${type}`, { method: "DELETE" }, token);

// --- Irrigation decision and crop options --------------------------------------------------------------------
export type SourceRef = { name: string; url: string; used_for: string; checked: string };
export type IrrigationDecision = {
  type?: "irrigation_decision"; outcome: "irrigate_now" | "wait_recheck" | "not_enough_evidence"; reason: string | null;
  headline: string; next_step: string | null; follow_up: string | null;
  inputs: { name: string; value: string | number | null; source: string }[]; calculation: string[]; assumptions: string[];
  forecast: string | null; soil_note: string | null; sources: SourceRef[]; provenance: "real" | "demo_scenario"; label: string | null;
  water_balance: { et0_mm: number; rain_mm: number; etc_mm: [number, number]; kc: number[]; days: number; applied_mm: number | null } | null;
};
export type CropOption = {
  rank: number; role: "A" | "B" | "C"; role_label: string; crop: string | null; crop_name?: string; unavailable?: string;
  score_percent?: number | null; score_meaning?: string; criteria?: { criterion: string; need: string; yours: string | null; met: boolean | null }[];
  unknown?: string[]; needs?: Record<string, string>; group?: string; why?: string; previous_crop?: boolean;
  market?: { rows: MandiRow[]; note: string | null; source?: string | null }; scheme?: string | null;
  basis?: "previous_crop" | "local_common" | "tie_lower_needs" | "score" | null; local_evidence?: string | null;
  local_source?: { name: string; url: string; year: number; retrieved: string; caveat: string } | null;
};
export type CropOptions = {
  type?: "crop_options"; status: "ok" | "need_input"; season: string; criteria?: Record<string, string | number>; options: CropOption[];
  headline: string; caveat?: string; catalogue_note?: string; scheme_note?: string; missing?: string[];
  provenance: "real" | "demo_scenario"; label: string | null;
};
export const getIrrigationDecision = (token: string, id: string) => call<IrrigationDecision>(`/fields/${id}/irrigation-decision`, { method: "GET" }, token);
export const getCropOptions = (token: string, id: string) => call<CropOptions>(`/fields/${id}/crop-options`, { method: "GET" }, token);
export const saveCropCriteria = (token: string, id: string, c: Record<string, string | number>) =>
  call<{ criteria: Record<string, string | number> }>(`/fields/${id}/crop-criteria`, { method: "PUT", body: JSON.stringify(c) }, token);
export const demoIrrigation = (inputs: Record<string, unknown>) => post<IrrigationDecision>("/demo/irrigation-scenario", inputs);
export const demoCropOptions = (body: Record<string, unknown>) => post<CropOptions>("/demo/crop-options", body);

// --- Curated demo conversation prompts (answers are deterministic on the API) ---------------------------------
export type DemoPrompt = { id: string; text: string };
export const getDemoPrompts = (language: Language) =>
  call<{ main: DemoPrompt[]; follow_ups: DemoPrompt[] }>(`/demo/prompts?language=${language}`, { method: "GET" });
