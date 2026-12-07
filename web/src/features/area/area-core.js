// Pure chart helpers for area data (unit-tested in Node). Axes are display scales only.

/** Position of a value on [min, max] as 0..100 (clamped); 0 for invalid input. */
export function scale(v, min, max) {
  if (![v, min, max].every((x) => typeof x === "number" && Number.isFinite(x)) || max <= min) return 0;
  return Math.round(((Math.min(max, Math.max(min, v)) - min) / (max - min)) * 1000) / 10;
}

/** Find a NASA POWER measure by its own parameter name (never by position). */
export function weatherMeasures(values) {
  const find = (re) => (values || []).find((v) => re.test(String(v.parameter)));
  return { rain: find(/precipitation/i) ?? null, tmax: find(/maximum/i) ?? null, tmin: find(/minimum/i) ?? null };
}

/** Whole days in an inclusive ISO date period, or null. */
export function periodDays(start, end) {
  const a = Date.parse(`${start}T00:00:00Z`), b = Date.parse(`${end}T00:00:00Z`);
  return Number.isFinite(a) && Number.isFinite(b) && b >= a ? Math.round((b - a) / 86400000) + 1 : null;
}

/** NDVI dates oldest first, for side-by-side display (no trend wording is derived here). */
export function ndviSideBySide(dates) {
  return [...(dates || [])].filter((d) => typeof d.ndvi_mean === "number").sort((x, y) => x.observed_at.localeCompare(y.observed_at));
}

/**
 * Parse a small CSV (first row = column names) into objects. Values stay strings; the API validates
 * every row (all-or-nothing). Quoted fields with commas are supported; nothing is sent until submit.
 */
export function parseCsv(text) {
  const rows = [];
  for (const line of String(text || "").split(/\r?\n/)) {
    if (!line.trim()) continue;
    const cells = []; let cur = "", q = false;
    for (let i = 0; i < line.length; i++) {
      const c = line[i];
      if (q) { if (c === '"' && line[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false; else cur += c; }
      else if (c === '"') q = true; else if (c === ",") { cells.push(cur.trim()); cur = ""; } else cur += c;
    }
    cells.push(cur.trim());
    rows.push(cells);
  }
  if (rows.length < 2) return [];
  const head = rows[0].map((h) => h.toLowerCase().replace(/\s+/g, "_"));
  return rows.slice(1).map((r) => Object.fromEntries(head.map((h, i) => [h, r[i] ?? ""]).filter(([, v]) => v !== "")));
}

/** Land-cover shares as display percentages; tiny classes become "<1%". */
export function sharePct(f) {
  if (typeof f !== "number" || !Number.isFinite(f)) return "";
  return f > 0 && f < 0.01 ? "<1%" : `${Math.round(f * 100)}%`;
}
