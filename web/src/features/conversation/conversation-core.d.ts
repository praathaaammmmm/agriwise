export type ConvContext = {
  topics: string[]; days: number | null; season: "kharif" | "rabi" | null; reply_language: "en" | "hi" | null;
  asked: "days" | "season" | null; reasks: number; turn: number;
};
export type ConvEvent = "interrupt" | "stop" | "cancel" | "end" | "leave" | "answer_follow_up" | "answer_ok";
export declare function sanitizeContext(raw: unknown): ConvContext | null;
export declare function actionFor(event: ConvEvent): {
  playback: "stop" | "keep"; next: "listen" | "idle" | "answered" | "none"; context: "keep" | "clear";
};
export declare function replyLanguageFor(args: {
  mode: "auto" | "en" | "hi"; detected: string | null; text: string; context: ConvContext | null;
  continuing: boolean; detect: (text: string) => "en" | "hi";
}): "en" | "hi";
