export type PlaybackStats = { reason: "complete" | "stopped"; startDelayMs: number | null; elementDurationMs: number | null; endedAtMs: number };
export declare function wavDurationMs(buf: ArrayBuffer): number | null;
export declare function playToEnd(audio: HTMLAudioElement, signal: AbortSignal, now?: () => number): Promise<PlaybackStats>;
