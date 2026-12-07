import { useEffect, useRef, useState } from "react";
import {
  C5, C5_NOTICE_VERSION, activateFarmer, createFarmer, deleteSaved, exportFarm, getProfile, grantConsent, importFarm,
  listFarmers, listSaved, removeFarmer, saveProfile, withdrawConsent,
  type FarmerSummary, type Language, type Profile, type SavedQuestion,
} from "../../api/client";

// Profile tab: farmer profiles on this device (add / switch / remove), profile and language settings,
// device backup, and opt-in question saving. Storage is stated plainly: this session only, unless the
// farmer downloads a backup file to their own device.

const T = {
  en: { farmers: "Farmer profiles", active: "Active", switch: "Switch", remove: "Remove", addFarmer: "Add a farmer profile", add: "Add",
        profile: "Profile", name: "Name", location: "Location (village, district)", language: "App language", reply: "Spoken reply language",
        auto: "Match my language", save: "Save", saved: "Saved", storage: "Where your data is kept",
        storageText: "Profiles, fields and readings are kept on the AgriWise server for this session only. They are deleted 2 hours after your last action, when you tap Delete, or when the server restarts. To keep them, download a backup file to your own device and restore it later.",
        download: "Download my data", restore: "Restore from file", restored: "Restored", qTitle: "Save my questions to History",
        qNotice: "If you agree, AgriWise keeps the questions you choose to save, with their answers, in this session's History so you can read them again. They are not sent anywhere, are deleted with the session, and are deleted at once if you turn this off. Questions are never saved unless this is on.",
        agree: "Agree and turn on", off: "Turn off and delete saved questions", on: "On", savedList: "Saved questions", none: "Nothing saved yet.", del: "Delete",
        fields: "fields" },
  hi: { farmers: "किसान प्रोफ़ाइल", active: "सक्रिय", switch: "बदलें", remove: "हटाएँ", addFarmer: "नई किसान प्रोफ़ाइल जोड़ें", add: "जोड़ें",
        profile: "प्रोफ़ाइल", name: "नाम", location: "जगह (गाँव, ज़िला)", language: "ऐप की भाषा", reply: "बोलकर जवाब की भाषा",
        auto: "मेरी भाषा में", save: "सहेजें", saved: "सहेजा गया", storage: "आपका डेटा कहाँ रहता है",
        storageText: "प्रोफ़ाइल, खेत और माप AgriWise सर्वर पर सिर्फ़ इस सत्र के लिए रहते हैं। आखिरी काम के 2 घंटे बाद, मिटाएँ दबाने पर, या सर्वर दोबारा चालू होने पर ये मिट जाते हैं। इन्हें रखने के लिए अपने फ़ोन में बैकअप फ़ाइल डाउनलोड करें और बाद में वापस लाएँ।",
        download: "मेरा डेटा डाउनलोड करें", restore: "फ़ाइल से वापस लाएँ", restored: "वापस लाया गया", qTitle: "मेरे सवाल इतिहास में सहेजें",
        qNotice: "अगर आप सहमत हैं, तो AgriWise आपके चुने हुए सवाल और उनके जवाब इस सत्र के इतिहास में रखेगा ताकि आप उन्हें फिर पढ़ सकें। ये कहीं भेजे नहीं जाते, सत्र के साथ मिट जाते हैं, और यह बंद करते ही तुरंत मिट जाते हैं। यह चालू न हो तो कोई सवाल नहीं सहेजा जाता।",
        agree: "सहमत, चालू करें", off: "बंद करें और सहेजे सवाल मिटाएँ", on: "चालू", savedList: "सहेजे गए सवाल", none: "अभी कुछ नहीं सहेजा।", del: "मिटाएँ",
        fields: "खेत" },
} as const;

type Props = { lang: Language; getToken: () => Promise<string>; onProfile: (p: Profile) => void; onSwitched: () => void;
  saveQuestions: boolean; setSaveQuestions: (on: boolean) => void };

