// Pure conversation logic (no DOM), unit-tested in Node.
// Context lives in browser memory only and may hold ONLY validated topic IDs, structured details
// (days since watering, season), the reply language, the slot a follow-up asked for, the re-ask
// count and a turn counter. Never question text or other free text. The API validates it again.

const SLOTS = ["days", "season"];
const TOPIC_ID = /^[a-z_]{2,40}$/;

/** Keep only the allowed, well-typed fields of a context object; anything else is dropped. */
export function sanitizeContext(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const int = (v, lo, hi) => (Number.isInteger(v) && v >= lo && v <= hi ? v : null);
  return {
    topics: Array.isArray(raw.topics) ? raw.topics.filter((t) => typeof t === "string" && TOPIC_ID.test(t)).slice(0, 3) : [],
    days: int(raw.days, 0, 60),
    season: raw.season === "kharif" || raw.season === "rabi" ? raw.season : null,
    reply_language: raw.reply_language === "en" || raw.reply_language === "hi" ? raw.reply_language : null,
    asked: SLOTS.includes(raw.asked) ? raw.asked : null,
    reasks: int(raw.reasks, 0, 1) ?? 0,
    turn: int(raw.turn, 0, 1000) ?? 0,
  };
}

/**
 * What a conversation event does:
 *  playback: "stop" | "keep"   next: "listen" | "idle" | "answered" | "none"   context: "keep" | "clear"
 */
export function actionFor(event) {
  switch (event) {
    case "interrupt": return { playback: "stop", next: "listen", context: "keep" };   // stop speaking, ask now
    case "stop": return { playback: "stop", next: "idle", context: "keep" };          // Stop: halt, keep the topic
    case "cancel": return { playback: "stop", next: "idle", context: "clear" };       // cancel a misheard question
    case "end": return { playback: "stop", next: "none", context: "clear" };          // End conversation
    case "leave": return { playback: "stop", next: "none", context: "clear" };        // page hidden / unmounted
    case "answer_follow_up": return { playback: "keep", next: "listen", context: "keep" }; // asked for a detail
    case "answer_ok": return { playback: "keep", next: "answered", context: "keep" };
    default: throw new Error(`unknown event ${event}`);
  }
}

/**
 * Reply language for a question. A reply to our own follow-up question, or a tapped suggestion,
 * keeps the language of the conversation; otherwise the farmer's choice (Auto = spoken language).
 */
export function replyLanguageFor({ mode, detected, text, context, continuing, detect }) {
  if (continuing && context && context.reply_language) return context.reply_language;
  if (mode === "hi" || mode === "en") return mode;
  if (detected === "Hindi") return "hi";
  if (detected === "English") return "en";
  return detect(text);
}
