// Node built-in tests (node --test) for the capture path. No dependencies.
// Frames are real Float32Array sample buffers pushed through Capture exactly as voice.ts does.
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { Capture, SETTINGS, endpoint, frameRms, keepRange, pcmToWav, resampleTo16k, threshold, toInt16 } from "./capture-core.js";

const RATE = 48000, FRAME = 1024, F = (FRAME / RATE) * 1000; // ~21.3 ms per frame
const NOISE = 0.003, SOFT = 0.006, SPEECH = 0.12;

// A frame whose RMS is `level` (a tone), tagged so tests can find exactly which samples survived.
let tagCounter = 1;
function frame(level, tag = 0) {
  const f = new Float32Array(FRAME);
  for (let i = 0; i < FRAME; i++) f[i] = level * Math.SQRT2 * Math.sin((2 * Math.PI * 200 * i) / RATE);
  if (tag) f[0] = tag * 1e-3; // marker sample
  return f;
}
const zeros = () => new Float32Array(FRAME);
const run = (ms, level) => Array.from({ length: Math.round(ms / F) }, () => frame(level));
const tagged = (ms, level) => { const t = tagCounter++; const fr = run(ms, level); fr[0] = frame(level, t); return { frames: fr, tag: t }; };

/** Push frames like the browser does; returns { capture, stopAt, readyAt, result }. */
function record(frames, { stopEarlyAt = -1 } = {}) {
  const c = new Capture(RATE);
  let readyAt = -1, stopAt = -1, state = "waiting";
  for (let i = 0; i < frames.length; i++) {
    const r = c.push(frames[i]);
    if (r.becameReady) readyAt = i;
    state = r.state;
    if (i === stopEarlyAt) { stopAt = i; state = "manual"; break; }
    if (r.state === "stop" || r.state === "limit" || r.state === "no_speech") { stopAt = i; break; }
  }
  return { capture: c, readyAt, stopAt, state };
}
const contains = (samples, tag) => samples.includes(Math.fround(tag * 1e-3));

// --- 1. Soft first word spoken immediately after the UI reports listening ----------------------

test("1. 'Listening' is not reported during digital silence from a starting stream", () => {
  const frames = [zeros(), zeros(), zeros(), ...run(300, NOISE), ...run(1000, SPEECH), ...run(SETTINGS.silenceMs + 300, NOISE)];
  const { readyAt, capture } = record(frames);
  assert.equal(readyAt, 3, "ready only on the first frame with real microphone signal");
  assert.ok(capture.finalize("stop").stats.skippedSilentMs >= 60);
});

test("1. a soft first word right after 'Listening' is kept, even when a later word is louder", () => {
  const first = tagged(500, SOFT);                      // "Namuna" (soft, below the start threshold)
  const frames = [...first.frames, ...run(150, NOISE), ...run(900, SPEECH), ...run(SETTINGS.silenceMs + 300, NOISE)];
  const { capture, readyAt } = record(frames);
  assert.equal(readyAt, 0, "listening from the very first signal frame");
  const { samples } = capture.finalize("stop");
  assert.ok(contains(samples, first.tag), "the soft first word is in the audio sent to Qwen");
  assert.ok(SOFT < threshold(capture.levels, F), "the word really is below the detection threshold");
});

test("1. speech starting in the very first frame is kept", () => {
  const first = tagged(700, SPEECH);
  const { capture } = record([...first.frames, ...run(SETTINGS.silenceMs + 300, NOISE)]);
  assert.ok(contains(capture.finalize("stop").samples, first.tag));
});

// --- 2. A sentence with a short pause ----------------------------------------------------------

for (const pauseMs of [800, 1200, 1500]) {
  test(`2. a sentence with a ${pauseMs} ms pause is one turn and nothing is lost`, () => {
    const part1 = tagged(600, SPEECH), part2 = tagged(900, SPEECH);
    const frames = [...run(200, NOISE), ...part1.frames, ...run(pauseMs, NOISE), ...part2.frames, ...run(SETTINGS.silenceMs + 300, NOISE)];
    const { capture, stopAt } = record(frames);
    const speechEnd = Math.round(200 / F) + part1.frames.length + Math.round(pauseMs / F) + part2.frames.length;
    assert.ok(stopAt >= speechEnd, "did not stop during the pause or the second part");
    const { samples } = capture.finalize("stop");
    assert.ok(contains(samples, part1.tag) && contains(samples, part2.tag));
  });
}

// --- 3. A final word followed by natural trailing silence ---------------------------------------

test("3. a soft final word resets the silence timer and is kept", () => {
  const last = tagged(400, SOFT);                       // trailing soft word, below the start threshold
  const frames = [...run(300, NOISE), ...run(1200, SPEECH), ...run(500, NOISE), ...last.frames, ...run(SETTINGS.silenceMs + 300, NOISE)];
  const { capture, stopAt } = record(frames);
  const softEnd = Math.round(300 / F) + Math.round(1200 / F) + Math.round(500 / F) + last.frames.length;
  assert.ok(stopAt >= softEnd + Math.floor(SETTINGS.silenceMs / F) - 1, "turn ends only 2.5 s after the SOFT final word");
  assert.ok(contains(capture.finalize("stop").samples, last.tag), "the final word is in the audio sent");
});

