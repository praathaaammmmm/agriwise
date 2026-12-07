import { useEffect, useMemo, useState } from "react";
import { getMarketPrices, type Language, type MandiRow, type MarketPrices } from "../../api/client";
import { scale } from "./area-core.js";

// Live mandi prices from the API (which reads Agmarknet via data.gov.in). Every row shows its own
// market, crop/variety, arrival date and min–modal–max range. Nothing here is a forecast.

const T = {
  en: { title: "Mandi prices (Agmarknet)", live: "LIVE SOURCE", all: "All", modal: "modal", min: "min", max: "max",
        today: "dated today", old: "days old", fetched: "Fetched", unit: "Unit", note: "Published records; confirm today's rate at your mandi before selling." },
  hi: { title: "मंडी भाव (Agmarknet)", live: "लाइव स्रोत", all: "सभी", modal: "सामान्य", min: "न्यूनतम", max: "अधिकतम",
        today: "आज की तारीख़", old: "दिन पुराना", fetched: "प्राप्त", unit: "इकाई", note: "प्रकाशित रिकॉर्ड; बेचने से पहले अपनी मंडी में आज का भाव पक्का करें।" },
} as const;

export function MandiRows({ rows, lang }: { rows: MandiRow[]; lang: Language }) {
  const s = T[lang];
  const lo = Math.min(...rows.map((r) => r.min_price)), hi = Math.max(...rows.map((r) => r.max_price));
  return (
    <ul className="mp-rows">
      {rows.map((r) => (
        <li key={`${r.market}|${r.commodity}|${r.variety}|${r.arrival_date}`}>
          <div className="mp-head">
            <span><strong>{r.commodity}</strong>{r.variety ? ` · ${r.variety}` : ""}</span>
            <strong>₹{r.modal_price} <span className="ad-muted ad-small">{s.modal}</span></strong>
          </div>
          <div className="mp-range" aria-hidden="true">
            <div className="mp-span" style={{ left: `${scale(r.min_price, lo, hi)}%`, width: `${Math.max(1, scale(r.max_price, lo, hi) - scale(r.min_price, lo, hi))}%` }} />
            <div className="mp-modal" style={{ left: `${scale(r.modal_price, lo, hi)}%` }} />
          </div>
          <div className="ad-muted ad-small">
            {r.market}, {r.district} · {r.arrival_date} ({r.age_days === 0 ? s.today : `${r.age_days} ${s.old}`}) · {s.min} ₹{r.min_price} – {s.max} ₹{r.max_price}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function MandiPanel({ lang }: { lang: Language }) {
  const s = T[lang];
  const [data, setData] = useState<MarketPrices | null>(null);
  const [crop, setCrop] = useState<string>("");
  useEffect(() => { getMarketPrices().then(setData).catch(() => setData({ status: "unavailable", text: "Mandi prices are unavailable right now." })); }, []);
  const crops = useMemo(() => (data?.status === "ok" ? [...new Set(data.rows.map((r) => r.commodity))].sort() : []), [data]);
  if (!data || data.status === "demo") return null;   // demo mode never shows live prices
  if (data.status !== "ok") {
    return <div className="ad-card ad-unavailable"><h3>{s.title}</h3><div className="ad-empty"><p>{data.text}</p></div></div>;
  }
  const preferred = crops.find((c) => /paddy/i.test(c)) ?? crops[0] ?? "";
  const active = crop || preferred;
  const rows = data.rows.filter((r) => !active || r.commodity === active).slice(0, 8);
  return (
    <div className="ad-card mp-card">
      <div className="ad-head"><span className="ad-badge">{s.live}</span><h3 style={{ margin: 0 }}>{s.title}</h3></div>
      <div className="mp-chips" role="group" aria-label={s.title}>
        {crops.slice(0, 14).map((c) => (
          <button key={c} aria-pressed={c === active} onClick={() => setCrop(c)}>{c}</button>
        ))}
      </div>
      {rows.length > 0 && <MandiRows rows={rows} lang={lang} />}
      <p className="ad-muted ad-small">{s.unit}: {data.unit}. {s.note}</p>
      <p className="ad-muted ad-small">{data.source}. {data.credit}. {s.fetched} {data.fetched_at ?? "–"}.</p>
    </div>
  );
}
