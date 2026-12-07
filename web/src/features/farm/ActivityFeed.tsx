import type { ActivityEvent, Language } from "../../api/client";

// Recent activity from real events only: the farmer's own records and dated area-level observations.
const ICON: Record<ActivityEvent["kind"], string> = { field: "🌾", field_edit: "✏️", field_removed: "🗑️", boundary: "📐", sowing: "🌱",
  irrigation: "💧", soil_test: "🧪", satellite: "🛰️", irrigation_removed: "🗑️", soil_tests_removed: "🗑️", restore: "⬆" };
const T = {
  en: { title: "Recent activity", none: "No activity yet. Add a field, an irrigation entry or a soil test.", yours: "Your entry", area: "Area-level satellite",
        open: "Open", health: "See details" },
  hi: { title: "हाल की गतिविधि", none: "अभी कोई गतिविधि नहीं। खेत, सिंचाई या मिट्टी जाँच जोड़ें।", yours: "आपकी प्रविष्टि", area: "इलाके का उपग्रह",
        open: "खोलें", health: "विवरण देखें" },
} as const;

type Props = { lang: Language; events: ActivityEvent[]; limit?: number; onOpen: (fieldId: string | null, kind: ActivityEvent["kind"]) => void };

export function ActivityFeed({ lang, events, limit, onOpen }: Props) {
  const s = T[lang];
  const list = limit ? events.slice(0, limit) : events;
  return (
    <div className="farm-card">
      <h3>{s.title}</h3>
      {list.length === 0 ? <p className="farm-muted">{s.none}</p> : (
        <ol className="af">
          {list.map((e, i) => (
            <li key={`${e.date}-${e.kind}-${i}`}>
              <span className="af-icon" aria-hidden="true">{ICON[e.kind]}</span>
              <div className="af-body">
                <div className="af-head"><strong>{e.title}</strong><span className="farm-muted">{e.date}</span></div>
                <div>{e.field ? `${e.field} · ` : ""}{e.text}</div>
                <div className="af-meta">
                  <span className={`part-badge ${e.provenance === "farmer" ? "part-field" : "part-snapshot"}`}>{e.provenance === "farmer" ? s.yours : s.area}</span>
                  {e.source && <span className="farm-muted ad-small"> {e.source}. {e.credit}</span>}
                  <button className="farm-link af-link" onClick={() => onOpen(e.field_id, e.kind)}>{e.kind === "satellite" ? s.health : s.open} →</button>
                </div>
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
