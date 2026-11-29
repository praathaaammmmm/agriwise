# GUARDRAILS.md — AgriWise

This file governs evidence, satellite interpretation, agricultural safety, privacy, secret handling and AgriWise wording. It does not govern operational permissions or project boundaries; CLAUDE.md does. User instructions in chat always take precedence over this file. If this file conflicts with another project document, stop and ask the user (see the document authority section in CLAUDE.md).

## 1. Evidence integrity
- Never invent satellite values, soil measurements, field details, model scores, dates, sources or farmer feedback.
- Every observation keeps:
  - its field ID
  - its source
  - a source identifier: the scene ID is required whenever the source provides one; otherwise, the strongest available source identifier. Demo observations use a stable demo fixture or record ID, marked as demo.
  - its observation date (always required)
  - its quality information, such as cloud fraction and quality flag
  - its provenance (`real` | `demo`)
- Provenance travels end to end: provider → store → API → UI → spoken answer → logs.
- Answers may only cite observations that were actually retrieved or loaded.

## 2. Sample and demo data
- Label sample data wherever it appears: UI badge, spoken answer, API field, logs and screenshots.
- Demo data never satisfies the real-data MVP target and is never described as real satellite analysis.
- Real and demo data are never mixed in a single answer without a label on each.
- Every deployment must explicitly configure either real-data mode or demo mode. There is no implicit default.
- Only the project owner or operator controls the data mode, through deployment configuration. The farmer cannot change it in the app.
- The app visibly labels all demo content.
- In real-data mode, a provider failure returns an unavailable or error state. It never switches to demo mode automatically.
- The keyless local Docker Compose setup may explicitly configure demo mode, with the demo label visible.

## 3. Satellite interpretation
- **NDVI** shows vegetation greenness, or a change in it. It does **not** prove:
  - disease
  - nutrient deficiency
  - exact soil moisture
  - irrigation need
  - yield
- **Radar backscatter** (Sentinel-1, stretch scope) is **not** an exact soil-moisture reading or a disease diagnosis.
- Always state the observation date and its quality.
- If evidence is missing, stale, cloud-obscured or insufficient, say so clearly. Never fill gaps with guesses.
- A village-area NDVI average includes crops, trees, settlements and other land. Always say it describes the village area, not a field (proposed).
- One image is one moment. Never describe it as crop growth or crop health (proposed).
- Use no greenness categories and no image-to-image comparisons until they are validated. Quality thresholds are unvalidated settings, not rules (proposed).
- **Exception (Approved 2026-11-29):** two NDVI values from different image dates may be shown **side by side, each with its date, value and quality**, and the arithmetic difference. They must never be described as a trend, improvement, decline or crop change, and no cause may be suggested.
- **Other data types (Approved 2026-11-29):** show each value with its source, date and resolution, and label its nature:
  - **land cover:** "ESA WorldCover 2021 map, not current"
  - **soil:** "SoilGrids modelled estimate, 250 m, not a soil test"; phosphorus and potassium are unavailable
  - **weather:** "NASA POWER coarse regional past weather"; never a forecast.
  Data types without an integrated, verified source (currently mandi prices, district yield, crop type, irrigation/water, measured soil tests, forecasts) are stated as **unavailable**. Their values are never estimated or invented.
- Raw NDVI appears only under optional source details, not in the main spoken answer (proposed).

## 4. Village areas (proposed)
- The first journey uses a village name, given by voice or picked from a list. It never asks for field size, a drawn boundary or location permission.
- Village-area answers are not field-specific and must say so.
- Village boundaries are approximate and are not land-ownership boundaries. They come only from an approved, licensed source. An operator-chosen demo area may instead be an approximate square drawn around an approved public point (such as a GeoNames place point), and must be labelled as approximate and not an official boundary.
- Fictional demo data is labelled "Sample village (fictional)", and every synthetic value is labelled fictional sample data. It is never presented as satellite data.
- Ask for confirmation whenever the village or another critical detail is unclear.

