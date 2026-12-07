import assert from "node:assert/strict";
import test from "node:test";
import { landingSatelliteInsight, satelliteInsight } from "./satelliteInsight.ts";

const real = {
  data_type: "satellite_ndvi", status: "available" as const, provenance: "real" as const,
  label: "One dated Sentinel-2 image over the approximate village area, not a field",
  source: "Google Earth Engine: COPERNICUS/S2_SR_HARMONIZED", credit: "Contains modified Copernicus Sentinel data 2026",
  values: { observed_at: "2026-11-29", ndvi_mean: 0.41, cloud_fraction: 0.05, valid_pixel_fraction: 0.93 },
};

test("shows a real indicator only for a validated Earth Engine Sentinel-2 entry", () => {
  const view = satelliteInsight([real], "Approximate area");
  assert.deepEqual(view, { kind: "real", date: "2026-11-29", ndvi: 0.41, cloudFraction: 0.05, validFraction: 0.93,
    source: real.source, credit: real.credit, imageAvailable: false, areaLabel: "Approximate area" });
});

test("permits a local image only when it is bound to the displayed EE scene and date", () => {
  const withImage = { ...real, values: { ...real.values, satellite_image: {
    file: "satellite-padhana.png", scene_id: "scene-1", observed_at: "2026-11-29" }, scene_id: "scene-1" } };
  assert.equal(satelliteInsight([withImage]).kind, "real");
  assert.equal((satelliteInsight([withImage]) as { imageAvailable: boolean }).imageAvailable, true);
  const wrongScene = { ...withImage, values: { ...withImage.values, satellite_image: { ...withImage.values.satellite_image, scene_id: "other" } } };
  assert.equal((satelliteInsight([wrongScene]) as { imageAvailable: boolean }).imageAvailable, false);
});

test("marks demo satellite content as an illustration", () => {
  assert.deepEqual(satelliteInsight([{ data_type: "demo_satellite", status: "available", provenance: "demo", label: "Sample", source: "Fictional sample", credit: null }]), { kind: "sample", date: undefined, areaLabel: undefined });
});

test("does not surface a stale or incomplete satellite entry", () => {
  assert.deepEqual(satelliteInsight([{ ...real, source: "Earth Search: Sentinel-2" }]), { kind: "unavailable" });
  assert.deepEqual(satelliteInsight([]), { kind: "unavailable" });
});

test("landing states are sample in demo, validated real only with snapshot data, otherwise unavailable", () => {
  assert.deepEqual(landingSatelliteInsight(true), { kind: "sample", areaLabel: undefined });
  assert.equal(landingSatelliteInsight(false).kind, "unavailable");
  assert.equal(landingSatelliteInsight(false, [real]).kind, "real");
});

import { areaSummaryInsight } from "./satelliteInsight.ts";

const AREA = {
  mode: "real" as const, area: { name: "Padhāna area", label: "Approximate square", credit: "GeoNames", square_km: 1.5 },
  sections: { ndvi: { source: "Google Earth Engine: Sentinel-2 (COPERNICUS/S2_SR_HARMONIZED)", credit: "Contains modified Copernicus Sentinel data 2026",
    notes: [], dates: [
      { observed_at: "2026-11-09", scene_id: "a", ndvi_mean: 0.2096, cloud_fraction: 0, valid_pixel_fraction: 1, pixel_count: 5611 },
      { observed_at: "2026-11-29", scene_id: "b", ndvi_mean: 0.4363, cloud_fraction: 0, valid_pixel_fraction: 1, pixel_count: 5611 }] } },
  unavailable: [{ data_type: "crop_calendar", text: "x" }],
};

test("landing card uses the latest validated observation from /area/summary, with the image", () => {
  const r = areaSummaryInsight(AREA);
  assert.equal(r.kind, "real");
  if (r.kind === "real") { assert.equal(r.date, "2026-11-29"); assert.equal(r.ndvi, 0.4363); assert.equal(r.imageAvailable, true); }
});

test("no image when the API lists it unavailable; non-Earth-Engine or demo data is never real", () => {
  const noImg = areaSummaryInsight({ ...AREA, unavailable: [{ data_type: "satellite_image", text: "x" }] });
  assert.equal(noImg.kind === "real" && noImg.imageAvailable, false);
  assert.equal(areaSummaryInsight({ ...AREA, sections: { ndvi: { ...AREA.sections.ndvi, source: "Other" } } }).kind, "unavailable");
  assert.equal(areaSummaryInsight({ mode: "demo", sections: {} }).kind, "unavailable");
  assert.equal(areaSummaryInsight(null).kind, "unavailable");
});
