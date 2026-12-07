import { useState } from "react";
import type { Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";
import { ExampleChips } from "./ExampleChips";

type Props = { lang: Language; initial: string; onSend: (text: string) => void; demoMode?: boolean };

// The question stays on the phone until C1; Send only moves to the next step.
export function TypeQuestion({ lang, initial, onSend, demoMode = true }: Props) {
  const [text, setText] = useState(initial);
  const s = t[lang];
  return (
    <section>
      <h2 style={{ fontSize: 26 }}>{s.typePlaceholder}</h2>
      <textarea value={text} maxLength={500} rows={3} placeholder={s.typePlaceholder}
        onChange={(e) => setText(e.target.value)}
        style={{ width: "100%", fontSize: 20, boxSizing: "border-box", padding: 10, borderRadius: 10 }} />
      <button style={ui.primary} disabled={!text.trim()} onClick={() => onSend(text.trim())}>{s.send}</button>
      <ExampleChips lang={lang} onPick={setText} demoMode={demoMode} />
    </section>
  );
}
