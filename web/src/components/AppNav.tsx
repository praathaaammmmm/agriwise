import type { Language } from "../api/client";

export type NavItem = "home" | "fields" | "health" | "ask" | "history" | "profile";
const ITEMS: NavItem[] = ["home", "fields", "health", "ask", "history", "profile"];
const LABEL: Record<Language, Record<NavItem, string>> = {
  en: { home: "Home", fields: "My Fields", health: "Field Health", ask: "Ask AgriWise", history: "History", profile: "Profile" },
  hi: { home: "होम", fields: "मेरे खेत", health: "खेत की सेहत", ask: "AgriWise से पूछें", history: "इतिहास", profile: "प्रोफ़ाइल" },
};
const ICON: Record<NavItem, string> = { home: "🏠", fields: "🌾", health: "🛰️", ask: "🎤", history: "🕘", profile: "👤" };

/** Main navigation. Horizontally scrollable on phones; every item opens a working screen. */
export function AppNav({ lang, active, onSelect }: { lang: Language; active: NavItem; onSelect: (i: NavItem) => void }) {
  return (
    <nav className="app-nav" aria-label={lang === "hi" ? "मुख्य नेविगेशन" : "Main navigation"}>
      {ITEMS.map((i) => (
        <button key={i} aria-current={active === i ? "page" : undefined} onClick={() => onSelect(i)}>
          <span aria-hidden="true">{ICON[i]}</span> {LABEL[lang][i]}
        </button>
      ))}
    </nav>
  );
}
