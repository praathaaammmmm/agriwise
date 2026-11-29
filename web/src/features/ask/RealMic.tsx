import { useEffect, useRef, useState } from "react";
import { ApiError, transcribeAudio, transcribePcm, type Language } from "../../api/client";
import { ui } from "../../components/ui";
import { t } from "../../i18n/strings";

// Stage 2: real microphone capture, shown only after C3 and only when the API reports
// the local speech engine. One phrase per turn; the recording ends after a pause.
// The audio is sent once to the AgriWise PC for transcription and never kept in the
// browser. The transcript stays on the phone until C1. Capture, voice-activity and
// cancel patterns are adapted from the project owner's receptionist_demo (no clinic code).

type Props = {
  lang: Language;
  getToken: () => Promise<string>;
  // Every transcript goes to the "I heard" screen, marked if low confidence. Nothing is guessed silently.
  onText: (text: string, lowConfidence: boolean, detected?: string | null) => void;
  // Qwen3-ASR engine: the recording is converted in memory to 16 kHz PCM before upload.
  pcm?: boolean;
  onType: () => void;
};

type State =
  | { kind: "starting" }
  | { kind: "listening" }
  | { kind: "transcribing" }
  | { kind: "error"; message: string };

// Everything one attempt owns. Cleanup only ever touches its own turn, so a late
// onstop from a cancelled attempt cannot stop a retry's microphone or timer.
type Turn = {
  stream: MediaStream | null;
  ctx: AudioContext | null;
  timer: number | null;
  recorder: MediaRecorder | null;
  abort: AbortController | null;
  cancelled: boolean;
  voicedMs: number;
};

const MIME_TYPES = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/webm", "audio/mp4"];
const FRAME_MS = 30;
const CALIBRATE_MS = 240;
const SILENCE_MS = 800;
const NO_SPEECH_MS = 6000;
const MAX_MS = 15000;
const MIN_VOICED_MS = 250;

// Qwen engine: decode the recording in the browser and resample to 16 kHz mono 16-bit PCM.
async function toPcm16k(blob: Blob): Promise<Int16Array> {
  const ctx = new AudioContext();
  try {
    const decoded = await ctx.decodeAudioData(await blob.arrayBuffer());
    const length = Math.max(1, Math.ceil(decoded.duration * 16000));
    const offline = new OfflineAudioContext(1, length, 16000);
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start();
    const samples = (await offline.startRendering()).getChannelData(0);
    const pcm = new Int16Array(samples.length);
    for (let i = 0; i < samples.length; i++) {
      const v = Math.max(-1, Math.min(1, samples[i]));
      pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
    }
    return pcm;
  } finally {
    ctx.close().catch(() => undefined);
  }
}

function releaseTurn(turn: Turn) {
  if (turn.timer !== null) { window.clearInterval(turn.timer); turn.timer = null; }
  turn.stream?.getTracks().forEach((track) => track.stop());
  turn.stream = null;
  turn.ctx?.close().catch(() => undefined);
  turn.ctx = null;
}

