// Node built-in tests (node --test): spoken-reply playback must not end early.
import assert from "node:assert/strict";
import { test } from "node:test";
import { playToEnd, wavDurationMs } from "./playback-core.js";

function fakeAudio({ duration = 5, playFails = null } = {}) {
  return {
    duration, currentTime: 0, onended: null, onplaying: null, onerror: null, plays: 0,
    play() { this.plays++; return playFails ? Promise.reject(playFails) : Promise.resolve(); },
  };
}
const tick = () => new Promise((r) => setImmediate(r));

test("playback resolves only on 'ended', not on playing/pause/time updates", async () => {
  const a = fakeAudio({ duration: 6.2 });
  let t = 1000;
  let settled = false;
  const p = playToEnd(a, new AbortController().signal, () => t).then((s) => { settled = true; return s; });
  t = 1180; a.onplaying();             // audible start 180 ms after play()
  a.currentTime = 3.0; await tick();
  assert.equal(settled, false, "still playing halfway");
  a.currentTime = 6.2; a.onended();
  const s = await p;
  assert.deepEqual(s, { reason: "complete", startDelayMs: 180, elementDurationMs: 6200, endedAtMs: 6200 });
});

test("Stop aborts playback and reports where it stopped", async () => {
  const a = fakeAudio({ duration: 5 });
  const ctl = new AbortController();
  const p = playToEnd(a, ctl.signal, () => 0);
  a.onplaying(); a.currentTime = 1.5; ctl.abort();
  await assert.rejects(p, (e) => e.name === "AbortError" && e.stats.reason === "stopped" && e.stats.endedAtMs === 1500);
});

test("a blocked play() (autoplay policy) is reported, not treated as finished", async () => {
  const blocked = Object.assign(new Error("blocked"), { name: "NotAllowedError" });
  await assert.rejects(playToEnd(fakeAudio({ playFails: blocked }), new AbortController().signal), (e) => e.name === "NotAllowedError");
});

test("an already-stopped request never plays", async () => {
  const ctl = new AbortController(); ctl.abort();
  const a = fakeAudio();
  await assert.rejects(playToEnd(a, ctl.signal), (e) => e.name === "AbortError");
  assert.equal(a.plays, 0);
});

function wav(seconds, rate = 22050) {
  const n = Math.round(seconds * rate), buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
  const s = (o, x) => [...x].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  s(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); s(8, "WAVE"); s(12, "fmt "); v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true);
  v.setUint16(32, 2, true); v.setUint16(34, 16, true); s(36, "data"); v.setUint32(40, n * 2, true);
  return buf;
}

test("WAV duration is read from the header (used to compare with the player's duration)", () => {
  assert.equal(wavDurationMs(wav(4.32)), 4320);
  assert.equal(wavDurationMs(new ArrayBuffer(10)), null);
});
