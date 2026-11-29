# ARCHITECTURE.md — AgriWise

> **Status: Drafted design.** This document reflects decisions recorded in the PLAN.md decision log (section 10), which is the only source of approval status. Items marked **(Approved)** here mirror PLAN.md entries. If they ever differ, stop and ask the user. Everything else here is proposed. Nothing is implemented or verified unless PLAN.md says so. No satellite, speech or hosting provider is committed. All rules in [GUARDRAILS.md](GUARDRAILS.md) apply, and CLAUDE.md sets the document authority order.
>
> The village-area, local-speech design below is **proposed** (PLAN.md decision log rows marked Awaiting approval).

Terms used in this document:
- **Provider approval:** the project owner approves a specific external provider and its data handling.
- **Local model approval:** the project owner approves a local speech model or voice after licence and quality checks.
- **Farmer consent:** the farmer agrees in the app to C1, C2, C3 or C4 (see GUARDRAILS.md section 7).

Any external transfer needs both provider approval and the matching farmer consent.

## 1. System context
The layout is proposed. The network boundary, in-memory session store, template-only answers and absence of an LLM are Approved.

```
Browser (AgriWise PC; phone over Wi-Fi later, needs HTTPS)
  🎤 home · C1/C2/C3 notices · 🔊 spoken-replies control · हिंदी|EN switch · read-back · large answer
        │ to AgriWise API only
        ▼
API (FastAPI) ── default network ──► satellite provider (after provider approval + C2; later)
   │  domain: session, consent, intent/village/language check, provenance, wording, safety
   │  geo: village-area NDVI + checks · explain: templates · storage: in-memory, 2-hour purge
   │  providers/speech/local ── internal network (internal: true) ──► speech service
   │  providers/demo: fictional "Sample village"; no network               (no internet at runtime;
   ▼                                                                         models from models/, read-only)
```

## 2. Request sequence (core journey)
The wording is proposed. It implements Approved rules where marked.

1. **Session:** `POST /sessions`.
2. **C3, then recording:** the bundled C3 notice plays and is shown the first time. After the farmer agrees, the browser microphone permission is requested, then the recording is sent to `POST /speech/transcribe` (requires C3). The **local speech service** transcribes it in memory, and the transcript returns to the phone. Audio is never stored or logged. This audio is the only thing that reaches AgriWise before C1.
3. **"I heard" confirmation, on the phone, before C1:** the phone shows the exact words heard (or typed), the village (in the demo, the fictional Sample village, used automatically) and the reply language, which the farmer can switch. Low-confidence transcripts are marked, never silently accepted. Actions: **Confirm**, **Try again** and **Type or correct**. Nothing is sent to the API at this step.
4. **Understand, on the phone:** after Confirm, bundled keyword lists detect the question type. Detection is fallible.
   - **Unsupported question:** the phone shows the same heard words and a plain explanation of what AgriWise can answer. **Nothing is sent to the API.**
   - **Supported question:** continue.
