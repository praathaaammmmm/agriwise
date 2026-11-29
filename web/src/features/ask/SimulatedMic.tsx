import type { Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";
import { SIMULATED_PHRASES } from "./understand";

type Props = { lang: Language; onPick: (text: string) => void };

// Stage 1 preview only: the phrase is chosen on the phone. No microphone access,
// no recording, nothing sent. No listening animation, so it never looks like it is capturing sound.
export function SimulatedMic({ lang, onPick }: Props) {
  const s = t[lang];
  const isMore = (id: string, p: string) => p === "switch" || id.endsWith("_unsupported");
  const main = SIMULATED_PHRASES.filter((p) => p.purpose === "question" && !isMore(p.id, p.purpose));
  const more = SIMULATED_PHRASES.filter((p) => isMore(p.id, p.purpose));
  return (
    <section aria-label={s.micTitle}>
      <h2 style={{ fontSize: 24, margin: "8px 0 8px" }}>🎤 {s.micTitle}</h2>
      <p className="preview-note">{s.previewOnly}</p>
      {main.map((p) => <button key={p.id} style={{ ...ui.secondary, textAlign: "left" }} onClick={() => onPick(p.text)}>💬 “{p.text}”</button>)}
      {more.length > 0 && (
        <details style={{ marginTop: 12 }}>
          <summary style={{ fontSize: 18, minHeight: 32 }}>{s.morePhrases}</summary>
          {more.map((p) => <button key={p.id} style={{ ...ui.secondary, textAlign: "left" }} onClick={() => onPick(p.text)}>💬 “{p.text}”</button>)}
        </details>
      )}
    </section>
  );
}
