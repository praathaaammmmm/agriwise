// Pure voice-capture logic (no browser APIs), shared by voice.ts and the Node tests.
//
// Where samples used to disappear (diagnosed 2026-11-29) and the rule that now prevents it:
// 1. START: "Listening" appeared on the first frame even when the fresh microphone stream was still
//    delivering digital silence (exact zeros) while the browser's audio processing / headset started.
//    -> Ready only on the first frame that carries real microphone signal (READY_EPS); "Listening" is
//       shown from then, and every sample from then on is kept.
// 2. START/END: the recording was trimmed to the first/last LOUD frame (± roll). Soft opening or
//    closing words below the detection threshold were captured, then cut ("Namuna Gaon" -> "Gaon").
//    -> Nothing is trimmed: the whole recording since readiness is sent.
// 3. END: the silence timer ran from the last LOUD frame, so a soft final word did not reset it and
//    the turn could end mid-word.
//    -> Soft speech (above a lower activity level) also resets the silence timer. The pause itself is
//       unchanged (1.6 s).

export const SETTINGS = {
  calibrateMs: 300,
  minThreshold: 0.008,
  maxThreshold: 0.025,
  floorMultiplier: 3,
  minActivity: 0.003,        // soft speech that keeps the turn open (not enough to START a turn)
  activityMultiplier: 1.8,   // x the quiet calibration level
  silenceMs: 2500,           // end of turn after this much silence following speech (was 1.6 s; 2026-11-30)
  noSpeechMs: 7000,
  // Longest recording. The speech service accepts at most 30 s (speech-qwen MAX_SECONDS); 28 s leaves
  // margin for the frame size and resampling. Reaching it is reported as "limit", never as a normal end.
  maxMs: 28000,
  minVoicedMs: 200,
  postRollMs: 500,           // reference only; the tail is no longer trimmed
};
export const READY_EPS = 1e-6;   // any |sample| above this = real microphone signal, not digital silence

/** Root-mean-square level of one frame of float samples (-1..1). */
export function frameRms(samples) {
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  return samples.length ? Math.sqrt(sum / samples.length) : 0;
}

export function hasSignal(samples) {
  for (let i = 0; i < samples.length; i++) if (Math.abs(samples[i]) > READY_EPS) return true;
  return false;
}

function quietLevel(levels, frameMs, s) {
  const n = Math.max(1, Math.min(levels.length, Math.round(s.calibrateMs / frameMs)));
  const sorted = levels.slice(0, n).sort((a, b) => a - b);
  return sorted[Math.floor((sorted.length - 1) * 0.2)] ?? 0;
}

/** Speech threshold from the calibration frames: 20th-percentile level x 3, clamped. */
export function threshold(levels, frameMs, s = SETTINGS) {
  return Math.min(s.maxThreshold, Math.max(s.minThreshold, quietLevel(levels, frameMs, s) * s.floorMultiplier));
}

/** Lower level that counts as ongoing (soft) speech for the silence timer. */
export function activityThreshold(levels, frameMs, s = SETTINGS) {
  return Math.min(threshold(levels, frameMs, s), Math.max(s.minActivity, quietLevel(levels, frameMs, s) * s.activityMultiplier));
}

/** First and last voiced frame indexes (or -1) and voiced duration, over all frames. */
export function voiceSpan(levels, thr, frameMs) {
  let first = -1, last = -1, voiced = 0;
  for (let i = 0; i < levels.length; i++) {
    if (levels[i] > thr) {
      if (first < 0) first = i;
      last = i;
      voiced += frameMs;
    }
  }
  return { first, last, voicedMs: voiced };
}

/** "continue", "stop" (turn ended after speech), "limit" (maximum length reached) or "no_speech". */
export function endpoint(levels, frameMs, s = SETTINGS) {
  const elapsed = levels.length * frameMs;
  if (elapsed < s.calibrateMs) return "continue";
  const thr = threshold(levels, frameMs, s);
  const { first, last, voicedMs } = voiceSpan(levels, thr, frameMs);
  if (elapsed >= s.maxMs) return voicedMs >= s.minVoicedMs ? "limit" : "no_speech";
  if (first < 0) return elapsed >= s.noSpeechMs ? "no_speech" : "continue";
  // Soft speech after the first word also counts as "still talking".
  const act = activityThreshold(levels, frameMs, s);
  let lastActive = last;
  for (let i = levels.length - 1; i > last; i--) if (levels[i] > act) { lastActive = i; break; }
  const silentFor = (levels.length - 1 - lastActive) * frameMs;
  return silentFor >= s.silenceMs && voicedMs >= s.minVoicedMs ? "stop" : "continue";
}

