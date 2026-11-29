import type { Notice as NoticeText } from "../i18n/strings";
import { ui } from "./ui";

type Props = { notice: NoticeText; agree: string; decline: string; busy: boolean; onAgree: () => void; onDecline: () => void };

// Consent notices and the spoken-replies prompt: large text, two big buttons.
export function Notice({ notice, agree, decline, busy, onAgree, onDecline }: Props) {
  return (
    <section role="dialog" aria-labelledby="notice-title" style={ui.card}>
      <h2 id="notice-title" style={{ fontSize: 26 }}>{notice.title}</h2>
      {notice.body.map((line) => <p key={line} style={{ fontSize: 18 }}>{line}</p>)}
      <button style={ui.primary} disabled={busy} onClick={onAgree}>{agree}</button>
      <button style={ui.secondary} disabled={busy} onClick={onDecline}>{decline}</button>
    </section>
  );
}