5. **C1, the first time only:** the C1 notice is shown (draft below). Nothing derived from the transcript reaches the API before this.
6. **Area:** after C1 is agreed, `POST /areas {village_id, confirmed_at, c1_notice_version}` (requires C1). No geometry comes from the client.
7. **Answer:** `POST /answers {area_id, intent, language, question_text}` (requires C1), sent directly after the area. **The app does not call `/readback`**: the pre-C1 "I heard" screen replaces the post-C1 server read-back. The `/readback` endpoint remains in the API but is unused by the app. Question text is used only in request memory and is never stored or logged.
   - **Demo mode:** the fictional "Sample village" fixture. Every value is labelled fictional sample data. The spoken demo answer begins: "यह काल्पनिक नमूना जानकारी है, उपग्रह से नहीं।" / "This is fictional sample information, not from a satellite." Demo answers say "sample date", never "satellite image from [date]".
   - **Real-data mode:** C2 first (the village area, not the phone's location, goes to the approved satellite provider), then NDVI and quality checks over the village area. This depends on later provider and boundary-source approval. Until a provider is approved, real-data mode exits at startup (Approved).
   - **Provider failure:** `PROVIDER_UNAVAILABLE`, with no automatic switch to demo mode (Approved).
8. **Template:** the deterministic template writes the answer, and the checks verify its date, labels and limitations. If a check fails, no answer text is shown (Approved; behaviour unverified). The answer uses no greenness categories and no comparisons.
9. **Display:** large text, always. Spoken only if spoken replies are on (plus C4 and provider approval for an external engine). Actions: Repeat, Ask another question, Try again. Raw NDVI, source ID, cloud cover and coverage appear only under optional source details.

**Withdrawing consent (proposed)**

| Withdrawn | Effect in the current session | What can't be undone |
|---|---|---|
| C1 | Deletes the area, all observations and all answers. Further area, read-back and answer requests are rejected. | – |
| C2 | Deletes cached satellite observations (`provenance = real`) and answers derived from them. No further satellite calls are made. Later answers return `EVIDENCE_NOT_SHARED`. | Village-area data already sent to the satellite provider can't be recalled by AgriWise. |
| C3 | No further recordings. Typing remains. | – (recordings are processed locally and not kept) |
| Spoken replies off | No further synthesis. Large text remains. | – |

**C1 notice, version c1-v4 (status: Drafted; retention wording follows the Approved rule)**

> **Send your village and question to AgriWise?**
>
> This demo uses a made-up Sample village, not your village.
>
> After you agree, AgriWise receives the sample village and the words of the question you confirmed, to prepare an answer.
>
> Your exact location is not collected. **Your question text is never stored or logged.**
>
> Your AgriWise session data (the sample village, its evidence and answers, and your consent choices) is deleted two hours after your last action, or when you tap **Delete my data**, whichever comes first. **Closing the app does not immediately delete it.** Background checks and polling do not reset the timer.
>
> Your name and phone number are not requested. Sending data to a satellite provider will be asked about separately.
>
> [ Agree and send ] [ Not now ]

**C3 notice: draft wording (status: Drafted)**

> Your recording is sent to the AgriWise PC and turned into text **on that PC**. It is not sent to any outside service and is not stored or logged.

**Spoken replies prompt: draft wording (status: Drafted)**

> Read replies aloud? (जवाब बोलकर सुनाऊँ?) The speech is made on the AgriWise PC. People nearby may hear it. You can turn this off at any time.

## 3. Component responsibilities
The rows are proposed unless marked Approved.

| Component | Responsibility |
|---|---|
| Frontend | Mic-first home; C1/C2/C3 notices (bundled audio plus large text) and withdrawal; spoken-replies control; on-phone question-type, village and language matching; read-back; language switch; large answer; typing fallback; "Service unavailable" state |
| Backend API | Session scoping, the farmer-action timer, **server-side checks** (C1 on areas, read-backs and answers; C2 before any satellite call using village-area data; C3 before transcription; the synthesis gate before every synthesis), validation, provenance, error mapping, withdrawal clean-up |
| Speech service (new) | Local speech-to-text and text-to-speech for Hindi, English and mixed speech. No internet at runtime. Reachable only on an internal Compose network. Models mounted read-only from `models/`. Audio and text are processed in memory only. |
| Local speech adapter | `providers/speech/local/`. The API enforces C3 and the synthesis gate before calling it. |
| Satellite adapter | Village-area scene search, cloud mask, NDVI, quality checks. Called only with provider approval and a current C2. |
| Demo adapter | Fictional "Sample village" fixtures, every value labelled fictional sample data; no network |
| Explainer | Deterministic template and checks (Approved). No answer text if the checks fail (Approved). No categories, no comparisons. |
| Session store | In memory. Holds sessions, consent records, areas, observations, answers and the spoken-replies and language preferences. Purged 2 hours after the last farmer action, on Delete, or as the withdrawal table requires (retention Approved; withdrawal clean-up proposed). |

## 4. Candidate data model
The fields are proposed. Retention is Approved. Everything is held in memory, scoped to a session and purged with it.

- **Session:** `id`, `created_at`, `last_farmer_action_at`, `spoken_replies` (on/off/unset), `language`.
- **ConsentRecord:** `session_id`, `type` (`field_processing` (C1) | `satellite` (C2) | `stt` (C3) | `tts_external` (C4, dormant)), `notice_version`, `granted_at`, `withdrawn_at`.
- **Area:** `id`, `session_id`, `village_id`, `level: "village_area"`, `confirmed_at` (as declared by the client), `c1_notice_version`. The village polygon comes from bundled or approved data, never from the client.
- **Observation:** `id`, `session_id`, `area_id`, `provenance` (`real` | `demo`), `source`, `source_id` (the scene ID when the source provides one, otherwise the strongest available identifier; for demo data, a fixture ID labelled fictional), `observed_at`, `retrieved_at`, `metric` (NDVI), statistics, `cloud_fraction`, `valid_pixel_fraction`, `quality_flag`, `includes_non_crop_land: true`.
- **Answer:** `id`, `session_id`, `area_id`, `observation_ids[]`, `answer_text`, `limitations[]`, `language`. Never holds question text. No category field.
- **Limitation codes:** `VILLAGE_AREA_NOT_FIELD`, `INCLUDES_NON_CROP_LAND`, `NOT_GROWTH_OR_HEALTH`, `SINGLE_IMAGE_ONLY`, `STALE`, `CLOUDY`, `LOW_COVERAGE`, `FICTIONAL_SAMPLE`, `EVIDENCE_NOT_SHARED`, `NO_OBSERVATION`.
- **Never stored or logged:** audio (input or output) and question text. Generated speech audio is also never cached. Any future change requires a separate decision.

## 5. API contract areas
All endpoint names and contracts here are proposed. Only the `/health` contents are Approved (PLAN.md section 5a).

| Endpoint (proposed) | Server-enforced checks | Resets the timer? |
|---|---|---|
| `GET /health` | None | No |
| `POST /sessions` | None | Yes |
| `DELETE /sessions/current` | Session | (deletes everything) |
| `POST /sessions/current/consents {type, notice_version}` | Session. Types: `field_processing`, `satellite`, `stt`, `tts_external` (dormant). | Yes |
| `DELETE /sessions/current/consents/{type}` | Session; runs the clean-up in the withdrawal table | Yes |
| `PUT /sessions/current/preferences {spoken_replies, language}` | Session | Yes |
| `GET /villages` | None | No |
| `POST /areas {village_id, confirmed_at, c1_notice_version}` | Session, current C1. No geometry accepted. | Yes |
| `DELETE /areas/{id}` | Session owns the area | Yes |
| `POST /readback {area_id, intent, language}` | Session owns the area, current C1 | Yes |
| `POST /answers {area_id, intent, language, question_text}` | Session owns the area, current C1. Unsupported intents get a fixed "can't answer yet" reply. C2 is checked only before a satellite call. | Yes |
| `POST /speech/transcribe` | Session, C3, approved local model | Yes |
| `POST /speech/synthesize {kind, ref}` | Spoken replies on. External engine: also C4 and project-owner approval of the provider and its data handling. Otherwise `SPOKEN_REPLIES_OFF`, `CONSENT_REQUIRED` or `PROVIDER_NOT_APPROVED`. | Yes |

Every answer response includes `source`, `source_id`, `observed_at`, `quality_flag` and `provenance` for each observation it cites, for the optional source-details view.
- **Errors:** `CONSENT_REQUIRED`, `SESSION_EXPIRED`, `AREA_NOT_FOUND`, `VILLAGE_NOT_FOUND`, `PROVIDER_UNAVAILABLE`, `PROVIDER_NOT_APPROVED`, `TRANSCRIPTION_FAILED`, `SPOKEN_REPLIES_OFF`.
- **Removed (replaced by the above):** `/sample-fields`, `/fields`, `/fields/{id}`.

## 6. Provider boundaries
- Each external provider sits behind an adapter interface, so it can be swapped or mocked.
- Credentials are loaded from environment or config at runtime, never from source. Claude does not read `.env`.
- Demo adapters are separate and cannot be mistaken for real ones: provenance is set by the adapter and cannot be overridden.
- Sending village-area data to any external provider, including the satellite provider, needs both project-owner **provider approval** and the farmer's **C2 consent**. See GUARDRAILS.md section 7.
- Network boundary (Approved): only `api/app/providers/` makes outbound calls to external services. The frontend API client and backend routes talk only to AgriWise's own services.
- Local speech (proposed): the speech service is an internal AgriWise component, not an external provider. It sits only on a Compose network declared `internal: true`, so it has no outbound internet access at runtime. The API joins both that network and the default network. Unverified.

## 7. Failure cases
| Case | Behaviour |
|---|---|
| No observation in the window | Say so; no value shown |
| Cloud-obscured or low coverage | State the limitation; give no value in the main answer |
| Stale observation | Show its date and say it may not reflect the area today |
| Satellite provider down or access blocked (real-data mode) | Return an unavailable or error state. Never switch to demo data automatically. |
| Transcription fails or has low confidence | Ask the farmer to retry, or type the question |
| Village not recognised or outside the available list | Say which villages are available; offer the village button list |
| Unsupported question | "Right now I can only tell you about the greenery seen in your village area." |
| Wrong language detected | Farmer switches by voice or tap; read-back repeats in the new language |
| Template output fails its checks | No answer text; show "Answer could not be prepared" with the evidence labels (Approved planning decision; behaviour unverified) |
| C1 or C3 missing | `CONSENT_REQUIRED`; nothing processed; UI offers the notice or the text alternative |
| C2 missing or withdrawn (real-data mode) | No satellite call; the answer states that the village area was not shared, so no satellite evidence is available |
| Spoken replies off, or speech service unavailable | Large text only |
| Session expired | `SESSION_EXPIRED`; UI starts a new session; previous data already purged |
| Network issue | Clear retry state; no silent failure |

## 8. Deployment needs
- HTTPS hosting for the PWA, which is needed for microphone access on a phone. `localhost` on the AgriWise PC works without HTTPS.
- A backend runtime with a secrets store.
- Round 2 local startup uses Docker Compose (Approved). This does not decide production hosting.
- Mode selection (Approved planning decision): the base `docker-compose.yml` does not set `DATA_MODE`. Only the owner or operator chooses the mode.
  - Demo: `docker compose -f docker-compose.yml -f compose.demo.yaml up --build` (loads `config/demo.env`, which contains only `DATA_MODE=demo`)
  - Real-data: `docker compose -f docker-compose.yml -f compose.real.yaml up --build` (loads the gitignored `config/real.env`)
  - Missing or invalid mode: the API exits with a clear error; the web container keeps running and shows "Service unavailable". There is no implicit default and no automatic fallback.
- `/health` reports `status`, `data_mode`, provider states and `version`. It contains no secrets, session data or coordinates, and does not reset the activity timer.
- Logs without personal data, audio, transcripts, question text, or precise coordinates and geometry.
- Speech service (proposed): a `speech` Compose service on an internal-only network, with models mounted read-only from `models/` (gitignored; weights are never committed). Downloads and the service itself need separate approval.
- Development PC (stated by the user): RTX 5080, 32 GB RAM, Intel Core Ultra 7 265K. Docker GPU access and model speed are unverified.
- Proposed tree additions: `models/` (gitignored), `speech/` (service), `api/app/providers/speech/local/`.
- Host: undecided.

## 9. Alternatives and trade-offs
| Decision | Options | Trade-off notes |
|---|---|---|
| Sentinel-2 access | Copernicus Data Space, Sentinel Hub, Google Earth Engine, public cloud open-data catalogues | Access approval, quotas, processing effort, licensing |
| NDVI processing | Server-side computation over the village area vs a provider-side statistics API | Control and transparency vs speed of building |
| Speech-to-text / text-to-speech | **Approved 2026-11-29:** Qwen3-ASR-0.6B speech-to-text, and optional local Piper TTS (section 10). *Superseded proposal:* local models on the AgriWise PC (first candidates: Whisper via faster-whisper; Piper Hindi and English voices; AI4Bharat models second-round). External speech services and browser speech APIs are excluded from the MVP. Any future external service would need spoken replies on, C4 and project-owner approval of the provider and its data handling. | Hindi/English/mixed accuracy, CPU vs GPU speed, model and voice licences (all unverified) |
| Village boundaries | A licensed bundled list for the demo area vs an external geocoder | Privacy and no provider vs coverage; source and licence still open |
| Explainer | ~~Template-only for the MVP~~ **Superseded 2026-11-29: a local LLM explains registry output, with a code checker and the template as fallback (Approved; section 10)** | Fluency vs determinism and risk |
| Stack | **Decided: React + Vite + TS frontend; FastAPI backend (Approved)** | Speed for a two-person team vs separation |
| Storage | **Decided: in-memory, session-only (Approved)** | Simplicity vs persistence |
| Map | **Decided: licensed bundled demo-area map, pending licence check (Approved, conditional)**. Not used in the first village-area journey. | Privacy vs coverage |
| Hosting | Serverless platforms vs a single VM/container | Cost, cold starts, secrets handling |

Satellite, village-boundary, speech-model and hosting choices remain open (PLAN.md section 8). Approval status is recorded only in PLAN.md section 10.

## 10. Local voice-to-answer design (direction Approved 2026-11-29; nothing implemented)
See PLAN.md section 5e for the data registry table, sources, licences and labels.

```
Browser ─► API (FastAPI)
  /speech/transcribe (C3) ─► speech-qwen (Qwen3-ASR, unchanged, internal network)
  "I heard" + correction on the phone ─► C1
  /answers (C1) ─► 1. llm (llama.cpp + Qwen3-4B GGUF, internal network, --log-disable):
                      interpret into a JSON schema of data types (keyword fallback)
                   2. data registry: per type, available|unavailable + provenance + source + credit,
                      read from the operator area snapshot (real mode) or the fixture (demo mode)
                   3. llm explains ONLY that output → checker (numbers/dates match evidence,
                      labels and limitations present, no forbidden claims) → template fallback
                   → full text, "Data used / Not available", credits
  /speech/synthesize {answer_id} (spoken replies on) ─► tts (Piper, internal network)
                   → WAV in memory, no-store, played once, discarded
Operator only, before the demo: fetch script (network on) ─► Earth Search + sentinel-cogs,
  esa-worldcover, SoilGrids WCS, NASA POWER for Padhāna 9978709 → one small JSON snapshot
  (no imagery kept; no provider calls at demo time; no farmer data sent).
```

**C1 notice, version c1-v5 (status: Drafted; needed before the LLM is enabled)**

> **Send your question to AgriWise?**
>
> After you agree, AgriWise receives the area and the words of the question you confirmed. **A language model running on this AgriWise PC reads your question to understand it. Nothing is sent to any outside service.** Your exact location is not collected. **Your question text is never stored or logged.**
>
> [Area sentence. Demo mode: "This demo uses a made-up Sample village, not your village." Real-data mode: "Answers use an approximate area around Padhāna, Karnāl, not your field."]
>
> [The c1-v4 retention, name and phone sentences, unchanged.]