export function RealMic({ lang, getToken, onText, onType, pcm = false }: Props) {
  const s = t[lang];
  const [state, setState] = useState<State>({ kind: "starting" });
  const [level, setLevel] = useState(0);
  const currentRef = useRef<Turn | null>(null);

  const isStale = (turn: Turn) => turn.cancelled || currentRef.current !== turn;

  const micError = (err: unknown): string => {
    const name = err instanceof DOMException ? err.name : "";
    if (name === "NotAllowedError") return s.micDenied;
    if (name === "NotFoundError") return s.micMissing;
    if (name === "NotReadableError") return s.micBusy;
    if (name === "SecurityError") return s.micInsecure;
    return s.micFailed;
  };

  const send = async (blob: Blob, turn: Turn) => {
    setState({ kind: "transcribing" });
    turn.abort = new AbortController();
    try {
      const token = await getToken();
      // Speech is transcribed, never translated. The Qwen engine gets 16 kHz PCM converted in memory and
      // always detects the spoken language itself ("auto"): forcing the selected language made Qwen write
      // Hindi speech as English when English was selected. The selected language (हिंदी or English) sets
      // the interface and reply language only. The Whisper engine (rollback only) still gets the selected
      // language and the recording as recorded.
      let result: { transcript: string; low_confidence: boolean; detected_language?: string | null };
      if (pcm) {
        result = await transcribePcm(token, await toPcm16k(blob), "auto", turn.abort.signal);
      } else {
        result = await transcribeAudio(token, blob, lang, turn.abort.signal);
      }
      if (isStale(turn)) return; // late result from a cancelled or replaced attempt
      const text = result.transcript.trim();
      if (!text) { setState({ kind: "error", message: s.noSpeech }); return; }
      onText(text, result.low_confidence, result.detected_language ?? null);
    } catch (err) {
      if (isStale(turn)) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
      const code = err instanceof ApiError ? err.code : "";
      setState({ kind: "error", message: code === "SPEECH_UNAVAILABLE" || code === "SERVICE_UNAVAILABLE" ? s.speechDown : s.noSpeech });
    }
  };

  const cancel = () => {
    const turn = currentRef.current;
    if (!turn) return;
    turn.cancelled = true;
    turn.abort?.abort();
    if (turn.recorder?.state === "recording") turn.recorder.stop();
    releaseTurn(turn);
  };

  const start = async () => {
    cancel();
    const turn: Turn = {
      stream: null, ctx: null, timer: null, recorder: null, abort: null, cancelled: false, voicedMs: 0,
    };
    currentRef.current = turn;
    setLevel(0);
    setState({ kind: "starting" });
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setState({ kind: "error", message: s.micFailed });
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
      });
    } catch (err) {
      if (!isStale(turn)) setState({ kind: "error", message: micError(err) });
      return;
    }
    if (isStale(turn)) { stream.getTracks().forEach((tr) => tr.stop()); return; }
    turn.stream = stream;

    const mimeType = MIME_TYPES.find((m) => MediaRecorder.isTypeSupported(m));
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    turn.recorder = recorder;
    let chunks: Blob[] = [];
    recorder.ondataavailable = (e) => { if (e.data.size > 0) chunks.push(e.data); };
    recorder.onstop = () => {
      releaseTurn(turn); // only this attempt's stream, context and timer
      const blob = new Blob(chunks, { type: recorder.mimeType || mimeType || "audio/webm" });
      chunks = []; // the browser keeps no copy
      if (isStale(turn)) return;
      if (turn.voicedMs < MIN_VOICED_MS) { setState({ kind: "error", message: s.noSpeech }); return; } // never uploaded
      void send(blob, turn);
    };

    // Voice activity: calibrate the noise floor, then end after a pause, no speech, or the time limit.
    const ctx = new AudioContext();
    turn.ctx = ctx;
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    const started = performance.now();
    let floor = 0;
    let floorFrames = 0;
    let heard = false;
    let lastVoice = started;
    turn.timer = window.setInterval(() => {
      analyser.getFloatTimeDomainData(buf);
      let sum = 0;
      for (const v of buf) sum += v * v;
      const rms = Math.sqrt(sum / buf.length);
      const now = performance.now();
      const elapsed = now - started;
      if (!isStale(turn)) setLevel(Math.min(1, rms * 8));
      if (elapsed < CALIBRATE_MS) { floor += rms; floorFrames += 1; return; }
      const threshold = Math.max(0.012, (floorFrames ? floor / floorFrames : 0) * 3);
      if (rms > threshold) {
        heard = true; lastVoice = now; turn.voicedMs += FRAME_MS;
      }
      const done = (heard && now - lastVoice > SILENCE_MS) || (!heard && elapsed > NO_SPEECH_MS) || elapsed > MAX_MS;
      if (done && recorder.state === "recording") recorder.stop();
    }, FRAME_MS);

    recorder.start(250);
    setState({ kind: "listening" });
  };

  const stopNow = () => {
    const recorder = currentRef.current?.recorder;
    if (recorder?.state === "recording") recorder.stop();
  };

  useEffect(() => {
    void start();
    return cancel; // leaving the screen always releases the microphone and aborts the upload
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <section aria-live="polite">
      <div style={{ ...ui.hero, textAlign: "center" }}>
        {(state.kind === "starting" || state.kind === "listening") && (
          <>
            <p style={{ fontSize: 26, fontWeight: 700, margin: "4px 0 6px" }}>🎤 {s.listening}</p>
            <p style={{ fontSize: 16, margin: 0, opacity: 0.9 }}>{s.listeningHint}</p>
            <div aria-hidden="true" style={{ height: 12, borderRadius: 999, background: "rgba(255,255,255,0.2)", margin: "18px 0 6px", overflow: "hidden" }}>
              <div style={{ width: `${Math.round(level * 100)}%`, height: "100%", background: "#9be15d", transition: "width 60ms linear" }} />
            </div>
            <button style={ui.onDark} onClick={stopNow} disabled={state.kind !== "listening"}>{s.stop}</button>
          </>
        )}
        {state.kind === "transcribing" && <p style={{ fontSize: 22, fontWeight: 700 }}>⏳ {s.transcribing}</p>}
        {state.kind === "error" && <p role="alert" style={{ fontSize: 20, fontWeight: 600 }}>{state.message}</p>}
      </div>
      {state.kind === "error" && (
        <button style={ui.primary} onClick={() => { void start(); }}>{s.tryMicAgain}</button>
      )}
      <button style={ui.secondary} onClick={() => { cancel(); onType(); }}>{s.typeInsteadBtn}</button>
    </section>
  );
}
