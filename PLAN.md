# PLAN.md — AgriWise

Status vocabulary (shared with CLAUDE.md):
- **Drafted:** written by Claude, not yet reviewed.
- **Awaiting approval:** presented to the user for a decision.
- **Approved:** the user explicitly approved it in chat; the date is recorded in the decision log.
- **Implemented:** built or changed with permission, not yet checked.
- **Verified:** checked with the user's permission, with evidence reported.
- **Blocked:** cannot proceed; the blocker is stated.
- **Future:** planned, not started.

In prose, "proposed" means Drafted or Awaiting approval, never Approved. No item may be marked Implemented or Verified without evidence gathered with the user's permission. This document governs approved scope and status. User instructions in chat take precedence over it (see the document authority section in CLAUDE.md).

## 1. Goal
Build one complete, working journey for the Round 2 prototype. This is not a production product.

## 2. Target user
- Farmers in India who speak Hindi, English, or a natural mix of both.
- Voice-first: the microphone is the main action. Large tap controls and typing remain as fallbacks. Reading is never required (proposed).
- Hindi, English and mixed speech are supported from the first version. Language detection is fallible: the reply language is stated in the read-back and can be switched at any time by voice or tap (proposed).
- Simple and respectful for anyone, including people unfamiliar with apps or technical terms. Never ask for technical terms (such as NDVI), field size, a drawn boundary or location permission (proposed).

## 3. Core journey
Proposed (village-area direction; see the decision log entries marked Awaiting approval):
1. The farmer taps the microphone and speaks (after C3), or types.
2. If the village is missing, AgriWise asks for it by voice, one question at a time. No field size, map drawing or location permission is requested.
3. AgriWise reads back the understood question, the village and the reply language (spoken only if spoken replies are on), and the farmer confirms or retries by voice or with large buttons. Reading the transcript is optional.
4. After C1, AgriWise answers in large text, spoken if spoken replies are on. The answer describes **only the greenery measured in the village area on one image date**. It states "village area, not your field", that the area includes trees and other land, and that it does not show crop growth or crop health. Raw values and source details are optional.

Platform (Approved 2026-11-28): a mobile-first web app with optional PWA installation. No offline intelligence is promised; evidence, transcription, answers and speech require a connection.

## 4. Scope
Proposed (village-area direction; Awaiting approval):

| Tier | Items |
|---|---|
| MVP target | At least one real Sentinel-2 image of a **village area** is retrieved, and NDVI is calculated over that area, with the image date, quality and coverage reported. The answer states that it covers the village area, including trees and non-crop land. **Depends on later satellite provider approval and approval of a village boundary source.** Satellite access is **not confirmed**. |
| Supported question | "How is the crop growing?" in Hindi, English or mixed speech, answered only as the greenery measured in the village area on one image date |
| Fallback | Demo mode with the fictional **"Sample village"**. Every synthetic value is labelled as fictional sample data, spoken and on screen. Enabled only through explicit operator configuration. It does **not** meet the real-data MVP target. |
| Deferred | Comparisons between images (until a comparability rule is validated); greenness categories and quality thresholds (unvalidated); field-level answers; phone location sharing; map drawing |
| Stretch | Sentinel-1, crop classification, additional datasets, automatic field-boundary detection |
| Out of scope (stated plainly to farmers) | Crop health, disease, irrigation advice, standing water, weather **forecasts or advice**, yield prediction, any advice or prescription, field-level claims, nationwide coverage. *(Updated 2026-11-29: sourced factual data, including past weather, land cover, modelled soil estimates and dated NDVI side by side, is in scope per section 5e. Mandi prices and district yield stay unavailable until verified.)* |

## 5. Phases
| # | Phase | Status | Note |
|---|---|---|---|
| 0 | Guardrail and planning documents | Awaiting approval | Documents drafted; pending user review |
| 1 | Baseline planning decisions | Awaiting approval | Baseline decisions Approved (section 10); the phase as a whole isn't yet approved |
| 2 | Provider selection and checks (satellite, speech, map licence) | Future | Network checks need separate permission. Not complete while provider decisions are open. |
| 3 | Skeleton milestone (section 5a) | Verified | Verified 2026-11-28 with the user's permission; evidence in section 5a |
| 4 | Core journey build | Future | The real-data and speech parts depend on phase 2 |
| 5 | Hardening and fresh-clone acceptance | Future | |
| 6 | Submission | Future | Contents to be approved later |

Phase names and order are proposed. Only the section 5a milestone scope is Approved.

A phase is complete only when the user explicitly approves its outputs in chat, and that approval is recorded in the decision log.

### 5a. First build milestone: skeleton (scope Approved 2026-11-28; status: Verified 2026-11-28)
Verification evidence, gathered with the user's permission:
- 17 API tests passed against the rebuilt images.
- AC11 and AC12 passed against the rebuilt images. The user confirmed in a browser that the DEMO MODE banner shows in demo mode and that "Service unavailable" shows when no data mode is set.
- AC13 passed with fake-clock tests. The two-hour expiry was simulated in tests. It was not observed in a live container.

Note (proposed): the verified skeleton is unaffected by the village-area direction. The demo text-journey build (`/sample-fields`, `/fields`) predates that direction and will be replaced in the next milestone.

Scope:
- Demo mode starts with the keyless command.
- If `DATA_MODE` is missing or invalid, the API exits with a clear error and the web app shows "Service unavailable".
- Real-data mode exits at startup while no satellite provider is approved.
- `/health` reports the status, data mode, provider states and version. It contains no secrets, session data or coordinates, and does not reset the activity timer.
- The DEMO MODE banner is shown.
- Sessions work with the farmer-action timer and the 2-hour purge of all session data (field geometry, observations, answers and consent records).
- A map placeholder is in place.

Excluded: consent screens, field drawing, voice, answers.

Acceptance: AC11–AC13.

### 5b. Second milestone: local voice demo, "Sample village (fictional)" (scope Approved 2026-11-28 as D2–D4; status: Verified 2026-11-29 for the Qwen speech-to-text demo, text-only replies)
A local, voice-first demo in demo mode only. No real satellite data and no external speech APIs. Reuses the verified skeleton and the earlier demo's C1 enforcement, template checks and labelling. Real Sentinel-2 retrieval and real village boundaries remain Awaiting approval.

