import type { Language } from "../api/client";
import { t } from "../i18n/strings";

export type JourneyStage = 1 | 2 | 3;

const state = (i: number, now: JourneyStage) => (i < now ? "done" : i === now ? "now" : "next");

// Compact bar inside the app: Ask → Confirm → Answer.
export function JourneyBar({ lang, now }: { lang: Language; now: JourneyStage }) {
  const s = t[lang];
  const labels = [s.stepAsk, s.stepConfirm, s.stepAnswer];
  return (
    <div className="journey" aria-label={s.journeyTitle}>
      {labels.map((label, i) => (
        <div key={label} className="journey-step" data-state={state(i + 1, now)} aria-current={i + 1 === now ? "step" : undefined}>
          <div className="journey-bar" />
          {label}
        </div>
      ))}
    </div>
  );
}

// Vertical list for the desktop presentation panel.
export function JourneyList({ lang, now }: { lang: Language; now: JourneyStage }) {
  const s = t[lang];
  const items = [
    { title: s.stepAsk, text: s.stepAskText },
    { title: s.stepConfirm, text: s.stepConfirmText },
    { title: s.stepAnswer, text: s.stepAnswerText },
  ];
  return (
    <ol className="journey-v">
      {items.map((item, i) => (
        <li key={item.title} data-state={state(i + 1, now)}>
          <span className="journey-num">{i + 1}</span>
          <div><strong>{item.title}</strong><span>{item.text}</span></div>
        </li>
      ))}
    </ol>
  );
}
