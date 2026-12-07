import { useEffect, useState } from "react";
import {
  addField, deleteField, getActivity, getDashboard, getProfile, getSatelliteStatus, listFields, saveProfile,
  type ActivityEvent, type AreaSummary, type Dashboard, type Field, type Language, type Profile, type SatelliteStatus,
} from "../../api/client";
import { ndviBar, pct, satelliteView } from "./farm-core.js";
import { AreaDataPanel } from "../area/AreaCharts";
import { FieldMeasurementsPanel } from "./FieldMeasurements";
import { ActivityFeed } from "./ActivityFeed";
import { BoundaryEditor } from "./BoundaryEditor";
import { FieldEditor, FieldUpdateCard, WATER_LABEL } from "./FieldCards";
import { ProfilePanel, SavedList } from "./ProfilePanel";
import { DecisionPanel } from "../decide/DecisionCards";
import { listSaved, type SavedQuestion } from "../../api/client";

// Farmer profile, fields and the field dashboard. Everything shown comes from the API: the
// validated real snapshot in real mode, the fictional fixture in demo mode (always labelled).
// No map tiles or Earth Engine calls from the browser; the only image is the API's validated PNG.

const L = {
  en: {
    title: "My farm", profile: "Profile", name: "Name (optional)", language: "Language", reply: "Spoken replies",
    auto: "Match my language", save: "Save", saved: "Saved", fields: "My fields", addField: "Add a field",
    fieldName: "Field name", crop: "Crop (as you report it)", add: "Add", remove: "Remove", none: "No fields yet. Add one to see its dashboard.",
    open: "Open", satellite: "Satellite view", date: "Image date", quality: "Image quality", source: "Source",
    noImage: "No satellite picture is available for this observation.", map: "Area map", history: "Observation history",
    report: "Area report", unavailable: "Not available", credits: "Credits", status: "Service status", ask: "Ask about this field",
    sampleBadge: "SIMULATED EXAMPLE", realBadge: "REAL DATA", unavailableTitle: "No real satellite observation yet",
    approx: "Approximate area (not an official boundary)", yourField: "Your field is somewhere in this area",
    health: "API health", max: "Field limit reached",
  },
  hi: {
    title: "मेरा खेत", profile: "प्रोफ़ाइल", name: "नाम (वैकल्पिक)", language: "भाषा", reply: "बोलकर जवाब",
    auto: "मेरी भाषा में", save: "सहेजें", saved: "सहेजा गया", fields: "मेरे खेत", addField: "खेत जोड़ें",
    fieldName: "खेत का नाम", crop: "फसल (जो आप बताएँ)", add: "जोड़ें", remove: "हटाएँ", none: "अभी कोई खेत नहीं। डैशबोर्ड देखने के लिए एक जोड़ें।",
    open: "खोलें", satellite: "उपग्रह दृश्य", date: "चित्र की तारीख", quality: "चित्र की गुणवत्ता", source: "स्रोत",
    noImage: "इस अवलोकन का कोई उपग्रह चित्र उपलब्ध नहीं है।", map: "इलाके का नक्शा", history: "अवलोकन इतिहास",
    report: "इलाके की रिपोर्ट", unavailable: "उपलब्ध नहीं", credits: "श्रेय", status: "सेवा स्थिति", ask: "इस खेत के बारे में पूछें",
    sampleBadge: "सिम्युलेटेड उदाहरण", realBadge: "असली डेटा", unavailableTitle: "अभी कोई असली उपग्रह अवलोकन नहीं",
    approx: "अनुमानित इलाका (आधिकारिक सीमा नहीं)", yourField: "आपका खेत इसी इलाके में कहीं है",
    health: "API स्थिति", max: "खेतों की सीमा पूरी",
  },
} as const;

export type FarmTab = "fields" | "health" | "history" | "profile";
type Props = { lang: Language; getToken: () => Promise<string>; villageId: string | null; onAsk: (fieldId: string) => void;
  tab: FarmTab; onTab: (t: FarmTab) => void; areaData: AreaSummary | null; onProfile?: (p: Profile) => void;
  saveQuestions: boolean; setSaveQuestions: (on: boolean) => void };

