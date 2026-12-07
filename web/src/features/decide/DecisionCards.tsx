import { useEffect, useState } from "react";
import {
  demoCropOptions, demoIrrigation, getCropOptions, getIrrigationDecision, saveCropCriteria,
  type CropOption, type CropOptions, type IrrigationDecision, type Language,
} from "../../api/client";

// Irrigation decision card and three crop-option cards. Results come from the API, which shows its
// inputs, calculation, assumptions and sources. Demo-scenario versions are separate, editable and
// always labelled; they never use or change the farmer's field.

const T = {
  en: { irr: "Irrigation decision", result: { irrigate_now: "Irrigate now", wait_recheck: "Wait and recheck", not_enough_evidence: "Not enough field evidence" },
        inputs: "Inputs used", calc: "Calculation", assumptions: "Assumptions and limits", sources: "Sources", next: "Next step",
        missing: "not recorded", crops: "Crop options", score: "match to your criteria", needs: "Needs", criteria: "Criteria",
        market: "Market evidence", scheme: "Scheme", yours: "yours", met: "met", notMet: "not met", unknown: "not given",
        save: "Save and compare", water: "Water you have", labour: "Labour you have", budget: "Budget", risk: "Risk you accept",
        market_access: "Market access", demo: "Demo scenario", demoIrr: "Try the irrigation check with example inputs",
        demoCrop: "Try crop options with example criteria", run: "Run demo", tube: "Tube level (cm, minus = below soil)",
        days: "Days since watering", applied: "Water applied (mm)", et0: "ET₀ per day (mm)", rain: "Rain since (mm)", stage: "Crop stage",
        low: "low", medium: "medium", high: "high", details: "Calculation, inputs and sources" },
  hi: { irr: "सिंचाई का फैसला", result: { irrigate_now: "अभी सिंचाई करें", wait_recheck: "रुकें और फिर देखें", not_enough_evidence: "खेत की पर्याप्त जानकारी नहीं" },
        inputs: "इस्तेमाल की गई जानकारी", calc: "गणना", assumptions: "मान्यताएँ और सीमाएँ", sources: "स्रोत", next: "अगला कदम",
        missing: "दर्ज नहीं", crops: "फसल विकल्प", score: "आपके मानदंडों से मेल", needs: "ज़रूरतें", criteria: "मानदंड",
        market: "बाज़ार की जानकारी", scheme: "योजना", yours: "आपका", met: "मेल", notMet: "मेल नहीं", unknown: "नहीं बताया",
        save: "सहेजें और तुलना करें", water: "आपके पास पानी", labour: "आपके पास मज़दूर", budget: "लागत क्षमता", risk: "जोखिम सहने की क्षमता",
        market_access: "बाज़ार पहुँच", demo: "डेमो परिदृश्य", demoIrr: "उदाहरण मानों से सिंचाई जाँच आज़माएँ",
        demoCrop: "उदाहरण मानदंडों से फसल विकल्प आज़माएँ", run: "डेमो चलाएँ", tube: "नली स्तर (सेमी, ऋण = मिट्टी से नीचे)",
        days: "सिंचाई के बाद दिन", applied: "दिया गया पानी (मिमी)", et0: "रोज़ ET₀ (मिमी)", rain: "तब से बारिश (मिमी)", stage: "फसल अवस्था",
        low: "कम", medium: "मध्यम", high: "ज़्यादा", details: "गणना, जानकारी और स्रोत" },
} as const;

export function IrrigationDecisionView({ d, lang }: { d: IrrigationDecision; lang: Language }) {
  const s = T[lang];
  return (
    <div className={`dc dc-${d.outcome}${d.provenance === "demo_scenario" ? " dc-demo" : ""}`}>
      {d.label && <div className="dc-demo-label">{d.label}</div>}
      <div className="dc-result"><span className="dc-badge">{s.result[d.outcome]}</span></div>
      <p className="dc-headline">{d.headline}</p>
      {d.forecast && <p className="farm-muted">{d.forecast}</p>}
      {d.next_step && <p><strong>{s.next}:</strong> {d.next_step.replace(/^(Next step|अगला कदम):\s*/, "")}</p>}
      <details className="dc-details">
        <summary>{s.details}</summary>
        <h4>{s.inputs}</h4>
        <table className="farm-table"><tbody>{d.inputs.map((x) => (
          <tr key={x.name}><td>{x.name}</td><td><strong>{x.value ?? s.missing}</strong></td><td className="farm-muted">{x.source}</td></tr>))}</tbody></table>
        {d.calculation.length > 0 && <><h4>{s.calc}</h4><ul>{d.calculation.map((x) => <li key={x}>{x}</li>)}</ul></>}
        {(d.assumptions.length > 0 || d.soil_note) && <><h4>{s.assumptions}</h4><ul>
          {d.soil_note && <li>{d.soil_note}</li>}{d.assumptions.map((x) => <li key={x}>{x}</li>)}</ul></>}
        <h4>{s.sources}</h4>
        <ul>{d.sources.map((x) => <li key={x.url}><a href={x.url} target="_blank" rel="noreferrer">{x.name}</a> — {x.used_for} (checked {x.checked})</li>)}</ul>
      </details>
    </div>
  );
}

