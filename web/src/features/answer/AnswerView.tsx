import type { Answer, Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";

type Props = { lang: Language; answer: Answer; onAskAnother: () => void; onTryAgain: () => void };

// Large, plain answer. Sample data is labelled on the answer card itself. The
// village-area limitation and source details sit in an optional section.
// Spoken replies are not available in Stage 1.
export function AnswerView({ lang, answer, onAskAnother, onTryAgain }: Props) {
  const s = t[lang];
  const text = answer.answer_text ?? (answer.status === "no_observation" ? s.noObservation : s.notPrepared);
  const isSample = answer.evidence.some((ev) => ev.provenance === "demo");
  return (
    <section>
      <div style={ui.card}>
        {isSample && <span style={ui.samplePill}>{s.sampleAnswer}</span>}
        <p role={answer.answer_text ? undefined : "alert"} style={{ ...ui.big, marginBottom: 0 }}>{text}</p>
      </div>
      <p style={ui.status}>{s.spokenUnavailable}</p>
      <button style={ui.primary} onClick={onAskAnother}>{s.askAnother}</button>
      <button style={ui.secondary} onClick={onTryAgain}>{s.tryAgainShort}</button>
      {answer.evidence.length > 0 && (
        <details style={{ ...ui.card, marginTop: 20 }}>
          <summary style={{ fontSize: 18, fontWeight: 600, minHeight: 32 }}>ℹ️ {s.moreInfo}</summary>
          <p style={{ fontSize: 17 }}>{s.villageAreaNote}</p>
          {answer.evidence.map((ev) => (
            <dl key={ev.source_id} style={{ fontSize: 16 }}>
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
