import { useEffect, useState } from "react";
import { getDemoPrompts, type DemoPrompt, type Language } from "../../api/client";

// "Demo questions" panel for the recorded walkthrough. Clicking a prompt asks it like a farmer would;
// the API answers these exact prompts with curated, deterministic answers (real data + labelled demo values).
export function DemoQuestions({ lang, open, onToggle, onAsk, disabled }: {
  lang: Language; open: boolean; onToggle: (open: boolean) => void; onAsk: (text: string) => void; disabled: boolean;
}) {
  const [main, setMain] = useState<DemoPrompt[]>([]);
  useEffect(() => { getDemoPrompts(lang).then((r) => setMain(r.main)).catch(() => setMain([])); }, [lang]);
  return (
    <details className="demo-q" open={open} onToggle={(e) => onToggle((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>🎬 {lang === "hi" ? "डेमो सवाल" : "Demo questions"}</summary>
      <p className="farm-muted ad-small">{lang === "hi"
        ? "वीडियो के लिए तय सवाल। जवाब असली आँकड़ों और साफ़ लेबल किए डेमो मानों से बनते हैं; ये किसी किसान के रिकॉर्ड नहीं बदलते।"
        : "Set questions for the video. Answers use real data and clearly labelled demo values; they never change any farmer's records."}</p>
      <ol className="demo-q-list">
        {main.map((p) => <li key={p.id}><button disabled={disabled} onClick={() => onAsk(p.text)}>{p.text}</button></li>)}
      </ol>
    </details>
  );
}
