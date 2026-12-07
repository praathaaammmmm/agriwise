import { useEffect, useRef, useState } from "react";
import { speakAnswer, type Answer, type Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";
import { SatelliteInsightCard } from "./SatelliteInsightCard";
import { satelliteInsight } from "./satelliteInsight";
import { AnswerDataCharts } from "../area/AnswerDataCharts";
import { AnswerDetails, PartBadges } from "./AnswerParts";
import { AnswerCards } from "../decide/DecisionCards";

type Props = {
  lang: Language;
  answer: Answer;
  onAskAnother: () => void;
  onTryAgain: () => void;
  /** Follow-up suggestions (real mode): tapping one asks it as the next question. */
  onSuggest?: (text: string) => void;
  // Optional local TTS (real-data mode with the Piper service). The full text is always shown.
  tts?: { getToken: () => Promise<string> } | null;
};

const TYPE_NAMES: Record<Language, Record<string, string>> = {
  en: {
    satellite_ndvi: "Satellite greenery (NDVI)", ndvi_dates_side_by_side: "Greenery on two dates",
    land_cover: "Land-cover share", soil_modelled: "Soil (modelled estimates)", weather_past: "Past weather",
    weather_forecast: "Weather forecast", market_prices: "Mandi prices", district_yield: "District yield",
    crop_type: "Crop type", irrigation_water: "Irrigation / water", soil_tests_npk: "Soil tests, NPK",
    demo_soil: "Soil (simulated)", demo_water: "Water (simulated)", demo_weather: "Rain & weather (simulated)",
    demo_satellite: "Satellite (simulated)", demo_crops: "Crops (simulated)", demo_markets: "Prices & yield (simulated)",
    demo_explain: "Explanations",
  },
  hi: {
    satellite_ndvi: "उपग्रह से हरियाली (NDVI)", ndvi_dates_side_by_side: "दो तारीखों की हरियाली",
    land_cover: "ज़मीन के उपयोग का हिस्सा", soil_modelled: "मिट्टी (मॉडल अनुमान)", weather_past: "पिछला मौसम",
    weather_forecast: "मौसम पूर्वानुमान", market_prices: "मंडी भाव", district_yield: "ज़िले की पैदावार",
    crop_type: "फसल का प्रकार", irrigation_water: "सिंचाई / पानी", soil_tests_npk: "मिट्टी जाँच, NPK",
    demo_soil: "मिट्टी (सिम्युलेटेड)", demo_water: "पानी (सिम्युलेटेड)", demo_weather: "बारिश और मौसम (सिम्युलेटेड)",
    demo_satellite: "उपग्रह (सिम्युलेटेड)", demo_crops: "फसलें (सिम्युलेटेड)", demo_markets: "भाव और पैदावार (सिम्युलेटेड)",
    demo_explain: "मतलब समझें",
  },
};

type Voice = "idle" | "preparing" | "playing" | "failed" | "blocked";

// Large, plain answer. Sample data is labelled on the answer card itself. Real-data answers
// list the data used (with labels and credits) and what is not available.
export function AnswerView({ lang, answer, onAskAnother, onTryAgain, onSuggest, tts }: Props) {
  const s = t[lang];
  const text = answer.answer_text ?? (answer.status === "no_observation" ? s.noObservation : s.notPrepared);
  const isSample = answer.evidence.some((ev) => ev.provenance === "demo")
    || (answer.data_used ?? []).some((d) => d.provenance === "demo");
  const [voice, setVoice] = useState<Voice>("idle");
  const playRef = useRef<{ audio: HTMLAudioElement | null; url: string | null; abort: AbortController | null }>(
    { audio: null, url: null, abort: null });

  // Stop and release everything: request, audio element and blob URL. Nothing is kept.
  const stop = () => {
    const p = playRef.current;
    p.abort?.abort();
    if (p.audio) { p.audio.onended = null; p.audio.pause(); p.audio.removeAttribute("src"); p.audio.load(); }
    if (p.url) URL.revokeObjectURL(p.url);
    playRef.current = { audio: null, url: null, abort: null };
  };
  useEffect(() => stop, []);

  const listen = async () => {
    if (!tts || !answer.answer_id) return;
    stop();
    const abort = new AbortController();
    playRef.current.abort = abort;
    setVoice("preparing");
    try {
      const blob = await speakAnswer(await tts.getToken(), answer.answer_id, abort.signal);
      if (abort.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      playRef.current = { audio, url, abort: null };
      audio.onended = () => { stop(); setVoice("idle"); };
      await audio.play();
      setVoice("playing");
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      stop();
      setVoice(err instanceof DOMException && err.name === "NotAllowedError" ? "blocked" : "failed");
    }
  };

  const used = answer.data_used ?? [];
  const missing = answer.not_available ?? [];
  const hasSatelliteAnswer = used.some((d) => d.data_type === "satellite_ndvi" || d.data_type === "demo_satellite");
  const reason = (r: string) => (s as Record<string, string>)[`reason${r}`] ?? r;
  const satellite = satelliteInsight(used, answer.area?.note);

  return (
    <section className="answer-view">
      <div className="answer-primary-card">
        {isSample && <span className="mock-data-label">{s.sampleAnswer}</span>}
        <PartBadges answer={answer} />
        <p role={answer.answer_text ? undefined : "alert"} className="answer-primary-text">{text}</p>
        <AnswerDetails answer={answer} lang={lang} className="answer-data-details" />
      </div>

      {hasSatelliteAnswer && <SatelliteInsightCard lang={lang} insight={satellite} />}
      {/* Real answers: chart the validated values the answer used (never demo values). */}
      <AnswerDataCharts used={used} lang={lang} />
      <AnswerCards cards={answer.cards} lang={lang} />

      {tts && answer.answer_text && answer.answer_id ? (
        <div className="answer-audio-control">
          {voice === "playing" || voice === "preparing"
            ? <button style={ui.secondary} onClick={() => { stop(); setVoice("idle"); }}>{s.stopListening}</button>
            : <button style={ui.secondary} onClick={() => { void listen(); }}>{s.listen}</button>}
          {voice === "preparing" && <p role="status" className="answer-status">{s.preparingVoice}</p>}
          {voice === "failed" && <p role="alert" className="answer-status">{s.voiceFailed}</p>}
          {voice === "blocked" && <p role="alert" className="answer-status">{s.voiceBlocked}</p>}
        </div>
      ) : (
        <p className="answer-status">{s.spokenUnavailable}</p>
      )}

      {(used.length > 0 || missing.length > 0) && (
        <details className="answer-data-details">
          <summary>{s.convDetails}</summary>
          <div className="answer-data-content">
          {used.length > 0 && <>
            <p className="answer-data-heading">{s.dataUsed}</p>
            <ul className="answer-data-list">
              {used.map((d) => (
                <li key={d.data_type}>
                  <strong>{TYPE_NAMES[lang][d.data_type] ?? d.data_type}</strong>: {d.label}
                  <br /><small>{d.source}{d.credit ? ` — ${d.credit}` : ""}</small>
                </li>
              ))}
            </ul>
          </>}
          {missing.length > 0 && <>
            <p className="answer-data-heading">{s.notAvailable}</p>
            <ul className="answer-data-list">
              {missing.map((m) => (
                <li key={m.data_type}><strong>{TYPE_NAMES[lang][m.data_type] ?? m.data_type}</strong>: {reason(m.reason)}</li>
              ))}
            </ul>
          </>}
          {answer.area?.note && (
            <p className="answer-area-note">{answer.area.note}. {answer.area.credit}</p>
          )}
          </div>
        </details>
      )}

      <div className="answer-actions">
        {onSuggest && (answer.suggestions?.length ?? 0) > 0 && (
          <div className="conversation-suggestions">
            {answer.suggestions!.map((g) => (
              <button key={g.id} style={ui.secondary} onClick={() => { stop(); onSuggest(g.text); }}>{g.text}</button>
            ))}
          </div>
        )}
        {answer.saved && <p className="farm-muted">{lang === "hi" ? "यह सवाल आपके इतिहास में सहेजा गया।" : "This question was saved to your History."}</p>}
        <button style={ui.primary} onClick={() => { stop(); onAskAnother(); }}>{s.askAnother}</button>
        <button style={ui.secondary} onClick={() => { stop(); onTryAgain(); }}>{s.tryAgainShort}</button>
      </div>
      {tts && <p className="answer-voice-credits">{s.voiceCredits}</p>}

      {answer.evidence.length > 0 && (
        <details className="answer-evidence-details">
          <summary>{s.moreInfo}</summary>
          <p>{s.villageAreaNote}</p>
          {answer.evidence.map((ev) => (
            <dl key={ev.source_id}>
              <dt>{s.label}</dt><dd><strong>{ev.label}</strong></dd>
              <dt>{s.source}</dt><dd>{ev.source}</dd>
              <dt>{s.sourceId}</dt><dd>{ev.source_id}</dd>
              <dt>{s.date}</dt><dd>{ev.observed_at}{ev.provenance === "demo" ? " (sample date)" : ""}</dd>
              <dt>{s.raw}</dt><dd>{ev.ndvi_mean}</dd>
              <dt>{s.cloud}</dt><dd>{Math.round(ev.cloud_fraction * 100)}%</dd>
              <dt>{s.coverage}</dt><dd>{Math.round(ev.valid_pixel_fraction * 100)}%</dd>
            </dl>
          ))}
        </details>
      )}
    </section>
  );
}
