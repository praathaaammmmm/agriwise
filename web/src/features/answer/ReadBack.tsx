import type { Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";

type Props = { lang: Language; text: string; busy: boolean; onConfirm: () => void; onChange: () => void };

// One simple read-back: Confirm, or Change question (keeps the question text for editing).
export function ReadBack({ lang, text, busy, onConfirm, onChange }: Props) {
  const s = t[lang];
  return (
    <section>
      <h2 style={{ fontSize: 26, margin: "8px 0 12px" }}>{s.readbackTitle}</h2>
      <div className="speech-bubble">
        <p style={{ ...ui.big, fontWeight: 600, margin: 0 }}>🌿 {text}</p>
      </div>
      <button style={ui.primary} disabled={busy} onClick={onConfirm}>{s.confirm}</button>
      <button style={ui.secondary} disabled={busy} onClick={onChange}>{s.changeQuestion}</button>
    </section>
  );
}
