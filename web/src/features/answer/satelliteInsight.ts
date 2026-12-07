import type { AreaSummary, DataEntry } from "../../api/client";

export type SatelliteInsight =
  | { kind: "real"; date: string; ndvi: number; cloudFraction: number; validFraction: number; source: string; credit: string; imageAvailable: boolean; areaLabel?: string }
  | { kind: "sample"; date?: string; areaLabel?: string }
  | { kind: "unavailable" };

const numberIn = (value: unknown, min: number, max: number): value is number =>
  typeof value === "number" && Number.isFinite(value) && value >= min && value <= max;

/** Builds display state only from the answer response; no imagery or map request is made. */
export function satelliteInsight(dataUsed: DataEntry[], areaLabel?: string): SatelliteInsight {
  const real = dataUsed.find((item) => item.data_type === "satellite_ndvi" && item.provenance === "real");
  if (real) {
    const values = real.values ?? {};
    const source = real.source ?? "";
    const date = values.observed_at;
    const ndvi = values.ndvi_mean;
    const cloud = values.cloud_fraction;
    const valid = values.valid_pixel_fraction;
    const credit = real.credit;
    // Do not surface legacy Earth Search or incomplete entries as a current observation.
    const earthEngineSentinel = source.includes("Google Earth Engine") && source.includes("COPERNICUS/S2_SR_HARMONIZED");
    if (earthEngineSentinel && typeof date === "string" && numberIn(ndvi, -1, 1)
      && numberIn(cloud, 0, 1) && numberIn(valid, 0, 1) && typeof credit === "string" && credit.length > 0) {
      const image = values.satellite_image;
      const imageAvailable = typeof image === "object" && image !== null
        && (image as Record<string, unknown>).file !== undefined
        && (image as Record<string, unknown>).scene_id === values.scene_id
        && (image as Record<string, unknown>).observed_at === date;
      return { kind: "real", date, ndvi, cloudFraction: cloud, validFraction: valid, source, credit, imageAvailable, areaLabel };
    }
  }

  const sample = dataUsed.find((item) => item.provenance === "demo" && (
    item.data_type === "demo_satellite" || item.data_type === "satellite_ndvi"
  ));
  if (sample) {
    const date = typeof sample.values?.observed_at === "string" ? sample.values.observed_at : undefined;
    return { kind: "sample", date, areaLabel };
  }
  return { kind: "unavailable" };
}

/** Landing pages have no answer payload. Demo remains explicitly illustrative; real mode remains
 * unavailable until the caller provides the same validated entry shape used by an answer. */
export function landingSatelliteInsight(demo: boolean, dataUsed: DataEntry[] = [], areaLabel?: string): SatelliteInsight {
  const resolved = satelliteInsight(dataUsed, areaLabel);
  if (resolved.kind === "real") return resolved;
  return demo ? { kind: "sample", areaLabel } : { kind: "unavailable" };
}

/**
 * Landing-page insight from the API's /area/summary (real mode). Uses only the validated latest
 * observation the API returns; the image is shown only when the API does not list it as unavailable.
 * Same Earth Engine / Sentinel-2 source checks as satelliteInsight(); anything incomplete is unavailable.
 */
export function areaSummaryInsight(area: AreaSummary | null | undefined): SatelliteInsight {
  const ndvi = area?.mode === "real" ? area.sections.ndvi : undefined;
  const latest = ndvi?.dates?.length ? [...ndvi.dates].sort((a, b) => a.observed_at.localeCompare(b.observed_at)).slice(-1)[0] : undefined;
  if (!ndvi || !latest) return { kind: "unavailable" };
  const ok = ndvi.source.includes("Google Earth Engine") && ndvi.source.includes("COPERNICUS/S2_SR_HARMONIZED")
    && typeof latest.observed_at === "string" && numberIn(latest.ndvi_mean, -1, 1) && numberIn(latest.cloud_fraction, 0, 1)
    && numberIn(latest.valid_pixel_fraction, 0, 1) && typeof ndvi.credit === "string" && ndvi.credit.length > 0;
  if (!ok) return { kind: "unavailable" };
  return {
    kind: "real", date: latest.observed_at, ndvi: latest.ndvi_mean, cloudFraction: latest.cloud_fraction,
    validFraction: latest.valid_pixel_fraction, source: ndvi.source, credit: ndvi.credit,
    imageAvailable: !(area?.unavailable ?? []).some((u) => u.data_type === "satellite_image"),
    areaLabel: area?.area?.label,
  };
}