test("3. the whole recording including trailing silence is sent (no tail trim)", () => {
  const frames = [...run(300, NOISE), ...run(1000, SPEECH), ...run(SETTINGS.silenceMs + 300, NOISE)];
  const { capture, stopAt } = record(frames);
  const { samples, stats } = capture.finalize("stop");
  assert.equal(samples.length, (stopAt + 1) * FRAME, "every pushed frame since readiness is sent");
  assert.equal(stats.sentMs, stats.capturedMs);
  assert.deepEqual(keepRange(capture.levels), [0, capture.levels.length]);
});

// --- 4. Stop and retry finalizing the complete captured audio -----------------------------------

test("4. finalizing on a manual stop returns every sample captured so far", () => {
  const frames = [...run(200, NOISE), ...run(800, SPEECH), ...run(400, NOISE)];
  const { capture, stopAt } = record(frames, { stopEarlyAt: 40 });
  const { samples, stats } = capture.finalize("manual");
  assert.equal(samples.length, (stopAt + 1) * FRAME);
  assert.equal(stats.reason, "manual");
});

test("4. a retry is a fresh, complete capture (nothing carried over, nothing lost)", () => {
  const firstTry = record([...run(300, NOISE), ...run(400, SPEECH)], { stopEarlyAt: 20 }).capture;
  firstTry.finalize("manual");
  const retryWord = tagged(500, SOFT);
  const retry = record([zeros(), ...retryWord.frames, ...run(1000, SPEECH), ...run(SETTINGS.silenceMs + 300, NOISE)]);
  const { samples } = retry.capture.finalize("stop");
  assert.equal(retry.readyAt, 1);
  assert.ok(contains(samples, retryWord.tag), "the retry's first word is kept");
  assert.equal(samples.length, (retry.stopAt) * FRAME, "only the retry's own frames (after its silent start)");
});

test("4. every microphone flow uses this one capture path (no other recorder in the app)", () => {
  const files = [];
  const walk = (d) => { for (const n of readdirSync(d)) { const p = join(d, n); if (statSync(p).isDirectory()) walk(p); else if (/\.(ts|tsx)$/.test(n)) files.push(p); } };
  const src = process.env.WEB_SRC;
  if (!src) return; // run with WEB_SRC=<web/src> to include this check
  walk(src);
  const users = files.filter((f) => /getUserMedia|MediaRecorder/.test(readFileSync(f, "utf8")));
  assert.deepEqual(users.map((f) => f.replace(src, "")), ["/features/conversation/voice.ts"]);
});

// --- Conversion keeps the full duration ----------------------------------------------------------

for (const rate of [48000, 44100, 16000]) {
  test(`resampling from ${rate} Hz keeps the full duration (no start/tail truncation)`, () => {
    const input = new Float32Array(rate * 3).fill(0.5);
    input[0] = 0.9; input[input.length - 1] = 0.9;
    const out = resampleTo16k(input, rate);
    assert.ok(Math.abs(out.length - 48000) <= 1, `3 s -> ${out.length} samples`);
    assert.ok(out[0] > 0.5 && out[out.length - 1] > 0.5, "first and last samples still carry the edges");
  });
}

test("16-bit PCM conversion keeps every sample and clips safely", () => {
  const pcm = toInt16(Float32Array.from([0, 1, -1, 2, -2, 0.5]));
  assert.deepEqual(Array.from(pcm), [0, 32767, -32768, 32767, -32768, 16384]);
});

// --- Previous behaviour kept --------------------------------------------------------------------

test("a short pause does not end the turn; the pause is now 2.5 s", () => {
  assert.equal(SETTINGS.silenceMs, 2500);
  const lv = [...Array(Math.round(1000 / F)).fill(SPEECH), ...Array(Math.round(1000 / F)).fill(NOISE)];
  assert.equal(endpoint(lv, F), "continue");
});

test("silence only is reported as no speech after the timeout", () => {
  const { state } = record(run(SETTINGS.noSpeechMs + 100, NOISE));
  assert.equal(state, "no_speech");
});

test("frame RMS", () => {
  assert.equal(frameRms([0, 0, 0]), 0);
  assert.ok(Math.abs(frameRms([0.5, -0.5]) - 0.5) < 1e-9);
});

// --- Debug playback (?capturedebug=1): plays exactly the bytes sent to Qwen ----------------------