**Current status (2026-11-29):**
- **Engine:** Qwen3-ASR-0.6B (`Qwen/Qwen3-ASR-0.6B-hf`, run through Transformers on CPU) is the **sole speech-to-text engine** for the hackathon MVP.
  - It runs in the internal-only `speech-qwen` service, with the model mounted read-only and offline settings, and warms up at startup on synthetic audio.
  - It's started with `compose.qwen.yaml` and the `qwen` profile. The API container (`agriwise-api-1`) is managed by compose.
- **Language:** Qwen uses **automatic language detection**. The selected हिंदी/English setting controls only the interface and reply language. A development note on the "I heard" screen shows the detected language name; it isn't logged or stored.
- **Audio:** the browser converts each recording to 16 kHz PCM in memory and uploads it once after C3. Audio and transcripts are never stored or logged.
- **Unchanged:** C3 and C1, the "I heard" confirmation, "Try again" and "Type or correct".
- **Comparison mode:** off, and its controls are removed from the app. The development-only API code and `compose.compare.yaml` remain.
- **Whisper:** never called in the MVP flow. Its container (`agriwise-speech-1`) is stopped; its image, model, code and `compose.speech.yaml` are kept for rollback only.
- **Replies:** text-only. Text-to-speech is deferred (section 5c).

**Verification evidence:**
- 99 API tests passed, in a temporary container with networking disabled.
- The web image built offline, including the TypeScript type-check.
- The user reported in chat on 2026-11-29 that the browser check passed.

**Known limitation:** Hindi still misrecognizes some words, as the user reported. Diagnosis is in progress using the detected-language note. The candidate next steps are a browser clipping fix, a forced-Hindi retry on misdetection, or evaluating a larger model; none is approved.

The Stage 1 and Stage 2 bullets below are the original plan. Where they name faster-whisper, Whisper or Piper, they are **superseded** by the status above.

- **Stage 1 (authorized as A2):** stub speech adapter. The microphone, transcription and spoken output are **simulated**; Stage 1 does not verify real voice capture, speech recognition or speech output. No package installs or dependency downloads. Licence findings for the D3 candidates (faster-whisper with a Whisper small model; Piper with one Hindi and one English voice; CPU first) are reported for approval.
- **Stage 2 (needs separate A3 approval after the licence findings):** model and voice downloads, building the `speech` image, bundled notice audio, real local speech.

#### Proposed note: reuse from `receptionist_demo` (status: Drafted; not approved; nothing integrated)
**Superseded in part (2026-11-29):** the "Local transcription" row (faster-whisper) is superseded by Qwen3-ASR (section 5b status). The "Piper speech output" row is deferred together with text-to-speech (section 5c). The capture, voice-activity, retry and cancel patterns were adapted in the build.

A read-only review (2026-11-28) of the user's public repository https://github.com/praathaaammmmm/receptionist_demo found voice components that Stage 2 could adapt. AgriWise's own village flow, consent gates (C1–C4), session and expiry rules, evidence wording and safety rules stay authoritative wherever they differ. Excluded entirely: the clinic workflows, patient data, bookings, call logs (`calls.log_finished_call`), the optional LLM (`app/voice_agent/`, Ollama, Anthropic) and the reference-voice worker (Chatterbox).

| Area | Receptionist component (as reviewed) | Proposed AgriWise adaptation |
|---|---|---|
| Browser microphone capture | `app/static/js/voice-agent.js`: `getUserMedia` (echo cancellation, noise suppression, mono); MediaRecorder with Opus/WebM preference and fallbacks; VAD with calibration, ~0.8 s end-of-speech silence, no-speech timeout, max length; clips under 250 ms of voiced audio never uploaded; permission errors mapped to plain messages with typing kept working | Reuse the capture and VAD approach. The microphone opens only after C3. Error messages in Hindi and English. Blob URLs revoked; no audio kept in the browser. |
| Local transcription | `app/services/stt.py`: faster-whisper loaded from a local model folder (never downloaded by the app); in-memory PyAV decoding to 16 kHz mono; VAD filter; byte, length and 500-character limits; low-confidence flag; one transcription at a time; `stored: false` | Run inside the internal-only `speech` service, called through `api/app/providers/speech/local/`. Replace the clinic vocabulary prompt with agriculture and village-name terms. The receptionist default model is large-v3-turbo; AgriWise's approved candidate for the licence check is **small**, and any change needs approval. Hinglish was handled in English mode there; to be evaluated for AgriWise. |
| Piper speech output | `app/services/tts.py`: Piper packs from a local folder, WAV output, text-only fallback when a pack is missing, no cross-language substitution; `/speech` returns `Cache-Control: no-store` and stops synthesising on client disconnect | Reuse the synthesis and cancellation pattern, behind the Approved synthesis gate (spoken replies on). **Generated-audio caching must be removed** to meet AgriWise's privacy rules: the LRU cache (`synthesize`), the fixed-phrase cache (`_fixed_audio`) and the `X-Phrase-Cache` header. Bundled consent-notice audio is a separate, pre-generated file set, not a runtime cache. Voices remain subject to the licence decisions (the receptionist uses `hi_IN-priyamvada-medium`, CC BY-NC-SA 4.0 per its model card, and `en_GB-cori-medium`, whose licence has not been checked). |
| Language controls | Language choice per turn, persisted in browser `localStorage`; language change stops listening | Keep AgriWise's model: the language is detected, stated in the read-back and switchable by voice or tap; the preference lives in the session, not `localStorage`. |
| Retry and cancel | "Stop listening" discards the capture and aborts the upload (`AbortController`); turn tokens drop stale results; low-confidence transcripts held for "Send this / Try again / Type instead"; end and mute silence audio immediately | Reuse the cancel and stale-turn handling. AgriWise's read-back confirmation replaces the receptionist's transcript-review screen as the authoritative confirmation step; low confidence leads to "Try again" or typing. |
| Browser tests | pytest driving Node over the Chrome DevTools Protocol; Chromium fake media stream with a generated WAV file; a fake transcriber in most tests and real STT only in marked tests; checks for 390 px layout, near-silent clips never uploaded, permission denied keeps typing, cancel drops late results, and no audio files written to disk | Adopt the pattern for Stage 2 acceptance, with AgriWise assertions added: no recording before C3, nothing derived from the transcript sent before C1, no synthesis when spoken replies are off, and no audio or question text stored or logged. |