function OptionCard({ o, lang }: { o: CropOption; lang: Language }) {
  const s = T[lang];
  if (!o.crop) return <div className="co co-empty"><div className="co-rank">{o.rank}. {o.role_label}</div><p className="farm-muted">{o.unavailable}</p></div>;
  return (
    <div className={`co co-${o.role}`}>
      <div className="co-rank">#{o.rank} · {o.role_label}</div>
      <h3 className="co-crop">{o.crop_name}{o.previous_crop ? " ✓" : ""}</h3>
      {o.score_percent != null && <div className="co-score"><strong>{o.score_percent}%</strong> <span>{s.score}</span></div>}
      <p className="farm-muted ad-small">{o.score_meaning}</p>
      <p>{o.why}</p>
      {o.local_evidence && (
        <p className="co-local">📊 {o.local_evidence}{o.local_source && <> <a href={o.local_source.url} target="_blank" rel="noreferrer">{o.local_source.name}</a>
          <span className="farm-muted ad-small"> ({o.local_source.caveat} Retrieved {o.local_source.retrieved}.)</span></>}</p>
      )}
      {o.basis === "tie_lower_needs" && <p className="farm-muted ad-small">{lang === "hi" ? "कई फसलों का स्कोर बराबर था; कम ज़रूरत वाली चुनी गई (स्थानीय आँकड़े उपलब्ध नहीं)।" : "Several crops tied on score; the one with lower needs was chosen (no verified local data here)."}</p>}
      <details>
        <summary>{s.criteria}</summary>
        <table className="farm-table"><tbody>{(o.criteria ?? []).map((c) => (
          <tr key={c.criterion}><td>{(s as Record<string, unknown>)[c.criterion] as string ?? c.criterion}</td><td>{s.needs}: {c.need}</td>
            <td>{s.yours}: {c.yours ?? s.unknown}</td><td>{c.met === null ? "—" : c.met ? `✅ ${s.met}` : `✗ ${s.notMet}`}</td></tr>))}</tbody></table>
      </details>
      {o.market?.rows?.length ? (
        <div className="co-market"><strong>{s.market}:</strong>
          <ul>{o.market.rows.map((r) => <li key={r.market + r.arrival_date}>{r.commodity} · {r.market} · ₹{r.modal_price}/q · {r.arrival_date}</li>)}</ul>
          <p className="farm-muted ad-small">{o.market.note} {o.market.source ?? ""}</p></div>
      ) : null}
      {o.scheme && <p className="farm-muted ad-small"><strong>{s.scheme}:</strong> {o.scheme}</p>}
    </div>
  );
}

export function CropOptionsView({ r, lang }: { r: CropOptions; lang: Language }) {
  return (
    <div className={r.provenance === "demo_scenario" ? "dc-demo" : ""}>
      {r.label && <div className="dc-demo-label">{r.label}</div>}
      <p className="dc-headline">{r.headline}</p>
      {r.status === "ok" && <div className="co-grid">{r.options.map((o) => <OptionCard key={o.role} o={o} lang={lang} />)}</div>}
      {r.caveat && <p className="farm-muted">{r.caveat}</p>}
      {r.catalogue_note && <p className="farm-muted ad-small">{r.catalogue_note}</p>}
    </div>
  );
}

const LEVELS = ["low", "medium", "high"] as const;

