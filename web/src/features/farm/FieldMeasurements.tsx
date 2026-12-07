import { useState } from "react";
import {
  addIrrigation, addSoilTests, deleteMeasurement,
  type FieldMeasurements as FM, type Language,
} from "../../api/client";
import { parseCsv, scale } from "../area/area-core.js";

// Farmer-entered measurements for ONE field: irrigation log and lab soil-test results. Shown only as
// "entered by you"; never mixed with SoilGrids (modelled) or satellite/area data. Session memory only.

const L = {
  en: { title: "Your field measurements", irr: "Irrigation log", soil: "Lab soil tests", date: "Date", source: "Water source",
        mm: "Water applied (mm)", hours: "Pump hours", tube: "Field water tube (cm, minus = below soil)", add: "Add",
        sample: "Sample date", depth: "Depth (cm)", lab: "Lab name (optional)", csv: "Upload CSV", remove: "Remove",
        none: "No entries yet.", latest: "Latest test", irrCsv: "Columns: date, source, amount_mm, duration_hours, field_water_cm",
        soilCsv: "Columns: sample_date, depth_cm, lab, ph, ec_ds_m, organic_carbon_pct, n_kg_ha, p_kg_ha, k_kg_ha, zn_ppm",
        added: "Added", failed: "Not added: check the values (nothing was saved)." },
  hi: { title: "आपके खेत की माप", irr: "सिंचाई रिकॉर्ड", soil: "लैब मिट्टी जाँच", date: "तारीख", source: "पानी का स्रोत",
        mm: "दिया गया पानी (मिमी)", hours: "पंप घंटे", tube: "खेत की पानी नली (सेमी, ऋण = मिट्टी से नीचे)", add: "जोड़ें",
        sample: "नमूने की तारीख", depth: "गहराई (सेमी)", lab: "लैब का नाम (वैकल्पिक)", csv: "CSV अपलोड करें", remove: "हटाएँ",
        none: "अभी कोई प्रविष्टि नहीं।", latest: "ताज़ा जाँच", irrCsv: "कॉलम: date, source, amount_mm, duration_hours, field_water_cm",
        soilCsv: "कॉलम: sample_date, depth_cm, lab, ph, ec_ds_m, organic_carbon_pct, n_kg_ha, p_kg_ha, k_kg_ha, zn_ppm",
        added: "जोड़ा गया", failed: "नहीं जुड़ा: मान जाँचें (कुछ भी सहेजा नहीं गया)।" },
} as const;

type Props = { lang: Language; fieldId: string; data: FM; getToken: () => Promise<string>; onChange: (m: FM) => void };

