# AgriWise (Round 2 prototype)

Skeleton milestone only (PLAN.md section 5a). No field drawing, consent screens, voice or answers yet.

## Run

The mode must always be chosen explicitly. There is no default.

| Mode | Command |
|---|---|
| Demo (keyless) | `docker compose -f docker-compose.yml -f compose.demo.yaml up --build` |
| Real-data | `docker compose -f docker-compose.yml -f compose.real.yaml up --build` (needs a local `config/real.env`; exits until a satellite provider is approved) |

Open http://localhost:8088. Host port 8088 maps to the web container's internal port 8080. The API listens on port 8000 inside the Compose network only. In demo mode, a DEMO MODE banner is shown on every screen.

With no mode, or an invalid one, the API exits with an error and the web app shows "Service unavailable".

## Tests

```
docker compose -f docker-compose.yml -f compose.demo.yaml run --rm api python -m pytest
```

## Limitations

- Demo data is sample data and never meets the real-data target.

## Real satellite data

Google Earth Engine is AgriWise's primary satellite provider. The operator-only fetch uses
`COPERNICUS/S2_SR_HARMONIZED` (Sentinel-2 Level-2A harmonized surface reflectance), masks SCL
no-data/defective pixels, cloud shadow, medium/high cloud and cirrus, and saves only validated
area statistics and required `Contains modified Copernicus Sentinel data [year]` credit. The API
and farmer questions read that saved snapshot offline; they never call Google. Demo mode remains
fictional and separate.

No Earth Engine credentials, Cloud project, billing account, or authentication configuration are
kept in this repository. Before an operator runs the fetch, they must confirm the project's access
registration, whether this use is noncommercial or needs a commercial plan, its applicable quota,
and any resulting cost/billing. Do not assume AgriWise qualifies for unpaid use.

