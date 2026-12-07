import { useEffect, useState } from "react";
import { getForecast, type AreaSummary, type Forecast, type ForecastDay, type NdviDate, type SoilProp, type WeatherValue, type Language } from "../../api/client";
import { ndviSideBySide, periodDays, scale, sharePct, weatherMeasures } from "./area-core.js";
import { MandiPanel } from "./MandiPrices";

// Charts for validated real area data. Pure CSS/SVG; values come only from the API response.
// No imagery is drawn or generated here: the satellite picture is shown only by the API's validated PNG.

const T = {
  en: {
    title: "Live area data", real: "REAL DATA", fetched: "Fetched", ndvi: "Sentinel-2 greenness (NDVI)",
    cloud: "cloud", valid: "clear", pixels: "pixels", soil: "Soil — model estimates (SoilGrids)", weather: "Past weather (NASA POWER)",
    rain: "Rain", tmax: "Avg daily max", tmin: "Avg daily min", days: "days", unavailable: "Not available", noImage: "Satellite picture",
    credits: "Credits", scaleNote: "Bars use a fixed display scale; they are not ratings.",
  },
  hi: {
    title: "इलाके का असली डेटा", real: "असली डेटा", fetched: "प्राप्त", ndvi: "Sentinel-2 हरियाली (NDVI)",
    cloud: "बादल", valid: "साफ़", pixels: "पिक्सेल", soil: "मिट्टी — मॉडल अनुमान (SoilGrids)", weather: "पिछला मौसम (NASA POWER)",
    rain: "बारिश", tmax: "औसत अधिकतम", tmin: "औसत न्यूनतम", days: "दिन", unavailable: "उपलब्ध नहीं", noImage: "उपग्रह चित्र",
    credits: "श्रेय", scaleNote: "पट्टियाँ एक तय पैमाने पर हैं; ये रेटिंग नहीं हैं।",
  },
} as const;

const pct = (f: number) => `${Math.round(f * 100)}%`;

export function NdviCompare({ dates, lang }: { dates: NdviDate[]; lang: Language }) {
  const s = T[lang];
  return (
    <div className="ad-ndvi" role="group" aria-label={s.ndvi}>
      {ndviSideBySide(dates).map((d) => (
        <figure key={d.observed_at} className="ad-ndvi-col">
          <div className="ad-ndvi-track" aria-hidden="true"><div className="ad-ndvi-fill" style={{ height: `${scale(d.ndvi_mean, -1, 1)}%` }} /></div>
          <figcaption>
            <strong>{d.observed_at}</strong>
            <span className="ad-big">NDVI {d.ndvi_mean}</span>
            <span className="ad-muted">{pct(d.valid_pixel_fraction)} {s.valid} · {pct(d.cloud_fraction)} {s.cloud}</span>
            <span className="ad-muted">{d.pixel_count} {s.pixels} (20 m)</span>
          </figcaption>
        </figure>
      ))}
      <div className="ad-axis ad-muted" aria-hidden="true"><span>1</span><span>0</span><span>−1</span></div>
    </div>
  );
}

export function SoilBars({ props }: { props: SoilProp[] }) {
  return (
    <ul className="ad-bars">
      {props.map((p) => (
        <li key={p.key}>
          <div className="ad-bar-head"><span>{p.name}</span><strong>{p.value} {p.unit}</strong></div>
          <div className="ad-bar" aria-hidden="true"><div style={{ width: `${scale(p.value, p.axis_min, p.axis_max)}%` }} /></div>
          <div className="ad-muted ad-small">{p.depth} · {p.statistic === "Q0.5" ? "median (Q0.5)" : p.statistic} · axis {p.axis_min}–{p.axis_max}</div>
        </li>
      ))}
    </ul>
  );
}

export function WeatherPanel({ start, end, values, lang }: { start: string; end: string; values: WeatherValue[]; lang: Language }) {
  const s = T[lang];
  const m = weatherMeasures(values);
  const n = periodDays(start, end);
  return (
    <div className="ad-weather">
      <p className="ad-muted">{start} → {end}{n ? ` (${n} ${s.days})` : ""}</p>
      {m.rain && (
        <div className="ad-rain">
          <span className="ad-rain-drop" aria-hidden="true">💧</span>
          <div><strong className="ad-big">{m.rain.value} {m.rain.unit}</strong><div className="ad-muted ad-small">{s.rain} · {m.rain.statistic}</div></div>
        </div>
      )}
      {m.tmin && m.tmax && (
        <div className="ad-temp">
          <div className="ad-temp-track" aria-hidden="true">
            <div className="ad-temp-range" style={{ left: `${scale(m.tmin.value, 0, 45)}%`, width: `${scale(m.tmax.value, 0, 45) - scale(m.tmin.value, 0, 45)}%` }} />
          </div>
          <div className="ad-temp-labels">
            <span>{s.tmin}: <strong>{m.tmin.value} {m.tmin.unit}</strong></span>
            <span>{s.tmax}: <strong>{m.tmax.value} {m.tmax.unit}</strong></span>
          </div>
          <div className="ad-muted ad-small">0–45 °C · {m.tmax.statistic}</div>
        </div>
      )}
    </div>
  );
}

