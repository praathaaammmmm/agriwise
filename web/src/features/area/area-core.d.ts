import type { NdviDate, WeatherValue } from "../../api/client";
export declare function scale(v: number, min: number, max: number): number;
export declare function weatherMeasures(values: WeatherValue[] | undefined): { rain: WeatherValue | null; tmax: WeatherValue | null; tmin: WeatherValue | null };
export declare function periodDays(start: string, end: string): number | null;
export declare function ndviSideBySide(dates: NdviDate[] | undefined): NdviDate[];
export declare function parseCsv(text: string): Record<string, string>[];
export declare function sharePct(f: number): string;
