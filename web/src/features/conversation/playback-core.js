// Pure playback logic for spoken replies (no DOM APIs beyond an audio-like object), unit-tested in Node.
// It resolves ONLY on the media "ended" event (never on pause, stalls or time updates), and reports
// numbers only — durations and event timings — for the optional ?capturedebug=1 line.

/** Duration in ms of a PCM WAV (from its header), or null if it is not a valid PCM WAV. */
export function wavDurationMs(buf) {
  const v = new DataView(buf);
  const tag = (o) => String.fromCharCode(v.getUint8(o), v.getUint8(o + 1), v.getUint8(o + 2), v.getUint8(o + 3));
  if (buf.byteLength < 44 || tag(0) !== "RIFF" || tag(8) !== "WAVE") return null;
  let off = 12, byteRate = 0, dataBytes = 0;
  while (off + 8 <= buf.byteLength) {
    const id = tag(off), size = v.getUint32(off + 4, true);
    if (id === "fmt ") byteRate = v.getUint32(off + 16, true);
    if (id === "data") { dataBytes = Math.min(size, buf.byteLength - off - 8); break; }
    off += 8 + size + (size % 2);
  }
  return byteRate && dataBytes ? Math.round((dataBytes / byteRate) * 1000) : null;
}

/**
 * Play an audio element once. Resolves with stats when playback really ends; rejects on abort
 * (Stop) or a playback error. `now` is injectable for tests.
 */
export function playToEnd(audio, signal, now = () => performance.now()) {
  return new Promise((resolve, reject) => {
    const t0 = now();
    let startedAt = null;
    const done = (fn, val) => {
      audio.onended = null; audio.onplaying = null; audio.onerror = null;
      signal.removeEventListener("abort", onAbort);
      fn(val);
    };
    const stats = (reason) => ({
      reason,
      startDelayMs: startedAt === null ? null : Math.round(startedAt - t0),
      elementDurationMs: Number.isFinite(audio.duration) ? Math.round(audio.duration * 1000) : null,
      endedAtMs: Math.round((audio.currentTime || 0) * 1000),
    });
    const onAbort = () => done(reject, Object.assign(new Error("aborted"), { name: "AbortError", stats: stats("stopped") }));
    if (signal.aborted) { onAbort(); return; }
    signal.addEventListener("abort", onAbort, { once: true });
    audio.onplaying = () => { if (startedAt === null) startedAt = now(); };
    audio.onended = () => done(resolve, stats("complete"));
    audio.onerror = () => done(reject, Object.assign(new Error("playback error"), { name: "PlaybackError" }));
    Promise.resolve(audio.play()).catch((err) => done(reject, err));
  });
}
