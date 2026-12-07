import type { DataEntry, ForecastDay, IrrigationReading, Language, MandiRow, SoilTest, WeatherValue } from "../../api/client";
import { ForecastDays, SoilBars, WeatherPanel, soilPropsFromEntry } from "./AreaCharts";
import { MandiRows } from "./MandiPrices";

/** Charts for the REAL data an answer used (typed and voice answers alike). Demo entries never chart here. */
export function AnswerDataCharts({ used, lang }: { used: DataEntry[]; lang: Language }) {
  const real = used.filter((d) => d.provenance === "real");
  const farmer = used.filter((d) => d.provenance === "farmer");
  return (
    <>
      {real.filter((d) => d.data_type === "weather_forecast").map((d) => (
        <div key="forecast" className="ad-card"><h3>{lang === "hi" ? "पूर्वानुमान — पक्का नहीं" : "Forecast — not certain"}</h3>
          <ForecastDays lang={lang} days={(d.values?.days ?? []) as ForecastDay[]} /><p className="ad-muted ad-small">{d.source}. {d.credit}</p></div>
      ))}
      {farmer.filter((d) => d.data_type === "irrigation_water").map((d) => (
        <div key="irr" className="ad-card"><h3>{lang === "hi" ? "आपका सिंचाई रिकॉर्ड (आपके द्वारा दर्ज)" : "Your irrigation log (entered by you)"}</h3>
          <ul className="fm-irr">{((d.values?.readings ?? []) as IrrigationReading[]).slice(-6).map((r) => (
            <li key={r.id}><span className="fm-date">{r.date}</span><span>{r.amount_mm != null ? `${r.amount_mm} mm` : ""}{r.duration_hours != null ? ` ${r.duration_hours} h` : ""} · {r.source}</span></li>))}</ul></div>
      ))}
      {farmer.filter((d) => d.data_type === "soil_tests_npk").map((d) => {
        const t = ((d.values?.tests ?? []) as SoilTest[]).slice(-1)[0];
        return t ? <div key="soiltest" className="ad-card"><h3>{lang === "hi" ? "आपकी लैब मिट्टी जाँच (आपके द्वारा दर्ज)" : "Your lab soil test (entered by you)"}</h3>
          <p className="ad-muted">{t.sample_date} · {t.depth_cm} cm{t.lab ? ` · ${t.lab}` : ""}</p>
          <ul>{Object.entries(t.values).map(([k, v]) => <li key={k}>{k}: <strong>{v}</strong></li>)}</ul></div> : null;
      })}
      {real.filter((d) => d.data_type === "market_prices").map((d) => (
        <div key="market" className="ad-card"><h3>{lang === "hi" ? "मंडी भाव — Agmarknet" : "Mandi prices — Agmarknet"}</h3>
          <MandiRows lang={lang} rows={(d.values?.rows ?? []) as MandiRow[]} />
          <p className="ad-muted ad-small">{String(d.values?.unit ?? "")}. {d.source}</p></div>
      ))}
      {real.filter((d) => d.data_type === "soil_modelled").map((d) => (
        <div key="soil" className="ad-card"><h3>{lang === "hi" ? "मिट्टी — मॉडल अनुमान, मिट्टी जाँच नहीं" : "Soil — model estimates, not a soil test"}</h3>
          <SoilBars props={soilPropsFromEntry(d.values)} /><p className="ad-muted ad-small">{d.source}</p></div>
      ))}
      {real.filter((d) => d.data_type === "weather_past").map((d) => (
        <div key="weather" className="ad-card"><h3>{lang === "hi" ? "पिछला मौसम — पूर्वानुमान नहीं" : "Past weather — coarse regional, not a forecast"}</h3>
          <WeatherPanel lang={lang} start={String(d.values?.period_start ?? "")} end={String(d.values?.period_end ?? "")}
            values={(d.values?.values ?? []) as WeatherValue[]} /><p className="ad-muted ad-small">{d.source}</p></div>
      ))}
    </>
  );
}
