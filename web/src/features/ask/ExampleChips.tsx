import type { Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";
import demo from "./demoQuestions.json";

type Group = keyof typeof demo.groups;
const GROUPS = Object.keys(demo.groups) as Group[];
const LANG_TAG: Record<string, string> = { en: "EN", hi: "हिं", mix: "Mix" };

// Real-data mode: a few questions the verified snapshot can answer, plus one it can't.
const REAL_EXAMPLES = ["मेरे गाँव की मिट्टी कैसी है?", "How much rain fell last month?", "Mitti mein nitrogen kitna hai?",
  "गेहूं का मंडी भाव क्या है?"];

// Examples only fill in the text box. Nothing is sent until the farmer taps Send,
// confirms on the "I heard" screen and agrees to C1.
export function ExampleChips({ lang, onPick, demoMode = true }: { lang: Language; onPick: (text: string) => void; demoMode?: boolean }) {
  const s = t[lang];
  if (!demoMode) {
    return (
      <section style={{ marginTop: 20 }}>
        <p style={{ fontSize: 17, marginBottom: 4 }}>{s.examples}</p>
        {REAL_EXAMPLES.map((text) => <button key={text} style={ui.chip} onClick={() => onPick(text)}>{text}</button>)}
      </section>
    );
  }
  return (
    <section style={{ marginTop: 20 }} aria-label={s.examples}>
      <p style={{ fontSize: 17, marginBottom: 4 }}>{s.examples} <small>({demo.questions.length})</small></p>
      {GROUPS.map((g, i) => (
        <details key={g} open={i === 0} style={{ marginTop: 8 }}>
          <summary style={{ fontSize: 17, fontWeight: 700, minHeight: 36, cursor: "pointer" }}>
            {demo.groups[g][lang]} <small>({demo.questions.filter((q) => q.group === g).length})</small>
          </summary>
          {demo.questions.filter((q) => q.group === g).map((q) => (
            <button key={q.text} style={ui.chip} onClick={() => onPick(q.text)}>
              <small style={{ opacity: 0.6, marginRight: 6 }}>{LANG_TAG[q.lang]}</small>{q.text}
            </button>
          ))}
        </details>
      ))}
    </section>
  );
}