export function FieldMeasurementsPanel({ lang, fieldId, data, getToken, onChange }: Props) {
  const s = L[lang];
  const today = new Date().toISOString().slice(0, 10);
  const [irr, setIrr] = useState<Record<string, string>>({ date: today, source: "canal" });
  const [soil, setSoil] = useState<Record<string, string>>({ sample_date: today, depth_cm: "15" });
  const [msg, setMsg] = useState("");

  const send = async (kind: "irrigation" | "soil", rows: Record<string, unknown>[]) => {
    setMsg("");
    try {
      const tok = await getToken();
      const r = kind === "irrigation" ? await addIrrigation(tok, fieldId, rows) : await addSoilTests(tok, fieldId, rows);
      onChange(r); setMsg(`${s.added}: ${r.added}`);
    } catch { setMsg(s.failed); }
  };
  const upload = (kind: "irrigation" | "soil") => (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]; e.target.value = "";
    if (!file || file.size > 200_000) return;
    void file.text().then((t) => { const rows = parseCsv(t); if (rows.length) void send(kind, rows); else setMsg(s.failed); });
  };
  const remove = async (kind: "irrigation" | "soil-tests", id: string) => {
    const tok = await getToken(); await deleteMeasurement(tok, fieldId, kind, id);
    onChange({ ...data, irrigation: data.irrigation.filter((r) => r.id !== id), soil_tests: data.soil_tests.filter((r) => r.id !== id) });
  };
  const num = (set: typeof setIrr, st: Record<string, string>, k: string, label: string, step = "any") => (
    <label>{label}<input type="number" inputMode="decimal" step={step} value={st[k] ?? ""} onChange={(e) => set({ ...st, [k]: e.target.value })} /></label>
  );

  const maxMm = Math.max(10, ...data.irrigation.map((r) => r.amount_mm ?? 0));
  const latest = data.soil_tests.slice(-1)[0];

  return (
    <div className="farm-card fm">
      <h3>{s.title}</h3>
      <p className="farm-muted">{data.label}</p>
      {msg && <p role="status" className="farm-muted"><strong>{msg}</strong></p>}

      <div className="farm-grid">
        <div>
          <h4>{s.irr}</h4>
          {data.irrigation.length ? (
            <ul className="fm-irr">
              {data.irrigation.map((r) => (
                <li key={r.id}>
                  <span className="fm-date">{r.date}</span>
                  <span className="fm-bar" aria-hidden="true"><span style={{ width: `${r.amount_mm != null ? scale(r.amount_mm, 0, maxMm) : 0}%` }} /></span>
                  <span>{r.amount_mm != null ? `${r.amount_mm} mm` : ""}{r.duration_hours != null ? ` ${r.duration_hours} h` : ""}
                    {r.field_water_cm != null ? ` · tube ${r.field_water_cm} cm` : ""}{r.crop_stage ? ` · ${r.crop_stage.replace("_", " ")}` : ""} · {r.source}</span>
                  <button className="farm-small" onClick={() => void remove("irrigation", r.id)}>{s.remove}</button>
                </li>
              ))}
            </ul>
          ) : <p className="farm-muted">{s.none}</p>}
          <form className="fm-form" onSubmit={(e) => { e.preventDefault(); void send("irrigation", [irr]); }}>
            <label>{s.date}<input type="date" max={today} required value={irr.date} onChange={(e) => setIrr({ ...irr, date: e.target.value })} /></label>
            <label>{s.source}<select value={irr.source} onChange={(e) => setIrr({ ...irr, source: e.target.value })}>
              {data.water_sources.map((w) => <option key={w} value={w}>{w}</option>)}</select></label>
            {num(setIrr, irr, "amount_mm", s.mm)}{num(setIrr, irr, "duration_hours", s.hours)}{num(setIrr, irr, "field_water_cm", s.tube)}
            <label>{lang === "hi" ? "फसल अवस्था" : "Crop stage"}<select value={irr.crop_stage ?? ""} onChange={(e) => setIrr({ ...irr, crop_stage: e.target.value })}>
              <option value="">—</option>{(data.crop_stages ?? []).map((x) => <option key={x} value={x}>{x.replace("_", " ")}</option>)}</select></label>
            <button className="farm-btn" type="submit">{s.add}</button>
            <label className="fm-file">{s.csv}<input type="file" accept=".csv,text/csv" onChange={upload("irrigation")} /></label>
            <p className="farm-muted fm-hint">{s.irrCsv}</p>
          </form>
        </div>

        <div>
          <h4>{s.soil}</h4>
          {latest ? (
            <>
              <p className="farm-muted">{s.latest}: {latest.sample_date} · {latest.depth_cm} cm{latest.lab ? ` · ${latest.lab}` : ""}</p>
              <ul className="ad-bars">
                {Object.entries(latest.values).map(([k, v]) => {
                  const f = data.soil_test_fields[k];
                  return (
                    <li key={k}>
                      <div className="ad-bar-head"><span>{f?.label ?? k}</span><strong>{v} {f?.unit}</strong></div>
                      <div className="ad-bar fm-soil" aria-hidden="true"><div style={{ width: `${scale(v, f?.min ?? 0, f?.max ?? 1)}%` }} /></div>
                    </li>
                  );
                })}
              </ul>
              {data.soil_tests.length > 1 && (
                <table className="farm-table"><tbody>{data.soil_tests.map((t) => (
                  <tr key={t.id}><td>{t.sample_date}</td><td>{Object.entries(t.values).map(([k, v]) => `${k} ${v}`).join(", ")}</td>
                    <td><button className="farm-small" onClick={() => void remove("soil-tests", t.id)}>{s.remove}</button></td></tr>))}</tbody></table>
              )}
              {data.soil_tests.length === 1 && <button className="farm-small" onClick={() => void remove("soil-tests", latest.id)}>{s.remove}</button>}
            </>
          ) : <p className="farm-muted">{s.none}</p>}
          <form className="fm-form" onSubmit={(e) => { e.preventDefault(); void send("soil", [soil]); }}>
            <label>{s.sample}<input type="date" max={today} required value={soil.sample_date} onChange={(e) => setSoil({ ...soil, sample_date: e.target.value })} /></label>
            {num(setSoil, soil, "depth_cm", s.depth)}
            <label>{s.lab}<input maxLength={40} value={soil.lab ?? ""} onChange={(e) => setSoil({ ...soil, lab: e.target.value })} /></label>
            {Object.entries(data.soil_test_fields).map(([k, f]) => num(setSoil, soil, k, `${f.label} (${f.unit})`))}
            <button className="farm-btn" type="submit">{s.add}</button>
            <label className="fm-file">{s.csv}<input type="file" accept=".csv,text/csv" onChange={upload("soil")} /></label>
            <p className="farm-muted fm-hint">{s.soilCsv}</p>
          </form>
        </div>
      </div>
    </div>
  );
}
