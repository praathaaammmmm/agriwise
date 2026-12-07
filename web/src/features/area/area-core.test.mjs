import assert from "node:assert/strict";
import { test } from "node:test";
import { ndviSideBySide, periodDays, scale, weatherMeasures } from "./area-core.js";

test("scale clamps and rejects bad input", () => {
  assert.equal(scale(7.63, 0, 14), 54.5);
  assert.equal(scale(0.4363, -1, 1), 71.8);
  assert.equal(scale(120, 0, 100), 100);
  assert.equal(scale(NaN, 0, 1), 0);
  assert.equal(scale(1, 5, 5), 0);
});

test("weather measures are found by the source's parameter names", () => {
  const v = [{ parameter: "Temperature at 2 Meters Minimum", unit: "°C", statistic: "mean", value: 15.8 },
             { parameter: "Precipitation Corrected", unit: "mm", statistic: "total over 30 days", value: 18.5 },
             { parameter: "Temperature at 2 Meters Maximum", unit: "°C", statistic: "mean", value: 29.8 }];
  const m = weatherMeasures(v);
  assert.equal(m.rain.value, 18.5); assert.equal(m.tmax.value, 29.8); assert.equal(m.tmin.value, 15.8);
  assert.deepEqual(weatherMeasures([]), { rain: null, tmax: null, tmin: null });
});

test("period days are inclusive", () => {
  assert.equal(periodDays("2026-10-29", "2026-11-27"), 30);
  assert.equal(periodDays("2026-11-27", "2026-10-29"), null);
});

test("NDVI dates are ordered oldest first for side-by-side display", () => {
  const d = ndviSideBySide([{ observed_at: "2026-11-29", ndvi_mean: 0.4363 }, { observed_at: "2026-11-09", ndvi_mean: 0.2096 }]);
  assert.deepEqual(d.map((x) => x.observed_at), ["2026-11-09", "2026-11-29"]);
});

import { parseCsv, sharePct } from "./area-core.js";
test("CSV parsing keeps columns by name and handles quotes", () => {
  const r = parseCsv('date,amount_mm,source\n2026-11-20,50,canal\n"2026-11-27",,"tube,well"\n');
  assert.deepEqual(r, [{ date: "2026-11-20", amount_mm: "50", source: "canal" }, { date: "2026-11-27", source: "tube,well" }]);
  assert.deepEqual(parseCsv("only,header"), []);
});
test("small land-cover shares are shown as <1%", () => {
  assert.equal(sharePct(0.8111), "81%"); assert.equal(sharePct(0.0046), "<1%"); assert.equal(sharePct(0), "0%");
});
