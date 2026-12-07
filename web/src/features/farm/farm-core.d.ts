import type { SatelliteBlock } from "../../api/client";
export declare function pct(f: unknown): string | null;
export declare function ndviBar(v: unknown): number;
export declare function satelliteView(block: SatelliteBlock | null | undefined): {
  kind: "real" | "sample" | "unavailable"; image: string | null; sample: boolean; reason: string | null;
};
export declare function pixelToLonLat(x: number, y: number, bounds: [number, number, number, number], W: number, H: number): [number, number];
export declare function lonLatToPixel(lon: number, lat: number, bounds: [number, number, number, number], W: number, H: number): [number, number];
