import type { CSSProperties } from "react";

// AgriWise palette: deep agricultural greens with a bright leaf-green accent.
export const color = {
  deep: "#0b3b2c",
  deeper: "#072a1f",
  leaf: "#9be15d",
  leafSoft: "#e6f4d9",
  cream: "#f4f8ef",
  text: "#10241b",
  muted: "#46594f",
  sampleBg: "#ffe8b3",
  sampleText: "#6b4200",
};

export const ui: Record<string, CSSProperties> = {
  primary: { display: "block", width: "100%", minHeight: 56, fontSize: 21, padding: "14px 20px", marginTop: 12, borderRadius: 16, border: "none", background: color.deep, color: "#fff", fontWeight: 700 },
  secondary: { display: "block", width: "100%", minHeight: 52, fontSize: 19, padding: "12px 20px", marginTop: 12, borderRadius: 16, border: `2px solid ${color.deep}`, background: "#fff", color: color.deep, fontWeight: 600 },
  small: { fontSize: 16, minHeight: 40, padding: "8px 14px", borderRadius: 12, border: `1px solid ${color.muted}`, background: "#fff", color: color.text },
  lang: { fontSize: 17, minHeight: 44, padding: "8px 14px", borderRadius: 999, border: `2px solid ${color.deep}`, background: "#fff", color: color.deep },
  langOn: { fontSize: 17, minHeight: 44, padding: "8px 14px", borderRadius: 999, border: `2px solid ${color.deep}`, background: color.deep, color: "#fff", fontWeight: 700 },
  chip: { display: "inline-block", fontSize: 18, minHeight: 44, padding: "10px 16px", margin: "8px 8px 0 0", borderRadius: 999, border: "none", background: color.leafSoft, color: color.deep, textAlign: "left" },
  strip: { background: color.leafSoft, color: color.deep, padding: "8px 16px", fontSize: 15, textAlign: "center" },
  status: { background: "#eef1ec", color: color.text, padding: "10px 14px", borderRadius: 12, fontSize: 16, marginTop: 12 },
  big: { fontSize: 22, lineHeight: 1.55, color: color.text },
  card: { background: "#fff", borderRadius: 24, padding: 20, marginTop: 12, boxShadow: "0 6px 20px rgba(11,59,44,0.10)" },
  hero: { background: `linear-gradient(160deg, ${color.deep}, ${color.deeper})`, color: "#fff", borderRadius: 28, padding: "22px 20px 24px", textAlign: "center", boxShadow: "0 10px 28px rgba(7,42,31,0.30)" },
  micButton: { display: "block", width: 168, height: 168, margin: "20px auto 8px", borderRadius: "50%", border: "none", background: color.leaf, color: color.deeper, fontSize: 72, boxShadow: "0 0 0 14px rgba(155,225,93,0.22), 0 0 0 28px rgba(155,225,93,0.10)" },
  onDark: { display: "block", width: "100%", minHeight: 52, fontSize: 19, padding: "12px 20px", marginTop: 16, borderRadius: 16, border: "2px solid rgba(255,255,255,0.85)", background: "transparent", color: "#fff", fontWeight: 600 },
  samplePill: { display: "inline-block", background: color.sampleBg, color: color.sampleText, fontWeight: 700, fontSize: 15, padding: "6px 12px", borderRadius: 999 },
};