export function AreaDataPanel({ data, lang }: { data: AreaSummary; lang: Language }) {
  const s = T[lang];
  if (data.mode !== "real") return null;  // demo mode never shows this panel; no substitution
  const { ndvi, soil, weather, land_cover: lc } = data.sections;
  const credits = [ndvi?.credit, soil?.credit, weather?.credit, lc?.credit, data.area?.credit].filter(Boolean) as string[];
  // The real picture is shown only when the API has a validated image (it is not listed as unavailable).
  const hasImage = !!ndvi && !(data.unavailable ?? []).some((u) => u.data_type === "satellite_image");
  const latest = ndvi ? ndviSideBySide(ndvi.dates).slice(-1)[0] : null;
  return (
    <section className="ad-panel" aria-labelledby="ad-title">
      <div className="ad-head">
        <span className="ad-badge">{s.real}</span>
        <h2 id="ad-title">{s.title}</h2>
        {data.fetched_on && <span className="ad-muted">{s.fetched} {data.fetched_on}</span>}
      </div>
      {data.area && <p className="ad-muted">{data.area.label}</p>}
      <div className="ad-grid">
        {ndvi && (
          <div className="ad-card ad-card--satellite">
            <p className="ad-card-kicker">{s.real}</p>
            <h3>{s.ndvi}</h3>
            {hasImage && latest && (
              <figure className="ad-figure">
                <img className="ad-image" src="/api/satellite-image" alt={`Sentinel-2 natural-colour image of the approximate Padhāna area, ${latest.observed_at}`} />
                <figcaption className="ad-muted ad-small">{latest.observed_at} · Sentinel-2 natural colour (B4/B3/B2), clouds and shadows masked · {ndvi.credit}</figcaption>
              </figure>
            )}
            <NdviCompare dates={ndvi.dates} lang={lang} />
            <p className="ad-muted ad-small">{ndvi.source}</p>
            <ul className="ad-notes">{ndvi.notes.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
        )}
        {soil && (
          <div className="ad-card ad-card--soil">
            <p className="ad-card-kicker">SoilGrids</p>
            <h3>{s.soil}</h3>
            <SoilBars props={soil.properties} />
            <p className="ad-muted ad-small">{soil.source} · {s.scaleNote}</p>
            <ul className="ad-notes">{soil.notes.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
        )}
        {weather && (
          <div className="ad-card ad-card--weather">
            <p className="ad-card-kicker">NASA POWER</p>
            <h3>{s.weather}</h3>
            <WeatherPanel start={weather.period_start} end={weather.period_end} values={weather.values} lang={lang} />
            <p className="ad-muted ad-small">{weather.source}</p>
            <ul className="ad-notes">{weather.notes.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
        )}
        {lc && (
          <div className="ad-card">
            <h3>{lang === "hi" ? `ज़मीन का उपयोग (ESA WorldCover ${lc.map_year})` : `Land cover (ESA WorldCover ${lc.map_year})`}</h3>
            <LandCoverBar shares={lc.shares} />
            <p className="ad-muted ad-small">{lc.source}</p>
            <ul className="ad-notes">{lc.notes.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
        )}
        <ForecastPanel lang={lang} />
        {(data.unavailable ?? []).length > 0 && (
          <div className="ad-card ad-unavailable">
            <h3>{s.unavailable}</h3>
            <div className="ad-unavailable-list">
              {(data.unavailable ?? []).map((u) => (
                <div key={u.data_type} className="ad-empty">
                {u.data_type === "satellite_image" && <div className="ad-empty-image" aria-hidden="true">{s.noImage} — {s.unavailable}</div>}
                <p>{u.text}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
      <MandiPanel lang={lang} />
      {credits.length > 0 && (
        <details className="ad-credits"><summary>{s.credits}</summary><ul>{credits.map((c) => <li key={c}>{c}</li>)}</ul></details>
      )}
    </section>
  );
}

// Display axes for SoilGrids properties (chart scales only, not thresholds). Mirrors the API's SOIL_INFO.
const SOIL_AXES: Record<string, [string, number, number]> = {
  phh2o: ["pH (in water)", 0, 14], soc: ["Organic carbon", 0, 30], nitrogen: ["Total nitrogen", 0, 3],
  clay: ["Clay", 0, 100], sand: ["Sand", 0, 100], silt: ["Silt", 0, 100], cec: ["Cation exchange capacity (CEC)", 0, 40],
};

/** Soil properties from a real answer's data_used entry (values from the validated snapshot). */
export function soilPropsFromEntry(values: Record<string, unknown> | undefined): SoilProp[] {
  const props = (values?.properties ?? {}) as Record<string, { value: number; unit: string; depth: string; statistic: string }>;
  return Object.entries(props).filter(([, p]) => typeof p?.value === "number").map(([key, p]) => {
    const [name, lo, hi] = SOIL_AXES[key] ?? [key, 0, Math.max(1, p.value * 2)];
    return { key, name, value: p.value, unit: p.unit, depth: p.depth, statistic: p.statistic, axis_min: lo, axis_max: hi };
  });
}


const LC_COLORS: Record<string, string> = {
  "Tree cover": "#006400", Shrubland: "#ffbb22", Grassland: "#e3e34a", Cropland: "#f096ff", "Built-up": "#fa0000",
  "Bare / sparse vegetation": "#b4b4b4", "Snow and ice": "#f0f0f0", "Permanent water bodies": "#0064c8",
  "Herbaceous wetland": "#0096a0", Mangroves: "#00cf75", "Moss and lichen": "#fae6a0",
};  // ESA WorldCover's own palette (Map_class_palette)

export function LandCoverBar({ shares }: { shares: { class_name: string; fraction: number }[] }) {
  return (
    <>
      <div className="ad-stack" role="img" aria-label={shares.map((x) => `${x.class_name} ${sharePct(x.fraction)}`).join(", ")}>
        {shares.map((x) => <div key={x.class_name} style={{ width: `${x.fraction * 100}%`, background: LC_COLORS[x.class_name] ?? "#999" }} />)}
      </div>
      <ul className="ad-legend">
        {shares.map((x) => (
          <li key={x.class_name}><span className="ad-swatch" style={{ background: LC_COLORS[x.class_name] ?? "#999" }} />{x.class_name} <strong>{sharePct(x.fraction)}</strong></li>
        ))}
      </ul>
    </>
  );
}

export function ForecastDays({ days, lang }: { days: ForecastDay[]; lang: Language }) {
  const maxRain = Math.max(5, ...days.map((d) => d.precipitation_sum));
  return (
    <ul className="fc-days">
      {days.map((d) => (
        <li key={d.date}>
          <span className="fc-date">{new Date(`${d.date}T00:00:00`).toLocaleDateString(lang === "hi" ? "hi-IN" : "en-IN", { weekday: "short", day: "numeric", month: "short" })}</span>
          <div className="ad-temp-track fc-temp" aria-hidden="true">
            <div className="ad-temp-range" style={{ left: `${scale(d.temperature_2m_min, 0, 45)}%`, width: `${scale(d.temperature_2m_max, 0, 45) - scale(d.temperature_2m_min, 0, 45)}%` }} />
          </div>
          <span className="fc-t">{d.temperature_2m_min}–{d.temperature_2m_max} °C</span>
          <span className="fc-rain"><span className="fc-rain-bar" style={{ width: `${scale(d.precipitation_sum, 0, maxRain)}%` }} />{d.precipitation_sum} mm · {d.precipitation_probability_max}%</span>
        </li>
      ))}
    </ul>
  );
}

export function ForecastPanel({ lang }: { lang: Language }) {
  const [f, setF] = useState<Forecast | null>(null);
  useEffect(() => { getForecast().then(setF).catch(() => setF({ status: "unavailable", text: "The forecast is unavailable right now." })); }, []);
  if (!f || f.status === "demo") return null;
  const title = lang === "hi" ? "मौसम पूर्वानुमान (अगले 7 दिन)" : "Weather forecast (next 7 days)";
  if (f.status !== "ok") return <div className="ad-card ad-unavailable"><h3>{title}</h3><div className="ad-empty"><p>{f.text}</p></div></div>;
  return (
    <div className="ad-card">
      <div className="ad-head"><span className="ad-badge ad-badge-fc">{lang === "hi" ? "पूर्वानुमान" : "FORECAST"}</span><h3 style={{ margin: 0 }}>{title}</h3></div>
      <ForecastDays days={f.days} lang={lang} />
      <p className="ad-muted ad-small">{f.source}; grid point {f.grid_point.lat}, {f.grid_point.lon}. Units: °C, mm, % chance of rain. Fetched {f.issued_fetch_utc}.</p>
      <ul className="ad-notes">
        <li>{lang === "hi" ? "यह मॉडल का पूर्वानुमान है, पक्का नहीं; लगभग 25 किमी के इलाके के लिए, खेत के लिए नहीं।" : "A model forecast, not certain; for a ~25 km grid cell, not your field."}</li>
        <li>{lang === "hi" ? "पिछला मौसम (NASA POWER) अलग से दिखाया गया है।" : "Past weather (NASA POWER) is shown separately."}</li>
      </ul>
      <p className="ad-muted ad-small">{f.credit}</p>
    </div>
  );
}
