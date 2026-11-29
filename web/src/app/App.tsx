import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ApiError, C1, C1_NOTICE_VERSION, C3, C3_NOTICE_VERSION, askQuestion, createArea, deleteSession, QWEN_ENGINE,
  getHealth, grantConsent, listVillages, startSession,
  type Answer, type Health, type Language, type Village,
} from "../api/client";
import { FieldArt } from "../components/FieldArt";
import { JourneyBar, JourneyList, type JourneyStage } from "../components/JourneySteps";
import { Notice } from "../components/Notice";
import { color, ui } from "../components/ui";
import { AnswerView } from "../features/answer/AnswerView";
import { Heard } from "../features/ask/Heard";
import { RealMic } from "../features/ask/RealMic";
import { SimulatedMic } from "../features/ask/SimulatedMic";
import { TypeQuestion } from "../features/ask/TypeQuestion";
import { detectIntent, detectLanguage, detectSwitch } from "../features/ask/understand";
import { Landing, SiteHeader } from "../features/home/Landing";
import { c1Notice, c3Notice, fixedText, t } from "../i18n/strings";

// Flow: Home → (mic | type) → "I heard" (on the phone) → [unsupported: explain, send nothing]
// → C1 once → area + answer → answer screen. With the local engine, C3 comes before recording
// and only the audio reaches the PC before C1. Nothing derived from the transcript (question
// or village) reaches the API before C1. The village is always the fictional Sample village.
type Question = { text: string; lang: Language };
type Step =
  | { kind: "home"; message?: string }
  | { kind: "type" }
  | { kind: "c3" }
  | { kind: "mic" }
  | { kind: "heard"; text: string; source: "voice" | "typed"; low: boolean; detected?: string | null }
  | { kind: "c1"; q: Question }
  | { kind: "answer"; q: Question; areaId: string; answer: Answer }
  | { kind: "unsupported"; text: string };

const SAMPLE_VILLAGE_ID = "sample-village";

const stageOf = (step: Step): JourneyStage =>
  step.kind === "answer" ? 3 : step.kind === "heard" || step.kind === "c1" ? 2 : 1;