/** Field Health section: live decision for the selected field, crop options with a criteria form, and demo scenarios. */
export function DecisionPanel({ lang, fieldId, getToken, realMode }: { lang: Language; fieldId: string; getToken: () => Promise<string>; realMode: boolean }) {
  const s = T[lang];
  const [d, setD] = useState<IrrigationDecision | null>(null);
  const [opts, setOpts] = useState<CropOptions | null>(null);
  const [crit, setCrit] = useState<Record<string, string>>({});
  const [demoIn, setDemoIn] = useState<Record<string, string | number>>({ tube_cm: -17, days_since_watering: 5, applied_mm: 50, et0_mm_per_day: 2.5, rain_mm_total: 0, crop_stage: "vegetative" });
  const [demoD, setDemoD] = useState<IrrigationDecision | null>(null);
  const [demoO, setDemoO] = useState<CropOptions | null>(null);
  const load = async () => {
    const t = await getToken();
    setD(await getIrrigationDecision(t, fieldId).catch(() => null));
    const o = await getCropOptions(t, fieldId).catch(() => null);
    setOpts(o); if (o?.criteria) setCrit(Object.fromEntries(Object.entries(o.criteria).map(([k, v]) => [k, String(v)])));
  };
  useEffect(() => { void load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [fieldId]);
  const level = (k: string) => (
    <label key={k}>{(s as Record<string, unknown>)[k] as string}<select value={crit[k] ?? ""} onChange={(e) => setCrit({ ...crit, [k]: e.target.value })}>
      <option value="">—</option>{LEVELS.map((l) => <option key={l} value={l}>{s[l]}</option>)}</select></label>
  );
  const num = (k: string, label: string) => (
    <label key={k}>{label}<input type="number" step="any" value={String(demoIn[k] ?? "")} onChange={(e) => setDemoIn({ ...demoIn, [k]: e.target.value })} /></label>
  );
  return (
    <>
      <div className="farm-card"><h3>💧 {s.irr}</h3>{d ? <IrrigationDecisionView d={d} lang={lang} /> : <p className="farm-muted">…</p>}</div>
      <div className="farm-card">
        <h3>🌱 {s.crops}</h3>
        <form className="fm-form" onSubmit={(e) => { e.preventDefault(); void getToken().then((t) => saveCropCriteria(t, fieldId, Object.fromEntries(Object.entries(crit).filter(([, v]) => v)))).then(load); }}>
          {["water", "labour", "budget", "risk", "market_access"].map(level)}
          <button className="farm-btn" type="submit">{s.save}</button>
        </form>
        {opts && <CropOptionsView r={opts} lang={lang} />}
        {!realMode && <p className="farm-muted">Demo mode: market evidence is not shown.</p>}
      </div>
      <details className="farm-card dc-demo-panel">
        <summary><strong>🎬 {s.demo}</strong></summary>
        <h4>{s.demoIrr}</h4>
        <form className="fm-form" onSubmit={(e) => { e.preventDefault(); void demoIrrigation({ ...demoIn, language: lang }).then(setDemoD); }}>
          {num("tube_cm", s.tube)}{num("days_since_watering", s.days)}{num("applied_mm", s.applied)}{num("et0_mm_per_day", s.et0)}{num("rain_mm_total", s.rain)}
          <label>{s.stage}<select value={String(demoIn.crop_stage)} onChange={(e) => setDemoIn({ ...demoIn, crop_stage: e.target.value })}>
            {["vegetative", "flowering", "grain_filling", "maturity"].map((x) => <option key={x} value={x}>{x}</option>)}</select></label>
          <button className="farm-btn" type="submit">{s.run}</button>
        </form>
        {demoD && <IrrigationDecisionView d={demoD} lang={lang} />}
        <h4>{s.demoCrop}</h4>
        <button className="farm-btn" onClick={() => void demoCropOptions({ language: lang }).then(setDemoO)}>{s.run}</button>
        {demoO && <CropOptionsView r={demoO} lang={lang} />}
      </details>
    </>
  );
}

/** Cards attached to an answer (typed or voice). */
export function AnswerCards({ cards, lang }: { cards?: unknown[]; lang: Language }) {
  return (
    <>
      {(cards ?? []).map((c, i) => {
        const card = c as { type: string };
        if (card.type === "irrigation_decision") return <div key={i} className="farm-card"><IrrigationDecisionView d={c as IrrigationDecision} lang={lang} /></div>;
        if (card.type === "crop_options") return <div key={i} className="farm-card"><CropOptionsView r={c as CropOptions} lang={lang} /></div>;
        return null;
      })}
    </>
  );
}