test("debug playback WAV contains exactly the PCM bytes that were sent", () => {
  const sent = Int16Array.from([0, 1, -1, 32767, -32768, 1234, -4321]);
  const wav = pcmToWav(sent);
  const v = new DataView(wav);
  const tag = (o) => String.fromCharCode(...new Uint8Array(wav, o, 4));
  assert.equal(tag(0), "RIFF"); assert.equal(tag(8), "WAVE"); assert.equal(tag(36), "data");
  assert.equal(v.getUint16(22, true), 1, "mono");
  assert.equal(v.getUint32(24, true), 16000, "16 kHz, same as the upload");
  assert.equal(v.getUint16(34, true), 16, "16-bit");
  assert.equal(v.getUint32(40, true), sent.length * 2);
  assert.deepEqual(new Uint8Array(wav, 44), new Uint8Array(sent.buffer), "byte-for-byte the sent PCM");
});

test("debug playback of a full capture keeps the first and last words (capture -> 16 kHz -> WAV)", () => {
  const first = tagged(500, SOFT), last = tagged(400, SOFT);
  const frames = [...first.frames, ...run(200, NOISE), ...run(900, SPEECH), ...run(300, NOISE), ...last.frames, ...run(SETTINGS.silenceMs + 300, NOISE)];
  const { capture } = record(frames);
  const { samples } = capture.finalize("stop");
  const pcm = toInt16(resampleTo16k(samples, RATE));
  const wav = new Int16Array(pcmToWav(pcm), 44);
  assert.equal(wav.length, pcm.length);
  assert.ok(Math.abs(wav.length / 16 - samples.length / (RATE / 1000)) <= 1, "playback lasts as long as the capture");
});

test("debug audio is kept only behind ?capturedebug=1 and cleared on the next recording", () => {
  const src = process.env.WEB_SRC;
  if (!src) return;
  const conv = readFileSync(join(src, "features/conversation/Conversation.tsx"), "utf8");
  assert.ok(conv.includes("if (CAPTURE_DEBUG) { setCaptureInfo(stats); lastSentRef.current = pcm;"), "stored only in debug mode");
  assert.ok(conv.includes("if (CAPTURE_DEBUG) clearSent();"), "cleared when the next recording starts");
  assert.ok(conv.includes('window.addEventListener("pagehide"'), "cleared when leaving the page");
  assert.ok(!/localStorage|sessionStorage|indexedDB|console\.log/.test(conv), "never persisted or logged");
});

// --- Longer pauses (2026-11-30) and the recording limit ------------------------------------------

for (const pause of [1600, 2000, 2400]) {
  test(`speech resumes after a ${pause / 1000} s pause in the same recording`, () => {
    const a = tagged(1200, SPEECH), b = tagged(1200, SPEECH);
    const frames = [...run(300, NOISE), ...a.frames, ...run(pause, NOISE), ...b.frames, ...run(3000, NOISE)];
    const { capture, state, stopAt } = record(frames);
    assert.equal(state, "stop");
    const resumeAt = Math.round(300 / F) + a.frames.length + Math.round(pause / F);
    assert.ok(stopAt > resumeAt + b.frames.length, "the turn did not end during the pause");
    const out = capture.finalize(state).samples;
    assert.ok(contains(out, a.tag) && contains(out, b.tag), "both parts are in one recording");
  });
}

test("the turn ends after 2.5 s of actual silence, not before", () => {
  const speech = run(1000, SPEECH);
  const lead = Math.round(300 / F);
  const { state, stopAt } = record([...run(300, NOISE), ...speech, ...run(4000, NOISE)]);
  assert.equal(state, "stop");
  const silentFrames = stopAt - (lead + speech.length - 1);
  assert.ok(silentFrames * F >= 2500 && silentFrames * F < 2500 + 2 * F, `ended after ${Math.round(silentFrames * F)} ms`);
});

test("soft speech during a pause still keeps the turn open", () => {
  const frames = [...run(300, NOISE), ...run(800, SPEECH), ...run(2000, NOISE), ...run(600, SOFT), ...run(2000, NOISE), ...run(800, SPEECH), ...run(3000, NOISE)];
  const { stopAt } = record(frames);
  assert.ok(stopAt > Math.round((300 + 800 + 2000 + 600 + 2000 + 800) / F));
});

test("the maximum length is under the speech service's 30 s input limit and the upload cap", () => {
  const SERVICE_MAX_MS = 30000;                  // speech-qwen/server.py MAX_SECONDS
  const UPLOAD_MAX_BYTES = 2 * 1024 * 1024;      // api/app/routes/speech.py MAX_AUDIO_BYTES
  assert.ok(SETTINGS.maxMs + 2 * F < SERVICE_MAX_MS);
  assert.ok((SETTINGS.maxMs / 1000 + 1) * 16000 * 2 < UPLOAD_MAX_BYTES);
});

test("reaching the maximum while still talking is reported as 'limit', not as a normal end", () => {
  const { state, capture } = record([...run(300, NOISE), ...run(SETTINGS.maxMs + 500, SPEECH)]);
  assert.equal(state, "limit");
  const out = capture.finalize(state);
  assert.equal(out.stats.reason, "limit");
  assert.ok(out.stats.capturedMs <= SETTINGS.maxMs + 2 * F && out.stats.capturedMs >= SETTINGS.maxMs - F);
});