export function App() {
  const [health, setHealth] = useState<Health | null | "unavailable">(null);
  const [villages, setVillages] = useState<Village[]>([]);
  const [lang, setLang] = useState<Language>("en");
  const [token, setToken] = useState<string | null>(null);
  const tokenRef = useRef<string | null>(null);
  const [c1, setC1] = useState(false);
  // Real recording consent (C3), recorded on the server. Used only with the local speech engine.
  const [c3, setC3] = useState(false);
  // TEMPORARY development-only Whisper vs Qwen comparison; reported by the API, off by default.
  const [step, setStep] = useState<Step>({ kind: "home" });
  const [history, setHistory] = useState<Step[]>([]);
  // The question being asked; kept when going back or changing the question.
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const s = t[lang];

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth("unavailable"));
    listVillages().then(setVillages).catch(() => setVillages([]));
  }, []);

  const sampleVillage = villages.find((v) => v.village_id === SAMPLE_VILLAGE_ID) ?? null;
  const villageName = sampleVillage ? (lang === "hi" ? sampleVillage.name_hi : sampleVillage.name_en) : "";

  // Navigation: forward pushes the current screen; Back pops it.
  const go = (next: Step) => { setHistory((h) => [...h, step]); setStep(next); };
  const goHome = (message?: string) => { setHistory([]); setStep({ kind: "home", message }); };
  const back = () => {
    const h = [...history];
    let prev = h.pop();
    // Once a consent is accepted, Back skips its screen.
    while (prev && ((prev.kind === "c1" && c1) || (prev.kind === "c3" && c3))) prev = h.pop();
    setHistory(h);
    setStep(prev ?? { kind: "home" });
  };

  const resetAll = () => {
    tokenRef.current = null; setToken(null); setC1(false); setC3(false); setDraft("");
    goHome();
  };

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
    } catch (err) {
      const code = err instanceof ApiError ? err.code : "SERVICE_UNAVAILABLE";
      if (code === "SESSION_EXPIRED") resetAll();
      else if (code === "CONSENT_REQUIRED") { setC1(false); setC3(false); goHome(); }
      else setHealth("unavailable");
    } finally {
      setBusy(false);
    }
  };

  // The ref gives every call in the same action the token just created (state updates
  // are not visible until the next render, which previously started a second session).
  const ensureSession = async (): Promise<string> => {
    if (tokenRef.current) return tokenRef.current;
    const tok = await startSession();
    tokenRef.current = tok;
    setToken(tok);
    return tok;
  };

  // Only called after C1: sends the Sample village, then the confirmed question, directly.
  // The app does not call /readback; the pre-C1 "I heard" screen replaces it.
  const submit = async (q: Question) => {
    const tok = await ensureSession();
    const areaId = await createArea(tok, SAMPLE_VILLAGE_ID);
    const answer = await askQuestion(tok, areaId, q.lang, q.text);
    go({ kind: "answer", q, areaId, answer });
  };

  // Runs on the phone. Nothing is sent here: show the exact words for confirmation.
  const showHeard = (text: string, source: "voice" | "typed", low: boolean, detected?: string | null) => {
    setDraft(text);
    const sw = detectSwitch(text);
    if (sw && detectIntent(text) === "unsupported") { setLang(sw); goHome(); return; }
    setLang(detectLanguage(text));
    go({ kind: "heard", text, source, low, detected });
  };

  // After Confirm, still on the phone: unsupported questions send nothing; supported ones go to C1.
  const confirmHeard = async (text: string) => {
    if (detectIntent(text) === "unsupported") { go({ kind: "unsupported", text }); return; }
    if (!sampleVillage) { go({ kind: "home", message: s.villageMissing }); return; }
    const q: Question = { text, lang };
    if (!c1) { go({ kind: "c1", q }); return; }
    await submit(q);
  };

  const demo = health !== null && health !== "unavailable" && health.data_mode === "demo";
  // Real recording only when the API reports the local speech engine; otherwise the Stage 1 preview.
  const engine = health !== null && health !== "unavailable" ? health.providers.speech_to_text : "";
  // Qwen3-ASR is the MVP engine; Whisper ("local_whisper") remains supported for rollback only.
  const realSpeech = engine === QWEN_ENGINE || engine === "local_whisper";
  const openMic = () => go(realSpeech && !c3 ? { kind: "c3" } : { kind: "mic" });
  const stage = stageOf(step);

  let screen: ReactNode;
  if (health === null) {
    screen = <p style={ui.big}>…</p>;
  } else if (health === "unavailable") {
    screen = (
      <section style={ui.card}>
        <h1 style={{ marginTop: 0 }}>{s.unavailableTitle}</h1>
        <p style={ui.big}>{s.unavailableBody}</p>
      </section>
    );
  } else if (step.kind === "home") {
    // A healthy Home renders the landing page (see the return below), so this is never shown.
    screen = null;
  } else if (step.kind === "type") {
    screen = <TypeQuestion key={draft} lang={lang} initial={draft} onSend={(text) => showHeard(text, "typed", false)} />;
  } else if (step.kind === "c3") {
    screen = (
      <Notice notice={c3Notice[lang]} agree={s.agree} decline={s.decline} busy={busy}
        onAgree={() => run(async () => {
          // Starting a session sends no farmer data; the C3 record must exist before any recording.
          const tok = await ensureSession();
          await grantConsent(tok, C3, C3_NOTICE_VERSION);
          setC3(true);
          go({ kind: "mic" });
        })}
        onDecline={() => goHome(s.c3Declined)} />
    );
  } else if (step.kind === "mic") {
    screen = realSpeech
      ? <RealMic lang={lang} getToken={ensureSession} pcm={engine === QWEN_ENGINE}
          onText={(text, low, detected) => showHeard(text, "voice", low, detected)}
          onType={() => go({ kind: "type" })} />
      : <SimulatedMic lang={lang} onPick={(text) => showHeard(text, "voice", false)} />;
  } else if (step.kind === "heard") {
    screen = (
      <Heard lang={lang} text={step.text} source={step.source} lowConfidence={step.low} detected={step.detected} villageName={villageName}
        onConfirm={() => run(() => confirmHeard(step.text))}
        onRetry={step.source === "voice" ? openMic : undefined}
        onCorrect={() => { setDraft(step.text); go({ kind: "type" }); }} />
    );
  } else if (step.kind === "c1") {
    screen = (
      <>
        <p style={{ ...ui.big, fontWeight: 700 }}>{s.c1Summary}</p>
        {sampleVillage && <span className="village-pill">🏷️ {s.villageLabel}: {villageName}</span>}
        <Notice notice={c1Notice[lang]} agree={s.agree} decline={s.decline} busy={busy}
          onAgree={() => run(async () => {
            const tok = await ensureSession();
            await grantConsent(tok, C1, C1_NOTICE_VERSION);
            setC1(true);
            await submit(step.q);
          })}
          onDecline={() => goHome(s.c1Declined)} />
      </>
    );
  } else if (step.kind === "answer") {
    screen = (
      <AnswerView lang={lang} answer={step.answer}
        onAskAnother={() => { setDraft(""); goHome(); }}
        onTryAgain={() => { setDraft(step.q.text); go({ kind: "type" }); }} />
    );
  } else {
    screen = (
      <section>
        {/* Nothing was sent to the API for this question. */}
        <div className="speech-bubble">
          <p style={{ fontSize: 16, margin: "0 0 6px", color: color.muted }}>{s.heardHeading}</p>
          <p style={{ ...ui.big, fontWeight: 700, margin: 0 }}>“{step.text}”</p>
        </div>
        <div style={ui.card}>
          <p style={{ ...ui.big, marginTop: 0 }}>{fixedText.unsupported[lang]}</p>
          <p style={ui.status}>{s.canAnswer}</p>
        </div>
        <button style={ui.primary} onClick={openMic}>{s.tryMicAgain}</button>
        <button style={ui.secondary} onClick={() => { setDraft(step.text); go({ kind: "type" }); }}>{s.typeOrCorrect}</button>
      </section>
    );
  }

  const showBack = health !== null && health !== "unavailable" && step.kind !== "home";
  const healthy = health !== null && health !== "unavailable";
  // From Home: the landing page's "Start speaking" enters the existing mic flow (C3 first when
  // required) and "Try a sample question" opens the existing typing screen with its examples.
  const startFromHome = () => { setDraft(""); openMic(); };
  const sampleFromHome = () => { setDraft(""); go({ kind: "type" }); };
  const header = (
    <SiteHeader lang={lang} setLang={setLang} showNav={healthy && step.kind === "home"}
      onHome={() => { if (!busy) goHome(); }} onStart={startFromHome} />
  );

  if (healthy && step.kind === "home") {
    return (
      <div className="site">
        {header}
        <Landing lang={lang} setLang={setLang} demo={demo} realSpeech={realSpeech} message={step.message}
          onStart={startFromHome} onSample={sampleFromHome} />
        {token && (
          <div className="lp-wrap lp-delete">
            <button style={ui.small} disabled={busy}
              onClick={() => run(async () => { await deleteSession(token); resetAll(); })}>{s.deleteData}</button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="site">
    {header}
    <div className="layout">
      {/* Desktop presentation panel: brand, field scenery, the journey and the honest limits. */}
      <aside className="side" aria-label={s.journeyTitle}>
        <p className="side-brand">🌿 AgriWise</p>
        <p className="side-tagline">{s.tagline}</p>
        <div className="side-art"><FieldArt height={260} idSuffix="side" /></div>
        <p className="side-title">{s.journeyTitle}</p>
        <JourneyList lang={lang} now={stage} />
        <p className="side-note">🌾 <span>{s.sideNoteArea}</span></p>
        {demo && <p className="side-note">🏷️ <span>{s.sideNoteSample}</span></p>}
        <p className="side-note">🎤 <span>{realSpeech ? s.sideNoteVoiceReal : s.sideNoteVoice}</span></p>
      </aside>

      <div className="phone">
        <div className="phone-hero">
          <FieldArt idSuffix="phone" />
          <div className="phone-top">
            <span className="phone-brand">🌿 AgriWise</span>
          </div>
        </div>

        <main className="sheet">
          {demo && <div role="status" className="demo-banner">{s.demoBanner}</div>}
          <div role="note" className="stage-strip">{realSpeech ? s.stripReal : s.stageStrip}</div>
          {health !== null && health !== "unavailable" && <JourneyBar lang={lang} now={stage} />}
          {showBack && <button className="back-btn" disabled={busy} onClick={back}>{s.back}</button>}
          {screen}
          <footer className="app-footer">
            <span style={{ fontSize: 15, color: color.muted }}>{realSpeech ? s.spokenStatusReal : s.spokenStatus}</span>
            {token && (
              <button style={ui.small} disabled={busy}
                onClick={() => run(async () => { await deleteSession(token); resetAll(); })}>{s.deleteData}</button>
            )}
          </footer>
        </main>
      </div>
    </div>
    </div>
  );
}