const TAB_TITLE: Record<Language, Record<FarmTab, string>> = {
  en: { fields: "My Fields", health: "Field Health", history: "History", profile: "Profile" },
  hi: { fields: "मेरे खेत", health: "खेत की सेहत", history: "इतिहास", profile: "प्रोफ़ाइल" },
};
const HEALTH_NOTE: Record<Language, string> = {
  en: "Satellite values here describe the approximate Padhāna area, not this field, and greenness is not a health diagnosis. Your own readings are shown separately.",
  hi: "यहाँ उपग्रह के मान अनुमानित Padhāna इलाके के हैं, इस खेत के नहीं, और हरियाली सेहत की जाँच नहीं है। आपकी अपनी माप अलग दिखाई गई है।",
};

export function FarmDashboard({ lang, getToken, villageId, onAsk, tab, onTab, areaData, onProfile, saveQuestions, setSaveQuestions }: Props) {
  const s = L[lang];
  const [profile, setProfile] = useState<Profile>({ display_name: null, language: lang, reply_mode: "auto" });
  const [saved, setSaved] = useState(false);
  const [fields, setFields] = useState<Field[]>([]);
  const [crops, setCrops] = useState<string[]>([]);
  const [maxFields, setMaxFields] = useState(5);
  const [selected, setSelected] = useState<string | null>(null);
  const [dash, setDash] = useState<Dashboard | null>(null);
  const [status, setStatus] = useState<SatelliteStatus | null>(null);
  const [newName, setNewName] = useState("");
  const [newCrop, setNewCrop] = useState("not_sure");
  const [newSown, setNewSown] = useState("");
  const [newWater, setNewWater] = useState("not_sure");
  const [obsDate, setObsDate] = useState<string | null>(null);
  const [savedQs, setSavedQs] = useState<SavedQuestion[]>([]);
  const [error, setError] = useState("");
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const loadActivity = () => void run(async (tok) => setEvents((await getActivity(tok)).events));

  const run = async (fn: (tok: string) => Promise<void>) => {
    setError("");
    try { await fn(await getToken()); } catch (e) { setError((e as Error).message || "ERROR"); }
  };
  const refresh = (tok: string) => listFields(tok).then((r) => {
    setFields(r.fields); setCrops(r.crops); setMaxFields(r.max_fields);
    if (!selected && r.fields[0]) setSelected(r.fields[0].field_id);
  });

  useEffect(() => {
    void run(async (tok) => { setProfile(await getProfile(tok)); await refresh(tok); });
    getSatelliteStatus().then(setStatus).catch(() => setStatus(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    setDash(null);
    if (selected) void run(async (tok) => setDash(await getDashboard(tok, selected)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected]);
  useEffect(() => { if (tab === "history" || tab === "fields") loadActivity(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [tab, fields]);
  useEffect(() => { if (tab === "history") void run(async (tok) => setSavedQs((await listSaved(tok)).items)); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [tab]);
  const current = fields.find((f) => f.field_id === selected) ?? null;
  const onFieldSaved = (f: Field) => {
    setFields(fields.map((x) => (x.field_id === f.field_id ? f : x)));
    if (selected) void run(async (tok) => setDash(await getDashboard(tok, selected)));
    loadActivity();
  };
  const imageAvailable = areaData?.mode === "real" && !!areaData.sections.ndvi
    && !(areaData.unavailable ?? []).some((u) => u.data_type === "satellite_image");
  const picker = fields.length > 0 && (tab === "fields" || tab === "health") && (
    <div className="farm-tabs-field">
      <label>{lang === "hi" ? "खेत" : "Field"}{" "}
        <select value={selected ?? ""} onChange={(e) => setSelected(e.target.value)}>
          {fields.map((f) => <option key={f.field_id} value={f.field_id}>{f.name}</option>)}
        </select></label>
    </div>
  );

  const view = satelliteView(dash?.satellite);
  const sat = dash?.satellite.status === "available" ? dash.satellite : null;

  return (
    <section className="farm">
      <h1 className="farm-title">{TAB_TITLE[lang][tab]}</h1>
      {error && <p role="alert" className="conversation-alert">{error}</p>}
      {picker}

      {tab === "profile" && (
        <ProfilePanel lang={lang} getToken={getToken} onProfile={(p) => onProfile?.(p)} saveQuestions={saveQuestions}
          setSaveQuestions={setSaveQuestions} onSwitched={() => { setSelected(null); setDash(null); void run(refresh); }} />
      )}

      {tab === "fields" && (
      <div className="farm-grid">
        <div className="farm-card">
          <h2>{s.fields}</h2>
          {fields.length === 0 && <p className="farm-muted">{s.none}</p>}
          <ul className="farm-fields">
            {fields.map((f) => (
              <li key={f.field_id} aria-current={f.field_id === selected}>
                <button className="farm-link" onClick={() => setSelected(f.field_id)}>{f.name}</button>
                <span className="farm-muted"> · {f.crop.replace("_", " ")}{f.sowing_date ? ` · ${lang === "hi" ? "बुवाई" : "sown"} ${f.sowing_date}` : ""}</span>
                <button className="farm-small" onClick={() => run(async (tok) => {
                  await deleteField(tok, f.field_id); if (selected === f.field_id) setSelected(null); await refresh(tok); })}>{s.remove}</button>
              </li>
            ))}
          </ul>
          {fields.length < maxFields && villageId ? (
            <form className="farm-add" onSubmit={(e) => { e.preventDefault(); void run(async (tok) => {
              const f = await addField(tok, { name: newName.trim(), crop: newCrop, village_id: villageId, water_source: newWater,
                ...(newSown ? { sowing_date: newSown } : {}) });
              setNewName(""); setNewSown(""); setNewWater("not_sure"); await refresh(tok); setSelected(f.field_id); }); }}>
              <label>{s.fieldName}<input required maxLength={40} value={newName} onChange={(e) => setNewName(e.target.value)} /></label>
              <label>{s.crop}<select value={newCrop} onChange={(e) => setNewCrop(e.target.value)}>
                {crops.map((c) => <option key={c} value={c}>{c.replace("_", " ")}</option>)}</select></label>
              <label>{lang === "hi" ? "बुवाई की तारीख (वैकल्पिक)" : "Sowing date (optional)"}
                <input type="date" max={new Date().toISOString().slice(0, 10)} value={newSown} onChange={(e) => setNewSown(e.target.value)} /></label>
              <label>{lang === "hi" ? "सिंचाई का स्रोत" : "Irrigation source"}
                <select value={newWater} onChange={(e) => setNewWater(e.target.value)}>
                  {Object.entries(WATER_LABEL[lang]).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
              <button className="farm-btn" type="submit">{s.add}</button>
            </form>
          ) : fields.length >= maxFields ? <p className="farm-muted">{s.max}</p> : null}
        </div>
        {current && <FieldUpdateCard lang={lang} field={current} dash={dash} onGo={onTab} />}
      </div>
      )}
      {tab === "fields" && current && (
        <>
          <FieldEditor key={current.field_id} lang={lang} field={current} crops={crops} getToken={getToken} onSaved={onFieldSaved} />
          <BoundaryEditor lang={lang} field={current} bounds={areaData?.area?.bounds ?? null} imageAvailable={imageAvailable}
            getToken={getToken} onSaved={onFieldSaved} />
        </>
      )}
      {tab === "fields" && <ActivityFeed lang={lang} events={events} limit={5}
        onOpen={(id, kind) => { if (id) setSelected(id); onTab(kind === "satellite" ? "health" : "history"); }} />}

      {tab === "history" && (
        <>
          <ActivityFeed lang={lang} events={events}
            onOpen={(id, kind) => { if (id) setSelected(id); onTab(kind === "satellite" || kind === "irrigation" || kind === "soil_test" ? "health" : "fields"); }} />
          {dash && (
            <div className="farm-card">
              <h3>{lang === "hi" ? "ताज़ा अवलोकन (इलाके का, खेत का नहीं)" : "Latest observations (area-level, not this field)"}</h3>
              {dash.history.length ? (
                <table className="farm-table"><tbody>
                  {dash.history.map((h) => <tr key={h.observed_at}><td>{h.observed_at}</td><td>NDVI {h.ndvi}</td>
                    <td>{pct(h.valid_pixel_fraction)} clear</td><td>{h.provenance === "demo" ? s.sampleBadge : s.realBadge}</td></tr>)}
                </tbody></table>
              ) : null}
              <p className="farm-muted">{dash.history_note}</p>
              {dash.trend && <p className="farm-muted">{dash.trend.text}</p>}
              <button className="farm-small" onClick={() => onTab("health")}>{lang === "hi" ? "विवरण देखें" : "See details"} →</button>
            </div>
          )}
        </>
      )}

      {tab === "history" && savedQs.length > 0 && <div className="farm-card"><SavedList lang={lang} items={savedQs} /></div>}

      {tab === "health" && fields.length === 0 && (
        <div className="farm-card"><p>{s.none}</p><button className="farm-btn" onClick={() => onTab("fields")}>{TAB_TITLE[lang].fields}</button></div>
      )}
      {tab === "health" && dash && (
        <div className="farm-dashboard" data-mode={dash.mode}>
          <div className={`farm-banner farm-banner-${dash.mode}`}>
            <strong>{dash.mode === "demo" ? s.sampleBadge : s.realBadge}</strong> — {dash.label}
          </div>
          <h2>{dash.field.name}</h2>
          <p className="farm-muted">{dash.mode === "real" ? HEALTH_NOTE[lang] : (lang === "hi"
            ? "यहाँ के मान काल्पनिक नमूना गाँव के सिम्युलेटेड उदाहरण हैं, इस खेत की माप नहीं।"
            : "Values here are simulated examples for the fictional Sample village, not measurements of this field.")}</p>
          <p className="farm-muted">{dash.field.area_label}. {dash.coverage_note}</p>

          <div className="farm-grid">
            <div className="farm-card">
              <h3>{s.satellite}</h3>
              {view.kind === "unavailable" ? (
                <>
                  <p className="farm-strong">{s.unavailableTitle}</p>
                  {view.reason && <p className="farm-muted">{view.reason}</p>}
                </>
              ) : sat && (
                <>
                  {view.sample && <span className="mock-data-label">{s.sampleBadge}</span>}
                  {view.image ? <img className="farm-image" src={view.image} alt={`Sentinel-2 true-colour image, ${sat.observed_at}`} />
                    : <p className="farm-muted">{s.noImage}</p>}
                  {dash.history.length > 1 && (
                    <label className="obs-pick">{lang === "hi" ? "अवलोकन की तारीख" : "Observation date"}{" "}
                      <select value={obsDate ?? sat.observed_at} onChange={(e) => setObsDate(e.target.value)}>
                        {[...dash.history].reverse().map((h) => <option key={h.observed_at} value={h.observed_at}>{h.observed_at}</option>)}
                      </select></label>
                  )}
                  {(() => {
                    const pick = dash.history.find((h) => h.observed_at === (obsDate ?? sat.observed_at));
                    return pick && pick.observed_at !== sat.observed_at ? (
                      <div className="obs-detail">
                        <p><strong>{pick.observed_at}</strong> · NDVI {pick.ndvi} · {pct(pick.valid_pixel_fraction)} {lang === "hi" ? "साफ़" : "clear"} · {pct(pick.cloud_fraction)} {lang === "hi" ? "बादल" : "cloud"}</p>
                        <p className="farm-muted">{lang === "hi" ? "इस तारीख की कोई तस्वीर सहेजी नहीं गई; तस्वीर सिर्फ़ सबसे नई तारीख की है।" : "No picture is saved for this date; the picture is only for the latest date."}</p>
                      </div>
                    ) : null;
                  })()}
                  <p><strong>{s.date}:</strong> {sat.observed_at}</p>
                  <p><strong>{sat.indicator.name}:</strong> {sat.indicator.value} <span className="farm-muted">({sat.indicator.unit})</span></p>
                  <div className="farm-bar" aria-hidden="true"><div style={{ width: `${ndviBar(sat.indicator.value)}%` }} /></div>
                  <p>{sat.indicator.plain}</p>
                  <p><strong>{s.quality}:</strong> {sat.quality.plain}
                    <span className="farm-muted"> ({pct(sat.quality.valid_pixel_fraction)} / {pct(sat.quality.cloud_fraction)})</span></p>
                  {sat.source && <p className="farm-muted"><strong>{s.source}:</strong> {sat.source}</p>}
                  {sat.credit && <p className="farm-muted">{sat.credit}</p>}
                  <ul className="farm-limits">{sat.limitations.map((x) => <li key={x}>{x}</li>)}</ul>
                </>
              )}
            </div>

            <div className="farm-card">
              <h3>{s.map}</h3>
              {dash.mode === "real" && current && (
                <BoundaryEditor lang={lang} field={current} bounds={areaData?.area?.bounds ?? null} imageAvailable={imageAvailable}
                  getToken={getToken} onSaved={onFieldSaved} readOnly />
              )}
              {/* Schematic only: the approved area as a square; no map tiles, no farmer location. */}
              {dash.mode !== "real" && <svg viewBox="0 0 120 120" className="farm-map" role="img" aria-label={s.approx}>
                <rect x="10" y="10" width="100" height="100" fill="none" stroke="currentColor" strokeDasharray="4 3" />
                <text x="60" y="58" textAnchor="middle" fontSize="7">{dash.mode === "demo" ? "Sample village" : "Padhāna area"}</text>
                <text x="60" y="68" textAnchor="middle" fontSize="5">{dash.mode === "demo" ? "fictional" : "≈ 1.5 km × 1.5 km"}</text>
              </svg>}
              {dash.trend && <p className="farm-muted">{dash.trend.text}</p>}
              <p className="farm-muted">{s.approx}. {s.yourField}.</p>
            </div>
          </div>

          {dash.mode === "real" && dash.area_data && <AreaDataPanel data={dash.area_data} lang={lang} />}

          <div className="farm-card">
            <h3>{s.history}</h3>
            {dash.history.length ? (
              <table className="farm-table"><tbody>
                {dash.history.map((h) => <tr key={h.observed_at}><td>{h.observed_at}</td><td>NDVI {h.ndvi}</td>
                  <td>{pct(h.valid_pixel_fraction)} clear</td><td>{h.provenance === "demo" ? s.sampleBadge : s.realBadge}</td></tr>)}
              </tbody></table>
            ) : null}
            <p className="farm-muted">{dash.history_note}</p>
          </div>

          {dash.report.length > 0 && (
            <div className="farm-card">
              <h3>{s.report}</h3>
              <ul>{dash.report.map((r) => <li key={r.title}><strong>{r.title}:</strong> {r.text}</li>)}</ul>
            </div>
          )}
          {dash.unavailable.length > 0 && (
            <div className="farm-card">
              <h3>{s.unavailable}</h3>
              <ul>{dash.unavailable.map((u) => <li key={u.data_type}><strong>{u.name}</strong> — {u.reason_text}</li>)}</ul>
            </div>
          )}
          {dash.credits.length > 0 && (
            <div className="farm-card"><h3>{s.credits}</h3><ul className="farm-muted">{dash.credits.map((c) => <li key={c}>{c}</li>)}</ul></div>
          )}
          {dash.field_data && (
            <FieldMeasurementsPanel lang={lang} fieldId={dash.field.field_id} data={dash.field_data} getToken={getToken}
              onChange={(m) => setDash({ ...dash, field_data: m })} />
          )}
          <DecisionPanel key={dash.field.field_id + (dash.field_data?.irrigation.length ?? 0)} lang={lang} fieldId={dash.field.field_id}
            getToken={getToken} realMode={dash.mode === "real"} />
          <button className="farm-btn" onClick={() => onAsk(dash.field.field_id)}>🎤 {s.ask}</button>
        </div>
      )}

      {tab === "profile" && <div className="farm-card farm-status">
        <h3>{s.status}</h3>
        {status && <p>{status.text}</p>}
        <p><a href="/api/health" target="_blank" rel="noreferrer">{s.health}</a> · <a href="/api/satellite/status" target="_blank" rel="noreferrer">Satellite status</a></p>
      </div>}
    </section>
  );
}