export function ProfilePanel({ lang, getToken, onProfile, onSwitched, saveQuestions, setSaveQuestions }: Props) {
  const s = T[lang];
  const [farmers, setFarmers] = useState<FarmerSummary[]>([]);
  const [profile, setProfile] = useState<Profile>({ display_name: null, language: lang, reply_mode: "auto", location: null });
  const [newF, setNewF] = useState<{ display_name: string; location: string; language: Language }>({ display_name: "", location: "", language: lang });
  const [saved, setSaved] = useState<SavedQuestion[]>([]);
  const [qOn, setQOn] = useState(false);
  const [msg, setMsg] = useState("");
  const file = useRef<HTMLInputElement>(null);

  const run = async (fn: (t: string) => Promise<void>) => { setMsg(""); try { await fn(await getToken()); } catch (e) { setMsg((e as Error).message); } };
  const load = (t: string) => Promise.all([listFarmers(t), getProfile(t), listSaved(t)]).then(([f, p, q]) => {
    setFarmers(f.farmers); setProfile(p); setSaved(q.items); setQOn(q.enabled);
  });
  useEffect(() => { void run(load); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, []);
  useEffect(() => { if (!qOn && saveQuestions) setSaveQuestions(false); }, [qOn, saveQuestions, setSaveQuestions]);

  const download = () => run(async (t) => {
    const data = await exportFarm(t);
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const a = document.createElement("a"); a.href = url; a.download = `agriwise-backup-${new Date().toISOString().slice(0, 10)}.json`;
    a.click(); URL.revokeObjectURL(url);
  });
  const restore = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]; e.target.value = "";
    if (!f || f.size > 1_000_000) return;
    void run(async (t) => {
      const r = await importFarm(t, JSON.parse(await f.text()));
      await load(t); onSwitched(); setMsg(`${s.restored}: ${r.restored.farmers} / ${r.restored.fields} ${s.fields}`);
    });
  };

  return (
    <>
      {msg && <p role="status" className="farm-muted"><strong>{msg}</strong></p>}
      <div className="farm-grid">
        <div className="farm-card">
          <h2>{s.farmers}</h2>
          <ul className="farm-fields">
            {farmers.map((f) => (
              <li key={f.farmer_id} aria-current={f.active}>
                <strong>{f.display_name || "—"}</strong>
                <span className="farm-muted"> · {f.location || ""} · {f.fields} {s.fields}</span>
                {f.active ? <span className="part-badge part-live" style={{ marginLeft: 8 }}>{s.active}</span> : (
                  <button className="farm-small" onClick={() => run(async (t) => {
                    const r = await activateFarmer(t, f.farmer_id); setFarmers(r.farmers); setProfile(r.profile); onProfile(r.profile); onSwitched();
                  })}>{s.switch}</button>
                )}
                {!f.active && farmers.length > 1 && (
                  <button className="farm-small" onClick={() => run(async (t) => { setFarmers((await removeFarmer(t, f.farmer_id)).farmers); })}>{s.remove}</button>
                )}
              </li>
            ))}
          </ul>
          <form className="fm-form" onSubmit={(e) => { e.preventDefault(); void run(async (t) => {
            const r = await createFarmer(t, { display_name: newF.display_name.trim() || null, location: newF.location.trim() || null, language: newF.language, reply_mode: "auto" });
            setFarmers(r.farmers); setNewF({ display_name: "", location: "", language: lang }); await load(t); onSwitched();
          }); }}>
            <strong style={{ gridColumn: "1 / -1" }}>{s.addFarmer}</strong>
            <label>{s.name}<input maxLength={40} value={newF.display_name} onChange={(e) => setNewF({ ...newF, display_name: e.target.value })} /></label>
            <label>{s.location}<input maxLength={40} value={newF.location} onChange={(e) => setNewF({ ...newF, location: e.target.value })} /></label>
            <label>{s.language}<select value={newF.language} onChange={(e) => setNewF({ ...newF, language: e.target.value as Language })}>
              <option value="hi">हिंदी</option><option value="en">English</option></select></label>
            <button className="farm-btn" type="submit">{s.add}</button>
          </form>
        </div>

        <div className="farm-card">
          <h2>{s.profile}</h2>
          <label>{s.name}<input value={profile.display_name ?? ""} maxLength={40} onChange={(e) => setProfile({ ...profile, display_name: e.target.value || null })} /></label>
          <label>{s.location}<input value={profile.location ?? ""} maxLength={40} onChange={(e) => setProfile({ ...profile, location: e.target.value || null })} /></label>
          <label>{s.language}<select value={profile.language} onChange={(e) => setProfile({ ...profile, language: e.target.value as Language })}>
            <option value="hi">हिंदी</option><option value="en">English</option></select></label>
          <label>{s.reply}<select value={profile.reply_mode} onChange={(e) => setProfile({ ...profile, reply_mode: e.target.value as Profile["reply_mode"] })}>
            <option value="auto">{s.auto}</option><option value="hi">हिंदी</option><option value="en">English</option></select></label>
          <button className="farm-btn" onClick={() => run(async (t) => {
            const p = await saveProfile(t, profile); setProfile(p); onProfile(p); setFarmers((await listFarmers(t)).farmers); setMsg(s.saved);
          })}>{s.save}</button>
        </div>
      </div>

      <div className="farm-card">
        <h3>{s.storage}</h3>
        <p className="farm-muted">{s.storageText}</p>
        <div className="be-actions">
          <button className="farm-btn" onClick={() => void download()}>⬇ {s.download}</button>
          <button className="farm-small" onClick={() => file.current?.click()}>⬆ {s.restore}</button>
          <input ref={file} type="file" accept="application/json,.json" hidden onChange={restore} />
        </div>
      </div>

      <div className="farm-card">
        <h3>{s.qTitle}{qOn && <span className="part-badge part-live" style={{ marginLeft: 8 }}>{s.on}</span>}</h3>
        <p className="farm-muted">{s.qNotice}</p>
        {!qOn ? (
          <button className="farm-btn" onClick={() => run(async (t) => { await grantConsent(t, C5, C5_NOTICE_VERSION); setQOn(true); setSaveQuestions(true); })}>{s.agree}</button>
        ) : (
          <>
            <label className="be-check"><input type="checkbox" checked={saveQuestions} onChange={(e) => setSaveQuestions(e.target.checked)} /> {s.qTitle}</label>
            <button className="farm-small" onClick={() => run(async (t) => { await withdrawConsent(t, C5); setQOn(false); setSaveQuestions(false); setSaved([]); })}>{s.off}</button>
          </>
        )}
        {qOn && <SavedList lang={lang} items={saved} onDelete={(id) => run(async (t) => { await deleteSaved(t, id); setSaved(saved.filter((x) => x.id !== id)); })} />}
      </div>
    </>
  );
}

export function SavedList({ lang, items, onDelete }: { lang: Language; items: SavedQuestion[]; onDelete?: (id: string) => void }) {
  const s = T[lang];
  return (
    <div>
      <h4>{s.savedList}</h4>
      {items.length === 0 ? <p className="farm-muted">{s.none}</p> : (
        <ul className="af">
          {items.map((q) => (
            <li key={q.id}><span className="af-icon" aria-hidden="true">💬</span>
              <div className="af-body">
                <div className="af-head"><strong>{q.question}</strong><span className="farm-muted">{q.at.slice(0, 16).replace("T", " ")}</span></div>
                <details><summary className="farm-muted">{q.field ? `${q.field} · ` : ""}{lang === "hi" ? "जवाब" : "Answer"}</summary>
                  <p style={{ whiteSpace: "pre-line" }}>{q.answer}</p></details>
                {onDelete && <button className="farm-small" onClick={() => onDelete(q.id)}>{s.del}</button>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
