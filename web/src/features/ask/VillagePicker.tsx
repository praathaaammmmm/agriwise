import type { Language, Village } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";

type Props = { lang: Language; villages: Village[]; notFound: boolean; onMic: () => void; onPick: (v: Village) => void };

// One follow-up: the village list is the main action; the simulated mic is optional.
export function VillagePicker({ lang, villages, notFound, onMic, onPick }: Props) {
  const s = t[lang];
  return (
    <section>
      <h2 style={{ fontSize: 26 }}>{s.villageTitle}</h2>
      {notFound && <p role="status" style={ui.big}>{s.villageNotFound}</p>}
      {villages.map((v) => (
        <button key={v.village_id} style={ui.primary} onClick={() => onPick(v)}>
          {lang === "hi" ? v.name_hi : v.name_en}
        </button>
      ))}
      <button style={ui.secondary} onClick={onMic}>{s.villageMic}</button>
    </section>
  );
}