/** Frame range [start, end) to send: everything (never trimmed). */
export function keepRange(levels) {
  return [0, levels.length];
}

/**
 * One recording. push() every audio frame from the microphone; it reports readiness (first frame
 * with real signal) and the endpoint state. finalize() returns ALL samples since readiness plus
 * duration stats (numbers only; used for the optional capture diagnostics line).
 */
export class Capture {
  constructor(sampleRate, s = SETTINGS) {
    this.rate = sampleRate;
    this.s = s;
    this.chunks = [];
    this.levels = [];
    this.samples = 0;
    this.skippedSilentFrames = 0;
    this.ready = false;
  }

  get frameMs() {
    const n = this.chunks.length ? this.samples / this.chunks.length : 1024;
    return (n / this.rate) * 1000;
  }

  push(frame) {
    if (!this.ready) {
      if (!hasSignal(frame)) { this.skippedSilentFrames++; return { becameReady: false, state: "waiting" }; }
      this.ready = true;
      this.chunks.push(frame); this.levels.push(frameRms(frame)); this.samples += frame.length;
      return { becameReady: true, state: "continue" };
    }
    this.chunks.push(frame); this.levels.push(frameRms(frame)); this.samples += frame.length;
    return { becameReady: false, state: endpoint(this.levels, this.frameMs, this.s) };
  }

  /** All captured samples since readiness (start and tail untouched) and stats. */
  finalize(reason) {
    const out = new Float32Array(this.samples);
    let o = 0;
    for (const c of this.chunks) { out.set(c, o); o += c.length; }
    const fm = this.frameMs;
    const thr = this.levels.length ? threshold(this.levels, fm, this.s) : 0;
    const span = voiceSpan(this.levels, thr, fm);
    return {
      samples: out,
      stats: {
        reason,
        capturedMs: Math.round((this.samples / this.rate) * 1000),
        sentMs: Math.round((out.length / this.rate) * 1000),
        firstVoiceMs: span.first < 0 ? null : Math.round(span.first * fm),
        lastVoiceMs: span.last < 0 ? null : Math.round((span.last + 1) * fm),
        skippedSilentMs: Math.round(this.skippedSilentFrames * fm),
        threshold: Math.round(thr * 10000) / 10000,
      },
    };
  }
}

/** Resample mono float samples to 16 kHz with a box (averaging) filter; duration is preserved. */
export function resampleTo16k(input, rate) {
  if (rate === 16000) return Float32Array.from(input);
  const outLen = Math.round((input.length * 16000) / rate);
  const out = new Float32Array(outLen);
  const step = rate / 16000;
  for (let i = 0; i < outLen; i++) {
    const a = i * step, b = Math.min(input.length, (i + 1) * step);
    let sum = 0, w = 0;
    for (let j = Math.floor(a); j < Math.ceil(b); j++) {
      const weight = Math.min(j + 1, b) - Math.max(j, a);
      if (weight > 0) { sum += input[j] * weight; w += weight; }
    }
    out[i] = w ? sum / w : 0;
  }
  return out;
}

/** Float (-1..1) to 16-bit PCM with clipping. */
export function toInt16(samples) {
  const pcm = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i++) {
    const v = Math.max(-1, Math.min(1, samples[i]));
    pcm[i] = v < 0 ? Math.round(v * 0x8000) : Math.round(v * 0x7fff);
  }
  return pcm;
}

/** Wrap 16 kHz mono 16-bit PCM in a WAV container (in memory) for local debug playback.
 *  The data section is byte-for-byte the PCM that was sent to speech recognition. */
export function pcmToWav(pcm, rate = 16000) {
  const dataBytes = pcm.length * 2;
  const buf = new ArrayBuffer(44 + dataBytes);
  const v = new DataView(buf);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + dataBytes, true); str(8, "WAVE");
  str(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  str(36, "data"); v.setUint32(40, dataBytes, true);
  new Int16Array(buf, 44).set(pcm);
  return buf;
}
