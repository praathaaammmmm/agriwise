// Pure helpers for the field dashboard (unit-tested in Node).

/** Percentage text from a 0..1 fraction; null when not a valid fraction. */
export function pct(f) {
  return typeof f === "number" && Number.isFinite(f) && f >= 0 && f <= 1 ? `${Math.round(f * 100)}%` : null;
}

/** NDVI position on a -1..1 bar, as 0..100 for a CSS width. */
export function ndviBar(v) {
  if (typeof v !== "number" || !Number.isFinite(v)) return 0;
  return Math.round(((Math.max(-1, Math.min(1, v)) + 1) / 2) * 100);
}

/**
 * What the satellite panel may show. Real imagery only when the API says this is a real,
 * available observation with an image; never a substitute picture for missing real data.
 */
export function satelliteView(block) {
  if (!block || block.status !== "available") {
    return { kind: "unavailable", image: null, sample: false, reason: block?.reason_text ?? null };
  }
  const real = block.provenance === "real";
  return {
    kind: real ? "real" : "sample",
    image: real && typeof block.image_url === "string" && block.image_url.startsWith("/api/") ? block.image_url : null,
    sample: !real,
    reason: null,
  };
}

/** Image pixel (0..W, 0..H) -> [lon, lat] inside bounds [w, s, e, n] (linear: the image is the lon/lat square). */
export function pixelToLonLat(x, y, bounds, W, H) {
  const [w, s, e, n] = bounds;
  const cx = Math.min(W, Math.max(0, x)), cy = Math.min(H, Math.max(0, y));
  return [Math.round((w + (cx / W) * (e - w)) * 1e6) / 1e6, Math.round((n - (cy / H) * (n - s)) * 1e6) / 1e6];
}

/** [lon, lat] -> image pixel, the inverse of pixelToLonLat. */
export function lonLatToPixel(lon, lat, bounds, W, H) {
  const [w, s, e, n] = bounds;
  return [Math.round(((lon - w) / (e - w)) * W * 10) / 10, Math.round(((n - lat) / (n - s)) * H * 10) / 10];
}