As checked on 2026-11-30, Google requires a Cloud project with the Earth Engine API enabled and
registered for commercial or noncommercial use; noncommercial registration includes an eligibility
questionnaire. Verified noncommercial projects currently have tiered monthly EECU quotas (the
Community tier is 150 EECU-hours; higher tiers have additional conditions), while commercial use
requires a paid configuration and can incur Cloud charges. The dataset itself is subject to the
[Copernicus Sentinel Data Terms and Conditions](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED).
See Google's official [access requirements](https://developers.google.com/earth-engine/guides/access),
[noncommercial eligibility](https://earthengine.google.com/noncommercial/),
[noncommercial tiers](https://developers.google.com/earth-engine/guides/noncommercial_tiers), and
[commercial transition guidance](https://developers.google.com/earth-engine/guides/transition_to_commercial).

When this operator fetch is authorized, it also exports a modest cloud/shadow-masked natural-color
`B4/B3/B2` PNG from the same accepted Sentinel-2 scene as the snapshot metrics. It is saved beside
the snapshot and served locally by AgriWise; the browser never contacts Earth Engine or remote tiles.
- The map is a placeholder until the bundled map licence is verified.
- Session data is held in memory only and is deleted two hours after the last farmer action, on Delete, or on restart.

## My farm: profile, fields and field dashboard

- **Profile:** optional display name, interface language and spoken-reply language (`GET/PUT /profile`).
- **Fields:** up to 5 named fields, with the crop as the farmer reports it (`/fields`). Each field sits in the
  approved approximate area. An outline (GeoJSON Polygon) is optional, must be explicitly confirmed, is
  validated, and is never sent to any provider.
- **Dashboard:** `GET /fields/{id}/dashboard` shows:
  - the satellite view: image date, NDVI with a plain description, cloud and valid-pixel quality, source,
    credit and limitations
  - a schematic area map
  - observation history: dated values side by side, not a trend
  - an area report, everything unavailable with its reason, and all credits
- **Satellite status:** `GET /satellite/status` reports readiness without any credentials.
- **Coverage:** every reading describes the whole approximate area, never the field.
- **Privacy:** profile and field data are session memory only and are deleted with the session.
- **Demo and real mode are never mixed:**
  - Demo dashboards show only the fictional fixture, labelled "Simulated example".
  - Real dashboards show only the validated snapshot. A missing Earth Engine observation is shown as
    unavailable with the reason. There is never a sample substitute.

### Running the Earth Engine fetch (operator)

The API and browser never call Earth Engine or hold credentials. The operator fetch needs:

1. A Cloud project registered for Earth Engine (noncommercial eligibility or a commercial plan), with the
   Earth Engine API enabled. Confirm its quota tier, any billing, and the Copernicus Sentinel terms first.
2. Operator sign-in outside the repository: `earthengine authenticate`, or a service-account key file named
   by `GOOGLE_APPLICATION_CREDENTIALS`.
3. `AGRIWISE_EE_PROJECT=<project id>` set in the operator's environment. The fetch refuses to run without it.
4. A rebuild of the fetch image with the network on (`docker build -t agriwise-fetch:local fetch`); the current
   local image predates `earthengine-api`.
5. An offline readiness check that prints only yes/no facts: `python fetch_snapshot.py --preflight`.
6. The fetch itself, run with the network on. It writes the validated snapshot and the static true-colour PNG
   next to it, both of which the API serves.

## Live mandi prices (real-data mode)

- **Source:** Agmarknet daily mandi prices via data.gov.in, published by the Ministry of Agriculture and
  Farmers Welfare (resource `9ef84268-d588-465a-a308-a864a43d0070`). Licence: Government Open Data
  License – India.
- **Provider:** `api/app/providers/market/datagov.py` sends one FIXED request: Haryana; the Karnal, Kurukshetra,
  Panipat and Kaithal districts around Padhāna. The crop or mandi a farmer names is matched locally and is never
  sent. Results are cached for 30 minutes.
- **What is shown:** every price row shows its market, district, crop and variety, its own arrival date and how
  old it is. Rows older than 7 days are dropped, and prices are never called "today's" unless dated today.
- **Unit:** the API response does not state the unit. The app says ₹ per quintal, Agmarknet's published unit,
  and labels it as such.
- **API key:** read from `DATAGOV_API_KEY`, loaded from the git-ignored `config/datagov.env` by
  `compose.live-snapshot.yaml`. That file currently holds data.gov.in's public sample key, which is limited to
  10 records per request and rate-limited. Replace it with your own free key from data.gov.in for reliable use.
- **Demo mode** never shows live prices.

## Real-data sources (status 2026-11-30)

| Data | Source | Resolution and coverage | Status |
|---|---|---|---|
| Satellite NDVI, two dates | Google Earth Engine `COPERNICUS/S2_SR_HARMONIZED` (tiles mosaicked) | Approximate 1.5 km square, 10/20 m pixels | Operator snapshot |
| Natural-colour image | Same scene, B4/B3/B2, cloud and shadow masked | Same square | Operator snapshot (`staging/satellite-padhana.png`) |
| Land cover | ESA WorldCover v200 (2021) via Earth Engine; class names read from the map's metadata | 10 m, same square; map year 2021 | Operator snapshot (v2) |
| Modelled soil | ISRIC SoilGrids 2.0 | 250 m model, 0–5 cm | Operator snapshot |
| Past weather | NASA POWER | About a 50 km grid, last 30 days | Operator snapshot |
| Forecast | Open-Meteo, ECMWF IFS 0.25° (free, no key; CC BY 4.0; non-commercial terms) | About a 25 km grid cell, 7 days | Live in the API (`/weather/forecast`) |
| Mandi prices | Agmarknet via data.gov.in | Markets in four districts, rows up to 7 days old | Live in the API (key required) |
| Irrigation log and lab soil tests | The farmer's own entries (form or CSV) | One field | Session memory only, labelled "entered by you" |
| Crop calendar | None verified | — | Unavailable: no citable official Haryana calendar could be reached |
| District yield | data.gov.in district dataset ends in 2012 and states no units | — | Unavailable |

## Profiles, storage and saved questions

- **Several farmer profiles per session** (for example, a shared family phone). Each has its own fields,
  readings, change log and saved questions. Switch or add profiles in **Profile**.
- **Storage is session-only, as approved:** everything is deleted 2 hours after the last action, on Delete,
  on server restart, or when C1 is withdrawn.
  - **Download my data** saves a JSON backup on the farmer's own device.
  - **Restore from file** re-validates every value through the API (all-or-nothing).
  - There is no server database or login. Longer server retention would need a new retention decision.
- **Saved questions (consent C5, `question_history`, notice `c5-v1`) are opt-in only:**
  - A question is saved only when C5 is current and the farmer has turned saving on.
  - Saved items stay in session memory and are never logged or sent anywhere.
  - Withdrawing C5 deletes them immediately.
  - This is the one exception to "question text is never stored".
- **Field boundaries** are drawn on the validated Sentinel-2 image of the approved square, so no map service is
  needed. They are stored only in the session and never sent to Earth Engine or any provider. Satellite, weather and
  soil values remain area-level whether or not a boundary exists.
