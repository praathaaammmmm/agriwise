import type { Language } from "../../api/client";
import { t } from "../../i18n/strings";
import type { SatelliteInsight } from "./satelliteInsight";

type Props = { lang: Language; insight: SatelliteInsight };

function AreaGraphic() {
  return (
    <svg className="satellite-map" viewBox="0 0 320 180" role="img" aria-label="Illustrative sample map">
      <defs>
        <linearGradient id="sat-base-sample" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stopColor="#a9d96a" /><stop offset="1" stopColor="#5e9d3d" /></linearGradient>
        <pattern id="sat-grid-sample" width="18" height="18" patternUnits="userSpaceOnUse" patternTransform="rotate(28)"><path d="M 0 0 L 0 18" stroke="#e6f7bc" strokeOpacity=".42" strokeWidth="3" /></pattern>
      </defs>
      <rect width="320" height="180" rx="18" fill="url(#sat-base-sample)" />
      <path d="M0 35 C52 9 86 56 137 27 S232 13 320 44V0H0Z" fill="#d9e8b0" opacity=".65" /><path d="M0 145 C64 109 107 169 164 130 S248 151 320 110V180H0Z" fill="#1d5f45" opacity=".4" />
      <rect width="320" height="180" rx="18" fill="url(#sat-grid-sample)" />
      <path d="M55 39 L252 29 L278 126 L211 157 L50 133 Z" fill="none" stroke="#fff0a8" strokeWidth="3" strokeDasharray="7 6" />
      <circle cx="80" cy="66" r="5" fill="#f6f1cb" opacity=".86" /><circle cx="230" cy="114" r="6" fill="#f6f1cb" opacity=".86" /><path d="M49 133 L278 126" stroke="#f7f6e8" strokeOpacity=".65" strokeWidth="1" />
    </svg>
  );
}

const percent = (value: number) => `${Math.round(value * 100)}%`;

export function SatelliteInsightCard({ lang, insight }: Props) {
  const s = t[lang];
  if (insight.kind === "unavailable") return <section className="satellite-card satellite-card-unavailable" aria-labelledby="satellite-title"><div className="satellite-heading"><span className="satellite-mark" aria-hidden="true">⌁</span><div><p className="satellite-eyebrow">{s.satelliteEyebrow}</p><h2 id="satellite-title">{s.satelliteUnavailable}</h2></div></div><p>{s.satelliteUnavailableBody}</p></section>;
  const sample = insight.kind === "sample";
  return <section className={`satellite-card ${sample ? "satellite-card-sample" : "satellite-card-real"}`} aria-labelledby="satellite-title">
    <div className="satellite-heading"><div><p className="satellite-eyebrow">{sample ? s.satelliteSampleEyebrow : s.satelliteEyebrow}</p><h2 id="satellite-title">{sample ? s.satelliteSampleTitle : s.satelliteRealTitle}</h2></div>{sample && <span className="satellite-sample-label">{s.satelliteIllustrative}</span>}</div>
    <div className="satellite-visual-wrap">{sample ? <AreaGraphic /> : insight.imageAvailable
      ? <img className="satellite-map satellite-map-real" src="/api/satellite-image" alt={`Natural-color Sentinel-2 image from ${insight.date}; approximate area, not a field`} />
      : <p className="satellite-no-image">No satellite image available.</p>}</div>
    {sample ? <div className="satellite-status"><strong>{s.satelliteSampleStatus}</strong><span>{insight.date ? `${s.satelliteDate}: ${insight.date}` : s.satelliteNoDate}</span></div> : <><div className="satellite-status"><strong>{s.satelliteDate}: {insight.date}</strong><span>{s.satelliteMapView}</span></div><div className="satellite-metrics" aria-label={s.satelliteMetrics}><div><span>{s.satelliteNdvi}</span><strong>{insight.ndvi.toFixed(2)}</strong></div><div><span>{s.satelliteVisible}</span><strong>{percent(insight.validFraction)}</strong></div><div><span>{s.satelliteCloud}</span><strong>{percent(insight.cloudFraction)}</strong></div></div></>}
    {insight.areaLabel && <p className="satellite-area">{s.satelliteArea}: {insight.areaLabel}</p>}
    {!sample && <p className="satellite-credit">{insight.source}<br />{insight.credit}</p>}
    <p className="satellite-limit">{sample ? s.satelliteSampleLimit : s.satelliteRealLimit}</p>
  </section>;
}