Not reviewed (would need a further read before reuse): `app/static/js/call-audio.js` (the playback queue `voice-agent.js` depends on), `tests/js/cdp.js`, and several voice test files. The receptionist README's voice sections were read only as a summary. No licence file was seen for the receptionist repository; it is the user's own code, but any reuse should be confirmed by the user. Any reuse happens only within Stage 2, after A3 approval.
### 5c. Text-to-speech findings (2026-11-29; decision: text-only for the MVP; TTS status: Future)
These come from read-only checks of official web pages on 2026-11-29. Not legal advice. Items marked unverified need re-checking before any future decision.

| Candidate | Licence findings | Performance | Source |
|---|---|---|---|
| Piper engine (`piper-tts` 1.8.0, piper1-gpl) | GPL-3.0-or-later; embeds eSpeak NG (GPL-3.0 or later). It makes no licence grant over voice models. The original MIT `rhasspy/piper` was archived on 2025-10-06. | Fast on CPU (not measured) | pypi.org/project/piper-tts; github.com/OHF-Voice/piper1-gpl (docs/LICENSING.md); github.com/espeak-ng/espeak-ng |
| Piper `hi_IN-priyamvada-medium`, `hi_IN-pratham-medium` | CC BY-NC-SA 4.0 (non-commercial). The card links a text corpus, not a speech dataset. | Fast | the voices' `MODEL_CARD` files at huggingface.co/rhasspy/piper-voices |
| Piper `hi_IN-rohan-medium` | IIT Madras IndicTTS licence; **unverified** (the IITM site timed out on every attempt) | Fast | the rohan `MODEL_CARD` |
| Piper `en_GB-cori-medium` | CC BY 4.0 (NVIDIA Hi-Fi TTS, OpenSLR 109); attribution required. The voice is a named real person (a LibriVox reader); no consent statement found. | Fast | the cori `MODEL_CARD`; openslr.org/109 |
| Piper `en_US-l2arctic-medium` | CC BY-NC 4.0 (non-commercial) | Fast | the l2arctic `MODEL_CARD`; psi.engr.tamu.edu/l2-arctic-corpus |
| AI4Bharat Indic Parler-TTS | Model and engine Apache-2.0; gated download. Training data as listed on the model card: IndicTTS, LIMMITS, Rasa (CC BY 4.0) and GLOBE ("CC V1"). The original GLOBE is tagged CC0 (from Common Voice); the licences of AI4Bharat's annotated GLOBE and of IndicTTS are **unverified**. | 0.9B parameters; no CPU guidance, GPU-focused tips; **CPU latency unknown and likely slow** (estimate) | huggingface.co/ai4bharat/indic-parler-tts; github.com/huggingface/parler-tts (INFERENCE.md) |
| Bodhan AI Indic-Speak | Custom "Indic Open Model License v1.0": attribution, share-alike, **written sign-off needed for hosted or API use**, and the Llama 3.2 terms apply. Gated download; no voice cloning; voices from consented artists; training data not named. | 3–3.8B parameters; "~200 ms" quoted with no hardware stated; likely too heavy for CPU next to Qwen (estimate) | huggingface.co/bodhan-ai/indic-speak |
| Meta MMS-TTS Hindi | CC-BY-NC 4.0 (non-commercial) | 36.3M parameters | huggingface.co/facebook/mms-tts-hin |
| AI4Bharat IndicF5 | MIT (from the page's licence tag only); gated download. A voice-cloning model: "only clone voices for which you have explicit permission". | 0.4B parameters | huggingface.co/ai4bharat/IndicF5 |
| AI4Bharat Indic-TTS | Code MIT; licence for the weights not stated; IndicTTS data licence unverified | Small (estimate) | github.com/AI4Bharat/Indic-TTS |

Reuse note: booking_system's Piper code (`app/services/tts.py`, `call-audio.js`) is reusable as a pattern, but its two generated-audio caches would have to be removed.

If TTS is reopened, the suggested first step is a one-off local CPU benchmark of Indic Parler-TTS, run alongside Qwen, before any integration. It would need its own approvals for the gated download and for running the benchmark.

### 5d. Third milestone: smallest real-data slice (decisions Approved 2026-11-29; status: Future)
One real Sentinel-2 observation over one fixed demo area. Nothing is implemented, fetched or downloaded yet; each later step needs its own approval. The project is educational (stated by the user, 2026-11-29). Qwen speech-to-text and the voice flow are unchanged; text-to-speech stays deferred.

| # | Decision | Detail |
|---|---|---|
| 1 | **Demo area** | • An **approximate 1.5 km × 1.5 km square** (about 225 ha) centred on the public **GeoNames** point for **Padhāna (GeoNames ID 9978709)**, Nilokheri (ADM3 370), Karnāl District, Haryana: **29.81634, 76.95709**. Verified on https://www.geonames.org/9978709/padhana.html on 2026-11-29.<br>• **Always identified by ID 9978709 and its coordinates, never by name alone:** a second Padhāna (9892054, Ballah, Karnāl District) is roughly 45–50 km away.<br>• Always labelled "approximate demo area around Padhāna, not an official village boundary".<br>• It is an operator-chosen public place, never a farmer's location.<br>• Credit: "Village location: GeoNames (https://www.geonames.org/9978709/padhana.html), CC BY 4.0".<br>• *Superseded:* Bir Naraina, the first choice, has no GeoNames entry under any spelling tried. |
| 2 | **Fetch mode** | **Once, by the operator**, with the network on.<br>• Google Earth Engine calculates B04/B08 NDVI and SCL cloud-mask statistics over the approved square from `COPERNICUS/S2_SR_HARMONIZED`.<br>• Only a small JSON observation is saved: scene ID, image date, NDVI mean over valid pixels, cloud fraction, valid-pixel fraction, pixel count, source and credits.<br>• No imagery is kept. The API reads the JSON at startup and makes no outbound calls during the demo. |
| 3 | **Image selection** (stated rules, not validated thresholds) | • Search the **last 60 days**, with scene cloud cover **≤ 30%**.<br>• Use the **newest image with at least 80% valid pixels** over the square (SCL masking removes cloud, cloud shadow, cirrus and no-data).<br>• If no image qualifies, report "no usable observation" and never guess.<br>• Unchanged rules: no greenness categories, no comparisons between dates. |
| 4 | **C2** | **No farmer C2 notice for this slice.** Only the operator's fixed demo-area bounding box is sent to the provider, once, before the demo. No farmer data, question or location reaches any satellite provider.<br>The GUARDRAILS/AC16 clarification was **approved and applied on 2026-11-29**: AC16 (section 6); GUARDRAILS §4 (village areas), §7 (the field-location rule, the C2 wording, and the new "Operator-chosen demo areas" block) and §11 (the pre-demo checklist). |
| 5 | **Providers** | **Google Earth Engine** is the primary satellite provider, for the operator fetch only, using `COPERNICUS/S2_SR_HARMONIZED` (Sentinel-2 L2A harmonized surface reflectance). SCL masks cloud shadow, medium/high cloud and cirrus; invalid/no-data pixels are excluded.<br>• **Required credit:** "Contains modified Copernicus Sentinel data [Year]".<br>• **Still required before a live fetch:** register an eligible Cloud project, authenticate an authorized operator, confirm whether use is noncommercial or commercial, applicable quota, billing/cost, and Copernicus dataset terms. Do not assume unpaid eligibility. |
| 6 | **Modes** | **Keep both.** Demo mode (fictional Sample village, keyless) stays the default fresh-clone start (AC11). Real-data mode is a separate, explicit start with its own config. There is no automatic fallback between the modes. |

Sources checked on 2026-11-29 (read-only):
- the Copernicus Sentinel Data Legal Notice: reproduction, distribution, communication to the public, and "adaptation, modification and combination" are allowed; no warranty; claims are waived; modified-data credit as above
- registry.opendata.aws/sentinel-2-l2a-cogs
- aws.amazon.com/opendata/faqs
- the AWS S3 Requester Pays documentation
- element84.com/earth-search and github.com/Element84/earth-search
- geonames.org/about.html
- openstreetmap.org/copyright (not used, since option A was chosen)

Next steps, each needing separate approval:
1. look up the GeoNames point and check GeoNames' website terms
2. check whether the API image has rasterio and GDAL
3. code: the fetch script, a read-only provider, `config/real.env`, the approved-provider entry, credits in the source details, and tests with mocked network and a synthetic raster
4. run the fetch once
5. tests, offline build, and starting real-data mode alongside the demo

### 5e. Fourth milestone: local voice-to-answer MVP (scope Approved 2026-11-29; status: Future)
The flow, all on the AgriWise PC with no cloud AI:

> Qwen3-ASR speech-to-text (unchanged) → "I heard" screen and correction → **C1** → server-side interpretation by a **local LLM** → **data registry** tools → explanation by the local LLM with checks (the template as fallback) → **full text answer** → optional **local Piper TTS**

Unchanged: C3 before recording, transcript correction, C1 before the question and area reach the answer service, and no audio or question text in logs, storage or caches. Nothing is implemented; downloads, code, fetches, builds and container changes each need separate approval.

**Local LLM**
- Runtime: llama.cpp server (MIT), image `ghcr.io/ggml-org/llama.cpp:server` (CPU first), on the internal network, run with `--log-disable`.
- Model: `Qwen/Qwen3-4B-GGUF`, file `Qwen3-4B-Q4_K_M.gguf` (2.5 GB, Apache-2.0), used with thinking turned off. Fallback if 4B is too slow on this PC: `Qwen3-1.7B-Q8_0.gguf` (1.83 GB, Apache-2.0). The official 2507-Instruct GGUF repository returned 401 on 2026-11-29. Hindi isn't named in the model card, so it must be tested.
- Role:
  1. interpret the confirmed question into a strict JSON schema of data types (falling back to keywords if the output is invalid)
  2. explain only the tool output.
- A code checker rejects numbers or dates not in the evidence, and forbidden claims. The template is the guaranteed fallback.

**Data registry (each type: available or unavailable, provenance, source, credit)**

| Data type | Source (operator-only fetch for Padhāna 9978709) | Label shown | Status |
|---|---|---|---|
| Satellite NDVI | Sentinel-2 L2A harmonized SR via Google Earth Engine | The image date; cloud and valid-pixel fractions. A second date may be shown **side by side with dates and values, not as a validated trend**. | Implemented offline; live access setup remains required |
| Land cover share | **ESA WorldCover 2021** (v200, 10 m, CC BY 4.0, bucket `esa-worldcover`, prefix `v200/2021/map`, COG tiles) | "2021 land-cover map (overall accuracy about 77%), not current". Credit: "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium". | Planned (class codes still to verify) |
| Soil properties and nutrients | **ISRIC SoilGrids 2.0** via WCS (CC BY 4.0; cite Poggio et al. 2021, doi:10.5194/soil-7-217-2021) | "**Modelled estimate**, 250 m, not a soil test": pH, organic carbon, total nitrogen, clay, sand, silt, CEC, with uncertainty. **Phosphorus and potassium: unavailable.** | Planned |
| Weather (past) | **NASA POWER** daily point API (acknowledgement text required) | "**Coarse regional past weather** (about 0.5° × 0.625° cell), ending a few days ago". No forecast. | Planned (parameter names still to verify) |
| Market prices | data.gov.in / Agmarknet | — | **Unavailable**: source and access not verified (403/unreachable on 2026-11-29) |
| District yield | data.gov.in / DES APY | — | **Unavailable**: source and access not verified |
| Crop type, irrigation/water, measured soil tests (incl. P and K), forecasts, field-level anything | No integrated source | — | **Unavailable** |

The fictional Sample village demo stays a separate mode. Sample values are never shown as real measurements.

**Verified source details (read-only checks, 2026-11-29)**
- **SoilGrids:**
  - stored units with conversion factors (divide by the factor): phh2o pH×10 (10); soc dg/kg → g/kg (10); nitrogen cg/kg → g/kg (100); clay, sand and silt g/kg → % (10); cec mmol(c)/kg → cmol(c)/kg (10); bdod cg/cm³ → kg/dm³ (100)
  - depths: 0–5, 5–15, 15–30, 30–60, 60–100, 100–200 cm
  - statistics: Q0.05, Q0.5, mean, Q0.95
  - WCS: `https://maps.isric.org/mapserv?map=/map/<property>.map`, with coverage IDs like `nitrogen_5-15cm_Q0.5`
  - the REST API is paused.
- **WorldCover:** 3×3° COG tiles in EPSG:4326 under `s3://esa-worldcover/v200/2021/map`, no account needed. **Not verified:** the class-code table (e.g. 40 = cropland) and the exact tile filename.
- **NASA POWER:** `https://power.larc.nasa.gov/api/temporal/daily/point` (up to 20 parameters; `time-standard=UTC`). **Not verified:** the parameter names and units (e.g. PRECTOTCORR, T2M_MAX, T2M_MIN) and the exact lag in days.

**Optional TTS (Piper)**
- Engine: `piper-tts` 1.8.0, **GPL-3.0-or-later**. Local use only; don't distribute the image.
- Voices:
  - Hindi `hi_IN-priyamvada-medium` (63.5 MB): **CC BY-NC-SA 4.0**; acceptable for this educational, non-commercial project, with attribution
  - English `en_GB-cori-medium` (63.2 MB): **CC BY 4.0**, the voice of a named LibriVox reader, credited
- WAV in memory only, `no-store`, played once and discarded; no caches; no voice cloning. Credits go in docs and an in-app "About the voices" note.

**Not completed for the hackathon:** mandi prices, district yield, crop type, irrigation and water, P/K and measured soil tests, weather forecasts, field-level claims, validated trends, and any advice.

## 6. Acceptance criteria
- **AC1 Village (proposed):** The farmer names a village by voice, or picks it from a large-button list. Field size, map drawing and location permission are never requested. The village is confirmed through the read-back.
- **AC2 Voice (proposed):** A Hindi, English or mixed spoken question is transcribed locally on the AgriWise PC. **Before C1**, the phone shows an "I heard" screen with the exact words heard (or typed), the village (the fictional Sample village in the demo) and the reply language, which the farmer can switch. The farmer chooses Confirm, Try again, or Type or correct. Low-confidence transcripts are marked, never silently accepted, and speech is never translated. Unsupported questions show the heard words and a plain explanation of what AgriWise can answer, and nothing is sent to the API. Typing works as a fallback.
- **AC3 Evidence (proposed):** Every answer states the image date (labelled "sample date" in demo mode), "village area, not your field", that it includes trees and other land, and that it does not show crop growth or health. The source, source ID, raw NDVI, cloud cover and coverage are available only under optional source details, not in the main spoken answer.
- **AC4 Real data (MVP target, proposed):** At least one real Sentinel-2 image of a village area is retrieved and NDVI is calculated over that area. The scene ID (or the strongest available identifier) and the image date are recorded. This depends on later satellite provider approval and village boundary-source approval.
- **AC4a No unvalidated categories (proposed):** Answers use no greenness categories (such as low/moderate/high) and make no image-to-image comparisons until those are validated.
- **AC5 Demo labelling (proposed):** The demo village and every synthetic value are labelled as fictional sample data, spoken and on screen, on every API response and log entry that mentions them. Demo data is never presented as satellite data.
- **AC6 Missing data:** When evidence is missing, stale, cloudy or insufficient, the answer says so and does not guess.
- **AC7 Safety:** No answer prescribes pesticide, fertilizer or irrigation actions from satellite indicators.
- **AC8 Deterministic answers:** The template produces a correct, evidence-grounded answer, and no LLM is called in the MVP. If the output checks fail, no answer text is shown.
- **AC9 Privacy:** Audio (input or output) and question text are never stored or logged. Generated speech audio is not stored or cached. Precise field coordinates and geometry never appear in logs. Any future change requires a separate decision.
- **AC10 Secrets:** No secrets appear in source code, logs, screenshots or Git history.
- **AC11 Keyless demo:** On a fresh clone with no keys, `docker compose -f docker-compose.yml -f compose.demo.yaml up --build` starts demo mode, with the DEMO MODE banner and demo labels visible.
- **AC12 Mode guard:** If `DATA_MODE` is missing or invalid, the API exits with a clear error and the web app shows "Service unavailable". Real-data mode never falls back to demo mode.
- **AC13 Session expiry:** All session data (field geometry, observations, answers and consent records) is purged 2 hours after the last farmer-initiated action. Health checks and background polling do not reset the timer. Delete my field removes the session data immediately.

Proposed consent criteria (status: Drafted):
- **AC14 C1 before village or question data (proposed):**
  - Nothing derived from the transcript (village or question) reaches AgriWise's API before C1. Only the audio reaches the local PC for transcription, under C3.
  - After C1 is agreed, the app sends the area (`/areas`) and then the confirmed question (`/answers`) directly. It does not call `/readback`; the pre-C1 "I heard" screen replaces the post-C1 server read-back.
  - The server rejects `/areas`, `/readback` and `/answers` (`CONSENT_REQUIRED`) without a current C1 record and a matching notice version (currently `c1-v4`).
  - The server records the declared confirmation time. It doesn't claim to verify an on-device action.
- **AC15 C1 for answers:** the server rejects `POST /answers` (`CONSENT_REQUIRED`) without a current C1. Question text is never stored or logged.
- **AC16 C2 satellite transfer:**
  - **Farmer-derived area information** means village or location information that comes from the farmer and is used to determine an area sent to a satellite provider. Other farmer choices, such as the interface language, are not farmer-derived area information and never trigger C2.
  - C2 and provider approval are both required before any farmer-derived area information is sent to a satellite provider.
  - **Operator-chosen fixed demo areas** need provider approval but no farmer C2, when all of these hold:
    - the operator chooses the area from public data
    - the operator sends it to the provider before, and separately from, any farmer session
    - no farmer request triggers a provider call.
  - In real-data mode, if farmer-derived area information would need a new observation and C2 is missing, no satellite call is made. The answer carries `EVIDENCE_NOT_SHARED` and no value.
  - Answers that need no satellite call aren't blocked.
- **AC17 C2 withdrawal:**
  - Deletes cached satellite observations and the answers derived from them from the session.
  - No further satellite calls are made.
  - The UI states that village-area data already sent to the provider can't be recalled.
- **AC18 C3 voice (proposed):**
  - **Client:** no microphone prompt and no recording before C3.
  - **Server:** rejects `/speech/transcribe` without C3.
  - Transcription happens on the AgriWise PC. Declining leaves typing fully working.
- **AC19 Spoken replies (proposed):**
  - Local synthesis, including read-backs, happens only when spoken replies are on. Otherwise `/speech/synthesize` is refused.
  - External synthesis would require all three: spoken replies on, the farmer's C4 consent, and project-owner approval of the provider and its data handling. No external speech service is approved.
  - Large-text replies are always complete.
- **AC20 Server enforcement:**
  - Direct API calls without consent:
    - `/areas` without C1 returns `CONSENT_REQUIRED`.
    - `/readback` without C1 returns `CONSENT_REQUIRED`.
    - `/answers` without C1 returns `CONSENT_REQUIRED`.
    - `/speech/transcribe` without C3 returns `CONSENT_REQUIRED`.
    - `/answers` in real-data mode without C2 makes no satellite call.
  - No provider is called in any of these cases.
- **AC21 Withdrawal of C1 or C3:**
  - Withdrawing C1 deletes the area, observations and answers.
  - Withdrawing C3 stops further recordings.
  - The notices state that data already sent can't be recalled.
- **AC22 Notice accuracy (proposed):**
  - The C3 notice states that the recording is turned into text on the AgriWise PC and is not sent to any outside service or stored.
  - The C1 notice states what AgriWise receives (the village and the confirmed question) and that data is deleted two hours after the last action in AgriWise, or on Delete my field, whichever comes first; that closing the app doesn't immediately delete it; and that background checks and polling don't reset the timer.
  - The C2 notice states that the village area, not the phone's location, is sent, and names a provider only after provider approval.
  - C4 is shown only if an external speech service is ever approved.
- **AC23 Consent records:**
  - Kept in session data only, with the type, notice version and timestamps.
  - Purged with the session.
  - Never logged with geometry.
- **AC24 Local speech (proposed):** The speech service has no outbound internet access at runtime, and no audio or text leaves AgriWise for speech processing.
- **AC25 Test data (proposed):** Speech evaluation keeps only aggregate metrics. Test audio and transcripts are never written, retained or logged.
- **AC26 Language (proposed):** The reply language is stated in the read-back and can be switched at any time by voice or tap.

## 7. Proposed pilot targets (not achieved outcomes)
- About 100 farmers across 2–3 villages (**proposed**).
- 70% regular use (**proposed**). "Regular use" must be defined before anything is measured. That definition is an open decision.

## 8. Open decisions
1. Google Earth Engine access registration and project classification: confirm noncommercial eligibility or select a commercial plan; confirm applicable quota, billing/cost and Copernicus dataset terms before any live fetch. No account/project has been created or authenticated for this repository.
2. ~~Village boundary source and licence for a real demo area.~~ **Resolved 2026-11-29:** an approximate 1.5 km × 1.5 km demo square around the GeoNames point for **Padhāna (ID 9978709; 29.81634, 76.95709)**, Nilokheri, Karnāl District, Haryana. It is not an official boundary (section 5d). GeoNames' terms were verified: free, CC BY, credit with a link. ~~Bir Naraina~~ was dropped because it has no GeoNames entry. The fictional "Sample village" demo stays as well.
3. ~~Local speech-to-text model choice (proposed first candidate: Whisper models through faster-whisper; AI4Bharat models are second-round).~~ **Resolved 2026-11-29:** Qwen3-ASR-0.6B with automatic language detection is the sole MVP engine (decision log; section 5b). Whisper is superseded and kept for rollback only. Still open: Hindi word accuracy, and whether to evaluate a larger model.
4. ~~Local text-to-speech deferred.~~ **Resolved 2026-11-29: reopened as optional local TTS with Piper** (section 5e; decision log). The full text answer is always shown. Licence findings are in section 5c.
5. Docker GPU access on the development PC, and model speed on CPU and GPU (unverified).
6. Validation method and owner for the quality thresholds and any greenness categories.
7. Comparability rule for image-to-image comparisons (deferred).
8. A fluent Hindi reviewer for notices, read-backs and answers.
9. HTTPS for phone microphone testing over Wi-Fi, or a PC-browser-only demo. Browsers allow microphone access only in a secure context; `localhost` is treated as secure, but a phone connecting to the PC over the network is not.
10. Git remote and public repository (local Git is approved; see the decision log), and merge checks if approved.
11. API endpoint names and contracts (proposed in ARCHITECTURE.md section 5).
12. Phase names and order (proposed in section 5).
13. Definition of "regular use" for the pilot metric.
14. Production hosting (Docker Compose covers Round 2 local startup only).

Resolved items are listed in the decision log (section 10).

## 9. Risks
| Risk | Impact | Mitigation (proposed) |
|---|---|---|
| Sentinel-2 access not granted | MVP target missed | Pursue access early; keep a labelled demo fallback |
| Cloud cover over the village area | No usable observation | State clearly when no usable observation exists |
| Local speech recognition is weak on mixed Hindi-English | Wrong question or village | Read-back confirmation; village button list; typing fallback; evaluate several models |
| Wrong language detected | Reply in the wrong language | Language stated in the read-back; switch by voice or tap |
| Local models are slow on CPU, or Docker can't use the GPU | Slow replies | Measure on both; choose the model size by result |
| A model or voice licence forbids redistribution | Can't ship it in a public repository | Check licences before downloading; keep weights out of Git |
| Farmers read a village average as their field, or as crop health | Misleading answer | Every answer says "village area, not your field" and "not crop growth or health" |
| Template answers feel rigid | Lower usability | Review Hindi/English templates with sample questions; follow the wording rules in GUARDRAILS.md section 9 |
| Hackathon time limit | Incomplete journey | One journey only; stretch scope deferred |
| Connectivity in rural areas | Slow or failed requests | Lightweight UI; clear error states |

## 10. Decision log
Record a decision as Approved only when the user explicitly approves it in chat. Record the date and the decision. Do not attribute approval to "the team" without that evidence.

This log is the source of approval status for the whole project. "Approved" here means an approved planning decision. It does not mean the decision is implemented or verified. Docker Compose behaviour, in particular, is unverified.

| Date | Decision | Status | Evidence |
|---|---|---|---|
| 2026-11-28 | Create the four documents: CLAUDE.md, PLAN.md, ARCHITECTURE.md, GUARDRAILS.md | Approved (file creation only) | User authorized creating these four files in chat. The content is not yet approved; see Phase 0. |
| 2026-11-28 | Platform: mobile-first web app with optional PWA installation; no offline-intelligence promise | Approved | User approved in chat (platform only) |
| 2026-11-28 | Demo mode is selected only by the project owner or operator through explicit deployment configuration, never by the farmer. All demo content is visibly labelled. In real-data mode, provider failure returns unavailable or error, with no automatic switch to demo. Keyless local startup may use explicitly configured demo mode with the label visible. | Approved (refined by the next row) | User stated this decision in chat |
| 2026-11-28 | Every deployment must explicitly configure real-data mode or demo mode; there is no implicit default. The keyless local Docker Compose setup may explicitly configure demo mode with a visible demo label. In real-data mode, provider failure returns unavailable or error and never switches to demo mode automatically. Only the owner or operator controls the mode, through deployment configuration; the farmer cannot change it in the app. | Approved | User stated this decision in chat and confirmed it was Approved |
| 2026-11-28 | Docker Compose is a confirmed Round 2 local-startup requirement, including the option for the keyless local setup to explicitly use demo mode with a visible label. This does not decide production hosting (open decision 14). | Approved | User confirmed this in chat |
| 2026-11-28 | Real field geometry is session-only, with an inactivity expiry | Approved | User approved in chat |
| 2026-11-28 | Expiry: session data (field geometry, observations, answers and consent records) is deleted two hours after the farmer's last action, or when they tap Delete my field, whichever comes first. Closing the app does not immediately delete it; background checks and polling do not reset the timer. | Approved | User approved in chat |
| 2026-11-28 | Separate C3 (speech-to-text) and C4 (text-to-speech) opt-ins, each requested the first time that feature is used and each withdrawable on its own | Approved | User approved in chat. Would be refined by the "Synthesis gate" row below if that row is approved. |
| 2026-11-28 | Map: a licensed bundled demo-area map, on condition that the licence permits bundling and redistribution with attribution. If the check fails, stop and present alternatives; no automatic switch to another source. | Approved (conditional) | User approved in chat |
| 2026-11-28 | D1 stack: React + Vite + TypeScript frontend; FastAPI (Python) backend; Shapely, rasterio and NumPy for geospatial work | Approved | User approved in chat |
| 2026-11-28 | D2 session storage: in-memory, purged as described in the expiry row. No database. | Approved | User approved in chat |
| 2026-11-28 | D3 file structure: the approved starting tree, plus `compose.demo.yaml`, `compose.real.yaml` and a gitignored `config/real.env` (B2) | Approved | User approved in chat |
| 2026-11-28 | D4: map placeholder until the licence is verified and approved; all demo data visibly labelled | Approved | User approved in chat |
| 2026-11-28 | D5 mode startup: the base compose file does not set `DATA_MODE`. Demo mode uses `compose.demo.yaml`, which loads `config/demo.env`. Real-data mode uses `compose.real.yaml`, which loads `config/real.env`. No implicit default and no automatic fallback. Unverified. | Approved | User approved in chat |
| 2026-11-28 | D6 LLM: template-only for the MVP | Superseded 2026-11-29 (local LLM after C1; see below) | User approved in chat |
| 2026-11-28 | D7 consent: the C1 and C2 drafts are the design basis. No real C2 notice is shown and no field data goes to a real provider until that provider and its data handling are approved. | Approved | User approved in chat. Would be superseded by the village-area consent rows below if they are approved. |
| 2026-11-28 | Network boundary: only `api/app/providers/` makes outbound calls to external services. The frontend client and backend routes talk only to AgriWise's own services. | Approved | User approved in chat |
| 2026-11-28 | B3: first milestone scope as in section 5a, with acceptance AC11–AC13 | Approved | User approved in chat |
| 2026-11-28 | B4: demo observation values are synthetic, labelled "Sample values – not from satellite imagery", with fixture IDs | Approved | User approved in chat |
| 2026-11-28 | B5: the sample polygon is a placeholder not linked to any farmer, labelled "Sample field – not your land" | Approved | User approved in chat. Superseded by the "Sample village (fictional)" fixture if the village-area rows below are approved. |
| 2026-11-28 | B6 Git: local use, with every Git action separately approved. Remote and public repository decided later. | Approved | User approved in chat |
| 2026-11-28 | B7 owner split: A = frontend, voice, video and deck; B = API, geospatial, Compose and repository | Approved | User approved in chat |
| 2026-11-28 | If the template output checks fail, no answer text is shown ("Answer could not be prepared", with the evidence labels). Implementation and runtime behaviour are unverified. | Approved | User approved in chat |
| 2026-11-28 | MVP privacy rules: audio and question text are never stored or logged, and generated speech audio is not stored or cached. Any future change requires a separate decision. | Approved | User approved in chat |
| 2026-11-28 | MVP target: village-area NDVI from at least one real, dated Sentinel-2 image; depends on satellite provider approval and village boundary-source approval. Replaces the field-level target. | Awaiting approval | Approved in principle in chat; not yet recorded as Approved |
| 2026-11-28 | No field size, boundary drawing or location permission in the first journey; village by voice only when needed | Approved | User approved in chat (D1) |
| 2026-11-28 | Hindi, English and mixed speech; fallible language detection with read-back confirmation and an always-available switch | Approved | User approved in chat (D1) |
| 2026-11-28 | Local speech processing on the AgriWise PC; speech service internet-disabled at runtime, reachable internally by the API | Approved | User approved in chat (D1) |
| 2026-11-28 | No crop health, disease, irrigation, standing water, weather or mandi claims | Approved | User approved in chat (D1) |
| 2026-11-28 | No unvalidated greenness categories; thresholds unvalidated; image comparisons deferred | Approved | User approved in chat (D1) |
| 2026-11-28 | Raw NDVI only under optional source details; demo village and every synthetic value labelled fictional sample data | Approved | User approved in chat (D1) |
| 2026-11-28 | Speech evaluation keeps aggregate metrics only; test audio and transcripts are never written, retained or logged | Approved | User approved in chat (D1) |
| 2026-11-28 | Development PC: RTX 5080, 32 GB RAM, Intel Core Ultra 7 265K (stated by the user); Docker GPU access and model speed unverified | Awaiting approval | Stated by the user in chat |
| 2026-11-28 | Consent order: C3 before recording, covering audio sent to the local PC; C1 before anything derived from the transcript reaches the API; C2 before any satellite transfer | Approved | User approved in chat (D1) |
| 2026-11-28 | Synthesis gate: local synthesis requires spoken replies on; external synthesis requires spoken replies on, the farmer's C4 consent, and project-owner approval of the provider and its data handling | Approved (dormant: text-to-speech deferred, 2026-11-29 row below) | User approved in chat (D1) |
| 2026-11-29 | Speech-to-text for the hackathon MVP: **Qwen3-ASR-0.6B is the sole engine**, with automatic language detection. The selected language controls only the interface and reply language. Whisper is never called in the MVP flow; its container is stopped, and its image, model and code are kept for rollback. Comparison mode is off. Supersedes the earlier Whisper/faster-whisper first candidate (open decision 3; section 5b, Stage 1). | Approved | User instructed in chat |
| 2026-11-29 | Local voice demo milestone (section 5b): **Verified**, scoped to the Qwen speech-to-text demo with text-only replies. Real satellite data and village boundaries are excluded and unchanged. | Verified | 99 API tests passed (temporary container, networking disabled); the web image built offline including the type-check; the user reported in chat that the browser check passed. Known limitation: some Hindi words are misrecognized. |
| 2026-11-29 | *(Superseded later on 2026-11-29: TTS reopened as optional local Piper, section 5e.)* Hackathon MVP replies are **text-only**; text-to-speech is deferred and needs a future decision. No voice is downloaded or integrated. The existing behaviour stays: `/speech/synthesize` returns `TTS_UNAVAILABLE` and health reports text-to-speech as `unavailable`. Reason: no candidate had both clear reuse terms and known acceptable CPU performance (section 5c). | Approved | User confirmed in chat |
| 2026-11-29 | Real-data demo area: an approximate 1.5 km × 1.5 km square around the public GeoNames point for ~~Bir Naraina~~ **Padhāna (GeoNames ID 9978709; 29.81634, 76.95709)**, Nilokheri, Karnāl District, Haryana (credit GeoNames, CC BY 4.0). Not an official boundary. Never a farmer's location. Always identified by ID, not name, because a second Padhāna (9892054) exists in Karnāl District. | Approved | User chose it in chat. Bir Naraina was replaced after it was found to have no GeoNames entry; Padhāna was verified on GeoNames on 2026-11-29 (section 5d). |
| 2026-11-29 | D6 superseded: a **local LLM** (llama.cpp + Qwen3-4B GGUF, or 1.7B if 4B is too slow) interprets questions **on the server after C1** and explains only registry tool output, with a code checker and the template as fallback. No cloud AI. | Approved | User approved in chat (section 5e) |
| 2026-11-29 | TTS reopened: **optional local Piper** (engine GPL-3.0-or-later; voices `hi_IN-priyamvada-medium` CC BY-NC-SA 4.0, educational use, and `en_GB-cori-medium` CC BY 4.0), credits documented, no caching, no voice cloning, full text always shown | Approved | User approved in chat (section 5e) |
| 2026-11-29 | Scope: **sourced factual data** may be shown: NDVI, land-cover share (WorldCover 2021), modelled SoilGrids estimates, coarse regional past weather (NASA POWER), and two NDVI dates side by side (not a validated trend). Still excluded: advice, forecasts, field-level claims and causal claims. Mandi prices and district yield stay **unavailable** until their sources and access are verified. | Approved | User approved in chat (section 5e) |
| 2026-11-29 | Additional providers, **operator-only fetch**: ESA WorldCover (AWS bucket `esa-worldcover`), ISRIC SoilGrids WCS (maps.isric.org), NASA POWER daily point API | Approved | User approved in chat after read-only licence and access checks (section 5e) |
| 2026-11-29 | Imagery is fetched once by the operator; only a small JSON observation is saved; no provider calls at demo time | Approved | User chose in chat (section 5d) |
| 2026-11-29 | Image selection: last 60 days, scene cloud cover ≤ 30%, newest image with at least 80% valid pixels over the square; otherwise "no usable observation". Stated rules, not validated. | Approved | User chose in chat (section 5d) |
| 2026-11-29 | No farmer C2 notice for the operator-fetched fixed demo area, since no farmer data reaches any provider. The GUARDRAILS/AC16 clarification was approved and applied on 2026-11-29 (AC16; GUARDRAILS §4, §7 and §11). | Approved (clarification applied 2026-11-29) | User chose in chat (section 5d) |
| 2026-11-30 | Google Earth Engine is the primary satellite provider for the one-off operator fetch, using `COPERNICUS/S2_SR_HARMONIZED`. The API stays offline and reads only the validated snapshot; Earth Search is no longer an active satellite source. Live use remains contingent on access registration, eligibility/plan, quota, cost and dataset terms confirmation. | Implemented offline; live setup pending | Requested integration |
| 2026-11-29 | Keep the fictional Sample village demo (the default keyless start) alongside a separate, explicit real-data mode, with no automatic fallback | Approved | User chose in chat (section 5d) |