## 5. Agricultural safety
- Do not prescribe pesticide, fertilizer or irrigation actions based on satellite indicators alone.
- It is acceptable to suggest checking the field in person or consulting a local extension officer or Krishi Vigyan Kendra (KVK).
- Out of scope: disease diagnosis, exact irrigation prescriptions, yield prediction.
- The MVP gives no advice: no crop health or disease judgement, no irrigation, fertilizer or pesticide recommendation, no weather forecast, no yield prediction, and no field-level or causal claim. It says so plainly. *(Updated 2026-11-29: sourced factual data may be reported under §3; advice remains out.)*

## 6. Language model use
- **Local only (Approved 2026-11-29):** the LLM runs on the AgriWise PC on an internal-only network. No cloud AI. Prompts, question text and outputs are never logged, stored or cached (the server runs with logging disabled). It receives the question only after C1.
- Its two roles are to interpret the confirmed question into a fixed schema of data types, and to explain the data registry's output. It never chooses or fetches data itself.
- An LLM may only explain retrieved, structured evidence.
- It must not invent measurements, sources, dates or unsupported recommendations.
- Output checks: any number or date in the answer must match the evidence, and the provenance and limitations must be present.
- A deterministic template fallback must produce a valid answer when the LLM is unavailable or fails its checks.

## 7. Privacy: audio, transcripts and field location
**Audio and transcripts**
- Never store or log audio, whether it is the farmer's recording or generated speech.
- Never store or log question text, whether typed or transcribed. It is used only in request memory for the current answer. Any future change requires a separate decision.
- The farmer must be able to review and correct the transcript before it is used.
- Generated speech audio is streamed for the current response only. It is not stored or cached. Any future change requires a separate decision.

**Field location and geometry**
- Collect only the location and geometry the journey needs.
- Restrict access to stored field geometry to the components that require it.
- Never put precise coordinates or geometry in logs, error messages or screenshots.
- Deletion and retention: session data (field geometry, observations, answers and consent records) is deleted two hours after the farmer's last action, or when they tap Delete my field, whichever comes first (Approved; see the PLAN.md decision log). Closing the app does not immediately delete it; background checks and polling do not reset the timer. The C1 notice must say so.
- Sending field geometry, coordinates or other **farmer-derived area information** (village or location information from the farmer used to determine an area sent to a provider) to any external service needs both **provider approval** and the farmer's **C2 consent**. Operator-chosen fixed demo areas follow the rule under "Operator-chosen demo areas" below.

**Provider approval and farmer consent**
- **Provider approval:** the project owner approves a specific external provider and its data handling. Without it, no data is sent to that provider and its consent notice is not shown.
- **Local model approval (proposed):** the project owner approves each local speech model or voice after licence and quality checks, before use.
- **Farmer consent (proposed wording basis):** the farmer agrees in the app, before the processing or transfer it covers:
  - **C3**, before any recording: "Your recording is sent to the AgriWise PC and turned into text on that PC. It is not sent to any outside service and is not stored or logged." C3 covers the audio reaching the local AgriWise PC before C1.
  - **C1**, before anything derived from the transcript (village, read-back or question) reaches the API: "AgriWise will receive the village you name and your confirmed question, to prepare a read-back and an answer about the village area. Question text is never stored or logged." Plus the retention sentence. *(When the local LLM is enabled, the C1 notice must also say that a language model on the AgriWise PC reads the question to understand it, and that nothing is sent outside.)*
  - **C2**, before any farmer-derived area information is sent to a satellite provider: "The village area — not your phone's location — is sent to [approved provider] to find an image." Other farmer choices, such as the interface language, never trigger C2.
  - **C4**, dormant: required only if an external speech service is ever approved: "Your reply text is sent to [provider] to make speech. You can stop this at any time."
- A browser permission, such as microphone access, is never treated as farmer consent.
- Not storing data does not remove the need to disclose a transfer and obtain farmer consent first.
- Consent is enforced on the server as well as in the client. The server enforces consent records and declared metadata. It does not claim to verify on-device actions such as a confirmation tap.
- Declining C2 never blocks answers that need no satellite transfer. Declining C3 keeps typing available. Turning spoken replies off keeps large-text replies complete.
- Withdrawal: withdrawing C1 deletes the area and its derived data. Withdrawing C2 deletes cached satellite observations and the answers derived from them, and stops further satellite calls. Withdrawing C3 stops further recordings. Data already sent to a provider cannot be recalled by AgriWise, and the notices must say so.

