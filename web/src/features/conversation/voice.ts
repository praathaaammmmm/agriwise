// Voice helpers for the conversation screen (the ONLY microphone capture path in the app:
// Start conversation, follow-ups and both "Try again" buttons all use recordPhrase).
//
// Capture (capture-core.js, unit-tested): every audio frame from the microphone goes into a Capture.
// "Ready" (and so the "Listening" label) fires on the first frame with real microphone signal, not
// on digital-silence frames from a stream that is still starting. Nothing is trimmed at either end;
// voice detection only decides when the turn ends. Resampling to 16 kHz and PCM conversion are pure
// functions with duration tests. Audio is never kept: tracks stopped, context closed, buffers dropped.

import { Capture, resampleTo16k, toInt16, type CaptureStats } from "./capture-core.js";
import { playToEnd, wavDurationMs, type PlaybackStats } from "./playback-core.js";

const FRAME_SAMPLES = 1024;

export class NoSpeechError extends Error {}

/** Record one phrase. Resolves with 16 kHz mono 16-bit PCM and duration stats (numbers only). */
export async function recordPhrase(signal: AbortSignal, onLevel: (level: number) => void, onReady: () => void):
  Promise<{ pcm: Int16Array; stats: CaptureStats }> {
  if (!navigator.mediaDevices?.getUserMedia) throw new DOMException("", "NotSupportedError");
  // Echo cancellation stays on (the reply is spoken aloud); noise suppression and automatic gain are
  // off because they can damp the first sound while they adapt.
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
  });
  if (signal.aborted) { stream.getTracks().forEach((t) => t.stop()); throw new DOMException("", "AbortError"); }
  const ctx = new AudioContext();
  const source = ctx.createMediaStreamSource(stream);
  const proc = ctx.createScriptProcessor(FRAME_SAMPLES, 1, 1);
  const capture = new Capture(ctx.sampleRate);

  const release = () => {
    proc.onaudioprocess = null;
    try { source.disconnect(); proc.disconnect(); } catch { /* already disconnected */ }
    stream.getTracks().forEach((t) => t.stop());
  };

  try {
    await ctx.resume();
    const result = await new Promise<"stop" | "limit" | "no_speech">((resolve, reject) => {
      const onAbort = () => reject(new DOMException("", "AbortError"));
      signal.addEventListener("abort", onAbort, { once: true });
      proc.onaudioprocess = (e) => {
        const data = new Float32Array(e.inputBuffer.getChannelData(0)); // copy: the browser reuses the buffer
        const r = capture.push(data);
        if (r.becameReady) onReady();
        if (r.state === "waiting") return;
        let sum = 0;
        for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
        onLevel(Math.min(1, Math.sqrt(sum / data.length) * 8));
        if (r.state === "stop" || r.state === "limit" || r.state === "no_speech") { signal.removeEventListener("abort", onAbort); resolve(r.state); }
      };
      source.connect(proc);
      proc.connect(ctx.destination); // required for processing in some browsers; output is silent
    });
    release();
    const { samples, stats } = capture.finalize(result);
    if (result === "no_speech") throw new NoSpeechError();
    return { pcm: toInt16(resampleTo16k(samples, ctx.sampleRate)), stats };
  } finally {
    release();
    ctx.close().catch(() => undefined);
  }
}

/** Play a WAV blob once; resolves (with timing stats) only when playback has really ended.
 *  The blob URL is always revoked and the element released afterwards. */
export async function playOnce(blob: Blob, signal: AbortSignal): Promise<PlaybackStats> {
  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  try {
    return await playToEnd(audio, signal);
  } finally {
    audio.pause();
    audio.removeAttribute("src");
    audio.load();
    URL.revokeObjectURL(url);
  }
}

/** Numbers-only facts about a reply WAV, for the optional diagnostics line. */
export async function wavFacts(blob: Blob): Promise<{ bytes: number; wavDurationMs: number | null }> {
  return { bytes: blob.size, wavDurationMs: wavDurationMs(await blob.arrayBuffer()) };
}
