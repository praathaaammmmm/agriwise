import type { Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";

type Props = {
  lang: Language;
  text: string;
  source: "voice" | "typed";
  lowConfidence: boolean;
  // Development diagnostic: the language Qwen detected (e.g. "Hindi"); shown here only, never stored.
  detected?: string | null;
  villageName: string;
  onConfirm: () => void;
  onRetry?: () => void;
  onCorrect: () => void;
};

// Pre-C1 confirmation, on the phone only: the exact words, the village and the reply
// language. Nothing is sent to the API from this screen.
export function Heard({ lang, text, source, lowConfidence, detected, villageName, onConfirm, onRetry, onCorrect }: Props) {
  const s = t[lang];
  return (
    <section>
      <h2 style={{ fontSize: 26, margin: "8px 0 12px" }}>{s.heardCheck}</h2>
      <div className="speech-bubble">
        <p style={{ fontSize: 16, margin: "0 0 6px", color: "#46594f" }}>{source === "voice" ? s.heardHeading : s.youTyped}</p>
        <p style={{ ...ui.big, fontWeight: 700, margin: 0 }}>“{text}”</p>
      </div>
      {source === "voice" && detected && (
        <p style={{ margin: "6px 0 0", fontSize: 13, color: "#46594f" }}>🧪 {s.detectedNote}: {detected}</p>
      )}
      {lowConfidence && <p role="alert" style={{ ...ui.status, background: "#ffe8b3", color: "#6b4200" }}>⚠️ {s.heardLowConfidence}</p>}
      <p style={{ fontSize: 17, margin: "14px 0 0" }}>
        🏷️ {s.villageLabel}: <strong>{villageName}</strong><br />
        🗣️ {s.replyIn}: <strong>{lang === "hi" ? s.langNameHi : s.langNameEn}</strong>
      </p>
      <button style={ui.primary} onClick={onConfirm}>{s.confirm}</button>
      {onRetry && <button style={ui.secondary} onClick={onRetry}>{s.tryMicAgain}</button>}
      <button style={ui.secondary} onClick={onCorrect}>{s.typeOrCorrect}</button>
    </section>
  );
}
