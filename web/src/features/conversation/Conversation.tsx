import { useEffect, useRef, useState } from "react";
import { ApiError, askQuestion, speakAnswer, transcribePcm, type Answer, type Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";
import { ExampleChips } from "../ask/ExampleChips";
import { SatelliteInsightCard } from "../answer/SatelliteInsightCard";
import { satelliteInsight } from "../answer/satelliteInsight";
import { AnswerDataCharts } from "../area/AnswerDataCharts";
import { PartBadges } from "../answer/AnswerParts";
import { DemoQuestions } from "./DemoQuestions";
import { AnswerCards } from "../decide/DecisionCards";
import { detectLanguage } from "../ask/understand";
import { pcmToWav, type CaptureStats } from "./capture-core.js";
import { actionFor, replyLanguageFor, sanitizeContext, type ConvContext, type ConvEvent } from "./conversation-core.js";
import type { PlaybackStats } from "./playback-core.js";
import { NoSpeechError, playOnce, recordPhrase, wavFacts } from "./voice";

// Optional capture diagnostics for real-microphone testing: add ?capturedebug=1 to the URL.
// Shows durations and voice positions only (never audio or words).
const CAPTURE_DEBUG = typeof window !== "undefined" && new URLSearchParams(window.location.search).has("capturedebug");

// Voice conversation (after C3 and C1): listen → show the words briefly (correct or cancel) →
// think → speak the answer, with the full text always on screen. A follow-up question from the
// server is spoken and then answered by voice. "Stop" always ends everything immediately.

type Phase = "idle" | "preparing" | "listening" | "heard" | "thinking" | "speaking" | "answered" | "error";
const HEARD_MS = 3500;

export type ReplyMode = "auto" | Language;

// Reply language: a fixed choice, or Auto = the spoken language when a voice exists for it
// (Hindi or English, as detected by Qwen), else the language of the words. The answer is shown
// and spoken in that one language.
export function pickReplyLanguage(mode: ReplyMode, detected: string | null | undefined, text: string): Language {
  return replyLanguageFor({ mode, detected: detected ?? null, text, context: null, continuing: false, detect: detectLanguage });
}

type Props = {
  replyMode: ReplyMode;
  lang: Language;
  getToken: () => Promise<string>;
  areaId: string;
  demoMode: boolean;
  ttsOn: boolean;
  initialQuestion?: string;
  fieldId?: string | null;
  saveQuestions?: boolean;
  onType: (draft: string) => void;
  onExit: () => void;
};

export function Conversation({ replyMode, lang, getToken, areaId, demoMode, ttsOn, initialQuestion, fieldId = null, saveQuestions = false, onType, onExit }: Props) {
  const s = t[lang];
  const [phase, setPhase] = useState<Phase>("idle");
  const [level, setLevel] = useState(0);
  const [heard, setHeard] = useState("");
  // Demo questions panel open: questions are sent with the demo flag (only exact prompts get scripted answers).
  const [demoOn, setDemoOn] = useState(false);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [message, setMessage] = useState("");
  const [countdown, setCountdown] = useState(0);
  const abortRef = useRef<AbortController | null>(null);
  const [captureInfo, setCaptureInfo] = useState<CaptureStats | null>(null);
  // TEMPORARY debug (?capturedebug=1 only): the exact PCM sent to speech recognition for the most recent
  // recording, held in memory for local playback. Never saved, re-sent or logged; cleared on the next
  // recording, when the conversation closes, and when the page is left.
  const lastSentRef = useRef<Int16Array | null>(null);
  // Debug only: numbers about the last spoken reply (no text or audio).
  const [replyInfo, setReplyInfo] = useState<(PlaybackStats & { chars: number; bytes: number; wavDurationMs: number | null }) | null>(null);
  const [hasSent, setHasSent] = useState(false);
  const playbackAbort = useRef<AbortController | null>(null);
  const clearSent = () => { playbackAbort.current?.abort(); lastSentRef.current = null; setHasSent(false); };
  // Conversation context, browser memory only: validated topic IDs, structured details, reply
  // language. Never question text. Cleared on End, Cancel, leaving the page and unmount.
  const contextRef = useRef<ConvContext | null>(null);
  const continuingRef = useRef(false);          // next question continues the conversation (follow-up or suggestion)
  const heardTimer = useRef<number | null>(null);
  const detectedRef = useRef<string | null>(null);   // language Qwen detected for the last recording

  const clearHeardTimer = () => { if (heardTimer.current !== null) { window.clearInterval(heardTimer.current); heardTimer.current = null; } };
  const fresh = () => { abortRef.current?.abort(); clearHeardTimer(); const a = new AbortController(); abortRef.current = a; return a; };
  const stopAll = () => { abortRef.current?.abort(); abortRef.current = null; clearHeardTimer(); setLevel(0); setPhase("idle"); };
  const act = (event: ConvEvent) => {
    const x = actionFor(event);
    if (x.context === "clear") { contextRef.current = null; continuingRef.current = false; }
    if (x.playback === "stop") stopAll();
    if (x.next === "listen") void listen();
  };
  useEffect(() => () => { abortRef.current?.abort(); clearHeardTimer(); playbackAbort.current?.abort(); lastSentRef.current = null; contextRef.current = null; }, []);
  useEffect(() => {
    const onLeave = () => { playbackAbort.current?.abort(); lastSentRef.current = null; contextRef.current = null; continuingRef.current = false; };
    window.addEventListener("pagehide", onLeave);
    return () => window.removeEventListener("pagehide", onLeave);
  }, []);
  const playSent = async () => {
    const pcm = lastSentRef.current;
    if (!pcm) return;
    playbackAbort.current?.abort();
    const a = new AbortController();
    playbackAbort.current = a;
    try { await playOnce(new Blob([pcmToWav(pcm)], { type: "audio/wav" }), a.signal); } catch { /* stopped or blocked */ }
  };

  const fail = (err: unknown, a: AbortController) => {
    if (a.signal.aborted || (err instanceof DOMException && err.name === "AbortError")) return;
    const name = err instanceof DOMException ? err.name : "";
    const code = err instanceof ApiError ? err.code : "";
    setMessage(err instanceof NoSpeechError ? s.noSpeech
      : name === "NotAllowedError" ? s.micDenied : name === "NotFoundError" ? s.micMissing
      : code === "SPEECH_UNAVAILABLE" ? s.speechDown : s.convError);
    setPhase("error");
  };

  const listen = async () => {
    const a = fresh();
    setMessage("");
    // "Listening" appears only once real audio frames are arriving (onReady).
    if (CAPTURE_DEBUG) clearSent();   // the previous recording's debug audio is dropped first
    setPhase("preparing");
    try {
      const { pcm, stats } = await recordPhrase(a.signal, setLevel, () => { if (!a.signal.aborted) setPhase("listening"); });
      if (CAPTURE_DEBUG) { setCaptureInfo(stats); lastSentRef.current = pcm; setHasSent(true); }
      setLevel(0);
      setPhase("thinking");
      const token = await getToken();
      // Speech may be Hindi, English or mixed: Qwen detects the language ("auto").
      const r = await transcribePcm(token, pcm, "auto", a.signal);
      if (a.signal.aborted) return;
      detectedRef.current = r.detected_language ?? null;
      const text = r.transcript.trim();
      if (!text) throw new NoSpeechError();
      // At the length limit the recording stopped while the farmer may still be talking: say so, and
      // wait for Confirm / correct instead of sending automatically.
      showHeard(text, a, stats.reason === "limit");
    } catch (err) { fail(err, a); }
  };

  // Show the words for a few seconds: the farmer can send now, correct by typing, or cancel.
  const [limitHit, setLimitHit] = useState(false);
  const showHeard = (text: string, a: AbortController, atLimit = false) => {
    setHeard(text);
    setLimitHit(atLimit);
    setPhase("heard");
    if (atLimit) return;
    const until = Date.now() + HEARD_MS;
    setCountdown(Math.ceil(HEARD_MS / 1000));
    heardTimer.current = window.setInterval(() => {
      const left = until - Date.now();
      setCountdown(Math.max(0, Math.ceil(left / 1000)));
      if (left <= 0) { clearHeardTimer(); if (!a.signal.aborted) void send(text); }
    }, 250);
  };

  const send = async (text: string) => {
    const a = fresh();
    // Only the new words are sent; the earlier topic travels as validated context, never as text.
    const ctx = contextRef.current;
    const replyLang: Language = replyLanguageFor({ mode: replyMode, detected: detectedRef.current, text, context: ctx,
      continuing: continuingRef.current, detect: detectLanguage });
    continuingRef.current = false;
    detectedRef.current = null;
    setPhase("thinking");
    try {
      const token = await getToken();
      const ans = await askQuestion(token, areaId, replyLang, text, ctx, fieldId, saveQuestions, demoOn);
      if (a.signal.aborted) return;
      setAnswer(ans);
      const followUp = ans.status === "follow_up";
      contextRef.current = sanitizeContext(ans.context);
      continuingRef.current = followUp;
      if (ttsOn && ans.answer_id && ans.answer_text) {
        setPhase("speaking");
        try {
          const wavBlob = await speakAnswer(token, ans.answer_id, a.signal);
          const facts = CAPTURE_DEBUG ? await wavFacts(wavBlob) : null;
          const played = await playOnce(wavBlob, a.signal);
          if (CAPTURE_DEBUG && facts) setReplyInfo({ chars: ans.answer_text.length, ...facts, ...played });
        } catch (err) {
          if (CAPTURE_DEBUG && (err as { stats?: PlaybackStats }).stats) setReplyInfo((r) => ({ ...(r ?? { chars: ans.answer_text!.length, bytes: 0, wavDurationMs: null }), ...(err as { stats: PlaybackStats }).stats }));
          if (a.signal.aborted) return;
          setMessage(err instanceof DOMException && err.name === "NotAllowedError" ? s.voiceBlocked : s.voiceFailed);
        }
      }
      if (a.signal.aborted) return;
      if (actionFor(followUp ? "answer_follow_up" : "answer_ok").next === "listen") void listen(); else setPhase("answered");
    } catch (err) { fail(err, a); }
  };

  useEffect(() => {
    if (initialQuestion) void send(initialQuestion); else void listen();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const status = phase === "preparing" ? `⏳ ${s.convPreparing}` : phase === "listening" ? `🎤 ${s.convListening}` : phase === "thinking" ? `💭 ${s.convThinking}`
    : phase === "speaking" ? `🔊 ${s.convSpeaking}` : phase === "heard" ? `👂 ${s.heardHeading}` : "";
  const busy = phase === "preparing" || phase === "listening" || phase === "thinking" || phase === "speaking" || phase === "heard";
  const isSample = (answer?.data_used ?? []).some((d) => d.provenance === "demo");
  const hasSatelliteAnswer = (answer?.data_used ?? []).some((d) => d.data_type === "satellite_ndvi" || d.data_type === "demo_satellite");

  return (
    <section className="conversation" aria-live="polite">
      <div className="conversation-hero" data-phase={phase}>
        {busy ? <p className="conversation-state">{status}</p>
              : <p className="conversation-state">{s.convReady}</p>}
        {phase === "listening" && (
          <div aria-hidden="true" className="conversation-level">
            <div style={{ width: `${Math.round(level * 100)}%` }} />
          </div>
        )}
        {continuingRef.current && phase === "listening" && <p className="conversation-followup">{s.convAnswerFollowUp}</p>}
        {busy
          ? <>
              {phase === "speaking" && <button className="conversation-interrupt" style={ui.primary} onClick={() => act("interrupt")}>🎤 {s.convInterrupt}</button>}
              <button className="conversation-stop" onClick={() => act("stop")}>■ {s.stop.replace("■ ", "")}</button>
            </>
          : <button className="conversation-mic" aria-label={s.convAsk} onClick={() => { continuingRef.current = false; void listen(); }}>🎤</button>}
        {!busy && <p className="conversation-prompt">{s.convAsk}</p>}
      </div>

      {phase === "heard" && (
        <div className="conversation-heard">
          <p className="conversation-overline">{s.heardHeading}</p>
          <p className="conversation-quote">“{heard}”</p>
          {limitHit ? <p role="alert" className="conversation-alert">{s.convLimit}</p>
            : <p className="conversation-countdown">{s.convSendingIn.replace("{n}", String(countdown))}</p>}
          <button style={ui.primary} onClick={() => { clearHeardTimer(); void send(heard); }}>{s.confirm}</button>
          <button style={ui.secondary} onClick={() => { stopAll(); onType(heard); }}>{s.typeOrCorrect}</button>
          <button style={ui.secondary} onClick={() => act("cancel")}>{s.cancel}</button>
        </div>
      )}

      {!demoMode && <DemoQuestions lang={lang} open={demoOn} onToggle={setDemoOn} disabled={busy}
        onAsk={(q) => { setDemoOn(true); continuingRef.current = false; void send(q); }} />}
      {answer?.demo_script && <p className="demo-q-tag">🎬 {lang === "hi" ? "डेमो बातचीत का तय जवाब" : "Curated demo-conversation answer"}</p>}
      {message && <p role="alert" className="conversation-alert">{message}</p>}
      {CAPTURE_DEBUG && replyInfo && (
        <p style={{ fontFamily: "ui-monospace, monospace", fontSize: 13, color: "#46594f" }}>
          reply: text={replyInfo.chars} chars · wav={replyInfo.bytes} bytes · wav duration={replyInfo.wavDurationMs ?? "–"} ms ·
          player duration={replyInfo.elementDurationMs ?? "–"} ms · started after {replyInfo.startDelayMs ?? "–"} ms ·
          stopped at {replyInfo.endedAtMs} ms · {replyInfo.reason}
        </p>
      )}
      {CAPTURE_DEBUG && captureInfo && (
        <p style={{ fontFamily: "ui-monospace, monospace", fontSize: 13, color: "#46594f" }}>
          capture: ended={captureInfo.reason} · captured={captureInfo.capturedMs} ms · sent={captureInfo.sentMs} ms ·
          first voice at {captureInfo.firstVoiceMs ?? "–"} ms · last voice ends {captureInfo.lastVoiceMs ?? "–"} ms ·
          silent start skipped={captureInfo.skippedSilentMs} ms · threshold={captureInfo.threshold}
          {hasSent && <> · sent audio={lastSentRef.current ? Math.round(lastSentRef.current.length / 16) : 0} ms{" "}
            <button type="button" className="conversation-secondary" onClick={() => { void playSent(); }}>▶ Play what was sent</button></>}
        </p>
      )}

      {answer && phase !== "heard" && (
        <div className="conversation-answer">
          {isSample && <span className="mock-data-label">{s.sampleAnswer}</span>}
          <PartBadges answer={answer} />
          <p className="conversation-answer-text">{answer.answer_text}</p>
          {/* Same card and rules as the typed answer view: built only from the validated data_used. */}
          {hasSatelliteAnswer && <SatelliteInsightCard lang={lang} insight={satelliteInsight(answer.data_used ?? [], answer.area?.note)} />}
          <AnswerDataCharts used={answer.data_used ?? []} lang={lang} />
          <AnswerCards cards={answer.cards} lang={lang} />
          {(answer.details?.length ?? 0) > 0 && (
            <details className="conversation-details">
              <summary>{s.convDetails}</summary>
              <ul>
                {answer.details!.map((d) => <li key={d}>{d}</li>)}
              </ul>
            </details>
          )}
          {!busy && (answer.suggestions?.length ?? 0) > 0 && (
            <div className="conversation-suggestions">
              <p className="conversation-overline">{s.convSuggestions}</p>
              {answer.suggestions!.map((g) => (
                <button key={g.id} style={ui.secondary} onClick={() => { continuingRef.current = true; void send(g.text); }}>{g.text}</button>
              ))}
            </div>
          )}
        </div>
      )}

      {!busy && (
        <div className="conversation-actions">
          <button style={ui.secondary} onClick={() => { stopAll(); onType(""); }}>{s.typeInsteadBtn}</button>
          <button style={ui.secondary} onClick={() => { act("end"); onExit(); }}>{s.convEnd}</button>
          <ExampleChips lang={lang} demoMode={demoMode} onPick={(q) => { continuingRef.current = false; void send(q); }} />
          {ttsOn && <p className="conversation-voice-credits">{s.voiceCredits}</p>}
        </div>
      )}
    </section>
  );
}
