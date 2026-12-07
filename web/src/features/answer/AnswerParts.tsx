import type { Answer, Language } from "../../api/client";

// Provenance badges for the parts of a real-mode answer, plus the written details (every figure,
// date, source and caveat) that are kept out of the short spoken answer.
const DETAILS = { en: "Details, sources and dates", hi: "विवरण, स्रोत और तारीखें" } as const;

export function PartBadges({ answer }: { answer: Answer }) {
  const parts = (answer.parts ?? []).filter((p) => p.kind !== "general");
  if (!parts.length) return null;
  const seen = new Set<string>();
  return (
    <div className="part-badges">
      {parts.filter((p) => !seen.has(p.label) && seen.add(p.label)).map((p) => (
        <span key={p.label} className={`part-badge part-${p.kind}`}>{p.label}</span>
      ))}
    </div>
  );
}

export function AnswerDetails({ answer, lang, className = "conversation-details" }: { answer: Answer; lang: Language; className?: string }) {
  if (!(answer.details?.length)) return null;
  return (
    <details className={className}>
      <summary>{DETAILS[lang]}</summary>
      <ul>{answer.details.map((d) => <li key={d}>{d}</li>)}</ul>
    </details>
  );
}
