export declare const SETTINGS: {
  calibrateMs: number; minThreshold: number; maxThreshold: number; floorMultiplier: number;
  minActivity: number; activityMultiplier: number;
  silenceMs: number; noSpeechMs: number; maxMs: number; minVoicedMs: number; postRollMs: number;
};
export declare const READY_EPS: number;
export type CaptureStats = {
  reason: string; capturedMs: number; sentMs: number; firstVoiceMs: number | null; lastVoiceMs: number | null;
  skippedSilentMs: number; threshold: number;
};
export declare function frameRms(samples: Float32Array | number[]): number;
export declare function hasSignal(samples: Float32Array | number[]): boolean;
export declare function threshold(levels: number[], frameMs: number, s?: typeof SETTINGS): number;
export declare function activityThreshold(levels: number[], frameMs: number, s?: typeof SETTINGS): number;
export declare function voiceSpan(levels: number[], thr: number, frameMs: number): { first: number; last: number; voicedMs: number };
export declare function endpoint(levels: number[], frameMs: number, s?: typeof SETTINGS): "continue" | "stop" | "limit" | "no_speech";
export declare function keepRange(levels: number[]): [number, number];
export declare class Capture {
  constructor(sampleRate: number, s?: typeof SETTINGS);
  readonly ready: boolean;
  push(frame: Float32Array): { becameReady: boolean; state: "waiting" | "continue" | "stop" | "limit" | "no_speech" };
  finalize(reason: string): { samples: Float32Array; stats: CaptureStats };
}
export declare function resampleTo16k(input: Float32Array, rate: number): Float32Array;
export declare function toInt16(samples: Float32Array): Int16Array;
export declare function pcmToWav(pcm: Int16Array, rate?: number): ArrayBuffer;
