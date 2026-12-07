import assert from "node:assert/strict";
import { test } from "node:test";
import { ndviBar, pct, satelliteView } from "./farm-core.js";

test("percentages only from valid fractions", () => {
  assert.equal(pct(0.904), "90%");
  assert.equal(pct(1.2), null);
  assert.equal(pct("0.5"), null);
});

test("NDVI bar maps -1..1 to 0..100 and clamps", () => {
  assert.equal(ndviBar(-1), 0); assert.equal(ndviBar(0), 50); assert.equal(ndviBar(1), 100); assert.equal(ndviBar(3), 100);
});

test("real image only for a real, available observation served by the API", () => {
  const base = { status: "available", observed_at: "2026-11-20", image_url: "/api/satellite-image" };
  assert.deepEqual(satelliteView({ ...base, provenance: "real" }).image, "/api/satellite-image");
  assert.equal(satelliteView({ ...base, provenance: "demo" }).image, null, "demo never shows imagery");
  assert.equal(satelliteView({ ...base, provenance: "real", image_url: "https://example.com/x.png" }).image, null);
  const missing = satelliteView({ status: "unavailable", provenance: "real", reason: "NO_EE_OBSERVATION", reason_text: "no EE" });
  assert.deepEqual(missing, { kind: "unavailable", image: null, sample: false, reason: "no EE" }, "no sample substitute");
});

import { lonLatToPixel, pixelToLonLat } from "./farm-core.js";
test("map clicks convert to the square's coordinates and back", () => {
  const b = [76.949325, 29.809603, 76.964855, 29.823077];
  assert.deepEqual(pixelToLonLat(0, 0, b, 1000, 868), [76.949325, 29.823077]);     // top-left = west, north
  assert.deepEqual(pixelToLonLat(1000, 868, b, 1000, 868), [76.964855, 29.809603]); // bottom-right = east, south
  const [lon, lat] = pixelToLonLat(250, 434, b, 1000, 868);
  const [x, y] = lonLatToPixel(lon, lat, b, 1000, 868);
  assert.ok(Math.abs(x - 250) < 0.2 && Math.abs(y - 434) < 0.2);
  assert.deepEqual(pixelToLonLat(-50, 9999, b, 1000, 868), [76.949325, 29.809603], "clicks are clamped to the image");
});
