import { useState } from "react";
import { updateField, type Dashboard, type Field, type Language } from "../../api/client";

// "Field update" card and the field details editor. Everything shown is the farmer's own entry, except
// the latest area observation, which is labelled as area-level (not a field observation).
const T = {
  en: { update: "Field update", crop: "Crop", sown: "Sown", area: "Area", boundary: "Boundary", drawn: "Drawn by you", notDrawn: "Not drawn (placed in the approximate village area)",
        lastWater: "Last irrigation (your entry)", lastSoil: "Last lab soil test (your entry)", latestObs: "Latest area observation",
        areaNote: "area-level Sentinel-2, not this field", none: "none yet", health: "Field Health", history: "History",
        edit: "Edit field details", name: "Field name", sowing: "Sowing date", save: "Save", saved: "Saved", days: "days ago" },
  hi: { update: "खेत की ताज़ा जानकारी", crop: "फसल", sown: "बुवाई", area: "क्षेत्रफल", boundary: "सीमा", drawn: "आपने खींची", notDrawn: "नहीं खींची (अनुमानित गाँव इलाके में)",
        lastWater: "आखिरी सिंचाई (आपकी प्रविष्टि)", lastSoil: "आखिरी लैब मिट्टी जाँच (आपकी प्रविष्टि)", latestObs: "इलाके का ताज़ा अवलोकन",
        areaNote: "इलाके का Sentinel-2, यह खेत नहीं", none: "अभी नहीं", health: "खेत की सेहत", history: "इतिहास",
        edit: "खेत की जानकारी बदलें", name: "खेत का नाम", sowing: "बुवाई की तारीख", save: "सहेजें", saved: "सहेजा गया", days: "दिन पहले" },
} as const;

export const WATER_LABEL: Record<Language, Record<string, string>> = {
  en: { canal: "Canal", tubewell: "Tube well", both: "Canal and tube well", rainfed: "Rain-fed", other: "Other", not_sure: "Not sure" },
  hi: { canal: "नहर", tubewell: "ट्यूबवेल", both: "नहर और ट्यूबवेल", rainfed: "बारिश पर", other: "अन्य", not_sure: "पता नहीं" },
};

const ago = (iso: string) => Math.round((Date.now() - Date.parse(`${iso}T00:00:00`)) / 86400000);

export function FieldUpdateCard({ lang, field, dash, onGo }: { lang: Language; field: Field; dash: Dashboard | null;
  onGo: (tab: "health" | "history") => void }) {
  const s = T[lang];
  const irr = dash?.field_data?.irrigation.slice(-1)[0];
  const soil = dash?.field_data?.soil_tests.slice(-1)[0];
  const sat = dash?.satellite.status === "available" ? dash.satellite : null;
  return (
    <div className="farm-card fu">
      <h3>{s.update}: {field.name}</h3>
      <dl className="fu-list">
        <dt>{s.crop}</dt><dd>{field.crop.replace("_", " ")}</dd>
        <dt>{lang === "hi" ? "सिंचाई का स्रोत" : "Irrigation source"}</dt><dd>{WATER_LABEL[lang][field.water_source ?? "not_sure"]}</dd>
        <dt>{s.sown}</dt><dd>{field.sowing_date ? `${field.sowing_date} (${ago(field.sowing_date)} ${s.days})` : s.none}</dd>
        <dt>{s.boundary}</dt><dd>{field.has_boundary ? `${s.drawn} · ${field.area_ha} ha` : s.notDrawn}</dd>
        <dt>{s.lastWater}</dt><dd>{irr ? `${irr.date} (${ago(irr.date)} ${s.days})${irr.amount_mm != null ? ` · ${irr.amount_mm} mm` : ""}` : s.none}</dd>
        <dt>{s.lastSoil}</dt><dd>{soil ? soil.sample_date : s.none}</dd>
        <dt>{s.latestObs}</dt><dd>{sat ? <>{sat.observed_at} · {sat.indicator.name} {sat.indicator.value} <span className="farm-muted">({s.areaNote})</span></> : s.none}</dd>
      </dl>
      <div className="be-actions">
        <button className="farm-small" onClick={() => onGo("health")}>{s.health} →</button>
        <button className="farm-small" onClick={() => onGo("history")}>{s.history} →</button>
      </div>
    </div>
  );
}

export function FieldEditor({ lang, field, crops, getToken, onSaved }: { lang: Language; field: Field; crops: string[];
  getToken: () => Promise<string>; onSaved: (f: Field) => void }) {
  const s = T[lang];
  const [name, setName] = useState(field.name);
  const [crop, setCrop] = useState(field.crop);
  const [sown, setSown] = useState(field.sowing_date ?? "");
  const [water, setWater] = useState(field.water_source ?? "not_sure");
  const [msg, setMsg] = useState("");
  return (
    <details className="farm-card fe">
      <summary><strong>{s.edit}</strong></summary>
      <form className="fm-form" onSubmit={(e) => { e.preventDefault(); setMsg("");
        void getToken().then((t) => updateField(t, field.field_id, { name: name.trim(), crop, sowing_date: sown || null, water_source: water }))
          .then((f) => { setMsg(s.saved); onSaved(f); }).catch((err: Error) => setMsg(err.message)); }}>
        <label>{s.name}<input required maxLength={40} value={name} onChange={(e) => setName(e.target.value)} /></label>
        <label>{s.crop}<select value={crop} onChange={(e) => setCrop(e.target.value)}>{crops.map((c) => <option key={c} value={c}>{c.replace("_", " ")}</option>)}</select></label>
        <label>{s.sowing}<input type="date" max={new Date().toISOString().slice(0, 10)} value={sown} onChange={(e) => setSown(e.target.value)} /></label>
        <label>{lang === "hi" ? "सिंचाई का स्रोत" : "Irrigation source"}<select value={water} onChange={(e) => setWater(e.target.value)}>
          {Object.entries(WATER_LABEL[lang]).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <button className="farm-btn" type="submit">{s.save}</button>
      </form>
      {msg && <p role="status" className="farm-muted"><strong>{msg}</strong></p>}
    </details>
  );
}
