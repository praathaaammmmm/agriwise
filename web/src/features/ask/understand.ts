// On-phone understanding: question type, village and reply language.
// Detection is fallible; the read-back states what was understood and the
// farmer can switch language at any time. The server re-checks the question type.
import type { Language, Village } from "../../api/client";

const DEVANAGARI = /[ऀ-ॿ]/;
const ROMAN_HINDI = ["mera", "meri", "mere", "fasal", "kaisi", "kaise", "hai", "kya", "gaon", "gaanv",
  "badh", "rahi", "batao", "mein", "kheti", "hariyali", "namuna", "khet"];

const GREENERY = ["फसल", "फ़सल", "खेती", "हरियाली", "बढ़", "बढ", "fasal", "fasl", "kheti", "hariyali",
  "badh", "crop", "crops", "green", "greenery", "growing"];
const OUT_OF_SCOPE = ["बीमारी", "रोग", "कीड़", "पानी", "सिंचाई", "बारिश", "मौसम", "मंडी", "भाव", "खाद", "उपज",
  "bimari", "rog", "keeda", "paani", "pani", "sinchai", "barish", "mausam", "mandi", "bhav", "khad", "upaj",
  "disease", "pest", "water", "irrigat", "rain", "weather", "price", "fertili", "yield", "health"];

// Simulated microphone phrases (Stage 1). Same IDs as the API stub.
export const SIMULATED_PHRASES: { id: string; text: string; purpose: "question" | "village" | "switch" }[] = [
  { id: "hi_crop", text: "मेरी फसल कैसी बढ़ रही है?", purpose: "question" },
  { id: "hinglish_crop", text: "Meri fasal kaisi badh rahi hai?", purpose: "question" },
  { id: "en_crop", text: "How is my crop growing?", purpose: "question" },
  { id: "hi_crop_village", text: "नमूना गाँव में फसल कैसी बढ़ रही है?", purpose: "question" },
  { id: "en_crop_village", text: "How are the crops growing in Sample village?", purpose: "question" },
  { id: "hi_unsupported", text: "आज मंडी में गेहूँ का भाव क्या है?", purpose: "question" },
  { id: "en_unsupported", text: "Is there standing water in my field?", purpose: "question" },
  { id: "hi_village", text: "नमूना गाँव", purpose: "village" },
  { id: "en_village", text: "Sample village", purpose: "village" },
  { id: "hinglish_switch_en", text: "English mein batao", purpose: "switch" },
  { id: "en_switch_hi", text: "Reply in Hindi", purpose: "switch" },
];

function words(text: string): string[] {
  return text.toLowerCase().split(/[^a-zऀ-ॿ]+/).filter(Boolean);
}

function contains(text: string, list: string[]): boolean {
  const lowered = text.toLowerCase();
  const tokens = words(text);
  return list.some((w) => (/[a-z]/.test(w) ? tokens.some((t) => t.startsWith(w)) : lowered.includes(w)));
}

export function detectLanguage(text: string): Language {
  if (DEVANAGARI.test(text)) return "hi";
  return words(text).some((t) => ROMAN_HINDI.includes(t)) ? "hi" : "en";
}

export function detectSwitch(text: string): Language | null {
  const t = text.toLowerCase();
  if (/english (mein|me|main)|in english/.test(t)) return "en";
  if (/hindi (mein|me|main)|in hindi|हिंदी में/.test(t)) return "hi";
  return null;
}

export function detectIntent(text: string): "village_greenery" | "unsupported" {
  if (contains(text, OUT_OF_SCOPE)) return "unsupported";
  return contains(text, GREENERY) ? "village_greenery" : "unsupported";
}

export function matchVillage(text: string, villages: Village[]): Village | null {
  const t = text.toLowerCase();
  return villages.find((v) => v.aliases.some((a) => t.includes(a.toLowerCase()))) ?? null;
}