**Operator-chosen demo areas**
- A fixed demo area chosen by the operator from a public place name and fetched by the operator before the demo contains no farmer data. It needs provider approval, but no farmer C2.
- No farmer request may trigger a provider call for it.
- Its coordinates are never logged (see "Logs").
- Every answer that uses it states:
  - that it is an **approximate 1.5 km × 1.5 km square drawn around the public GeoNames point for the village, not an official village or land boundary**
  - the **image date**
  - the Copernicus credit, exactly: **"Contains modified Copernicus Sentinel data [Year]"**, where [Year] is the year of the Sentinel image used
  - the GeoNames credit: **"Village location: GeoNames ([link to the village's GeoNames page]), CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)"**. For the current demo area: https://www.geonames.org/9978709/padhana.html (Padhāna, ID 9978709). Always identify it by ID, since another Padhāna exists in Karnāl District.
  - the credit for every other source used, e.g. ESA WorldCover, ISRIC SoilGrids (Poggio et al. 2021) and NASA POWER (its acknowledgement text)
- If a farmer's own village or location is ever used to choose an area sent to a provider, C2 applies in full.

**Spoken replies (proposed; local Piper approved 2026-11-29)**
- Approved local voices: Piper `hi_IN-priyamvada-medium` (CC BY-NC-SA 4.0, educational, non-commercial use) and `en_GB-cori-medium` (CC BY 4.0, a named LibriVox reader). Both are credited in the docs and in the app. No voice cloning. Generated audio is in memory only, played once and never cached. The full text answer is always shown.
- Spoken replies are a farmer setting: asked once, changeable at any time. Speaking aloud may be heard by people nearby.
- Local synthesis, including read-backs, requires spoken replies to be on.
- External synthesis requires all three: spoken replies on, the farmer's **C4 consent**, and **project-owner approval of the provider and its data handling**.

**Speech test data (proposed)**
- Speech test recordings come only from consenting team members. Audio and transcripts are discarded after the aggregate metrics are calculated, and are never written, retained or logged. Only aggregate results (accuracy, timing) are kept.

**Logs**
- Logs contain no audio, no transcripts, no precise coordinates or geometry, and no personal data.

## 8. Secrets
- Keep secrets out of source code, logs, screenshots and Git history.
- Load credentials only from runtime environment or config.
- Claude never reads `.env` files or prints secret values.

## 9. Response wording
| Use | Avoid |
|---|---|
| "latest available observation" | "live", "real-time" (unless verified) |
| "greenness appears lower than …" | "your crop is diseased", "needs fertilizer" |
| "observed on <date>, <quality>" | undated values |
| "sample/demo data" | presenting demo values as real |
| "approximate field boundary" | "your land boundary" |
| "no clear observation is available" | guessed values |

Equivalent wording in Hindi and Hinglish must keep the same meaning and limitations.

## 10. Pilot claims
The pilot of about 100 farmers across 2–3 villages and the 70% regular-use target are **proposed targets**, not results. Do not report outcomes that were not measured. "Regular use" must be defined before it is measured.

## 11. Pre-demo checklist
Use this before any demo. Merge or review checks will be added only if a Git workflow is later explicitly approved.
- [ ] Every answer shows the source, source identifier, date, quality and real/demo label.
- [ ] Real-data answers show the approximate-area label, the image date, "Contains modified Copernicus Sentinel data [Year]" with the image's year, and the GeoNames credit with its link and CC BY 4.0.
- [ ] Demo data is labelled on every surface.
- [ ] No banned wording.
- [ ] No prescriptions from satellite indicators.
- [ ] The missing, stale and cloudy cases have been checked.
- [ ] The LLM-off fallback has been checked.
- [ ] No raw audio is stored, and no transcripts are persisted without approval.
- [ ] No generated text-to-speech audio is stored or cached.
- [ ] No precise coordinates or geometry appear in logs or screenshots.
- [ ] No secrets in code, logs or screenshots.
