import type { Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";
import { SIMULATED_PHRASES } from "./understand";

const EXAMPLE_IDS = ["hi_crop", "hinglish_crop", "en_crop"];
const EXAMPLES = SIMULATED_PHRASES.filter((p) => EXAMPLE_IDS.includes(p.id)).map((p) => p.text);

// Examples only fill in the text box. Nothing is sent until the farmer taps Send.
export function ExampleChips({ lang, onPick }: { lang: Language; onPick: (text: string) => void }) {
  return (
    <section style={{ marginTop: 20 }}>
      <p style={{ fontSize: 17, marginBottom: 4 }}>{t[lang].examples}</p>
      {EXAMPLES.map((text) => (
        <button key={text} style={ui.chip} onClick={() => onPick(text)}>{text}</button>
      ))}
    </section>
  );
}
