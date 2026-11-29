import { useEffect, useRef } from "react";
import type { Language } from "../../api/client";
import { FieldArt } from "../../components/FieldArt";
import { t } from "../../i18n/strings";

// Home page, adapted from web/agriwise-design-reference.html (layout and palette only: no Tailwind,
// CDN fonts, icon fonts or remote images). Every button runs a real app action; the phone and
// "I heard" pictures are illustrations, not data. Copy follows GUARDRAILS: village area, not a
// field; no trends or categories; fictional sample data labelled; no speech output implied.

type Props = {
  lang: Language;
  setLang: (lang: Language) => void;
  demo: boolean;
  realSpeech: boolean;
  message?: string;
  onStart: () => void;
  onSample: () => void;
};

export const SECTIONS = { how: "how-it-works", shows: "what-it-shows", languages: "languages", privacy: "privacy" } as const;

export function Landing({ lang, setLang, demo, realSpeech, message, onStart, onSample }: Props) {
  const s = t[lang];
  const rootRef = useRef<HTMLElement>(null);

  // Motion is intentionally progressive: without JS, every section remains readable.
  // With it, the long-form landing page gets the paced, editorial reveal used by the reference.
  useEffect(() => {
    const root = rootRef.current;
    if (!root || !("IntersectionObserver" in window)) return;
    root.classList.add("lp-motion-ready");
    const items = Array.from(root.querySelectorAll<HTMLElement>(".lp-reveal"));
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("lp-in-view");
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.16 });
    items.forEach((item) => observer.observe(item));
    return () => observer.disconnect();
  }, []);

  return (
    <main className="lp" ref={rootRef}>
      <section className="lp-hero" aria-labelledby="lp-title">
        <div className="lp-hero-bg" aria-hidden="true"><FieldArt height={900} idSuffix="landing" /></div>
        <div className="lp-hero-orbit lp-orbit-one" aria-hidden="true" />
        <div className="lp-hero-orbit lp-orbit-two" aria-hidden="true" />
        <div className="lp-wrap lp-hero-grid">
          <div className="lp-hero-copy lp-hero-enter">
            {demo && <p role="status" className="lp-demo">{s.demoBanner}</p>}
            {message && <p role="status" className="lp-message">{message}</p>}
            <span className="lp-badge"><i aria-hidden="true" />{s.lpBadge}</span>
            <h1 id="lp-title" className="lp-display">{s.lpTitle}</h1>
            <p className="lp-lead">{s.lpSub}</p>
            <div className="lp-ctas">
              <button className="lp-btn lp-btn-primary" onClick={onStart}>
                <span className="lp-btn-symbol" aria-hidden="true">↗</span> {s.lpStart}
              </button>
              <button className="lp-btn lp-btn-secondary" onClick={onSample}>
                {s.lpSample}
              </button>
            </div>
            {!realSpeech && <p className="lp-note">{s.lpPreviewNote}</p>}
            <p className="lp-trust">
              <span>{s.lpTrust1}</span><span aria-hidden="true">•</span>
              <span>{s.lpTrust2}</span><span aria-hidden="true">•</span>
              <span>{s.lpTrust3}</span>
            </p>
          </div>

          <figure className="lp-hero-photo" aria-label="Farmer standing beside a green crop field at sunrise">
            <img src="/images/agriwise-hero-farm.png" alt="Farmer standing beside a green crop field at sunrise" />
            <figcaption><span>AGRIWISE / SAMPLE VILLAGE</span><span>VOICE-FIRST INSIGHTS</span></figcaption>
          </figure>
        </div>
        <a className="lp-scroll-cue" href={`#${SECTIONS.how}`} aria-label={s.lpNavHow}><span>SCROLL TO EXPLORE</span><i aria-hidden="true">↓</i></a>
      </section>

      <section id={SECTIONS.how} className="lp-editorial lp-process lp-reveal">
        <div className="lp-wrap">
          <p className="lp-kicker">01 — {s.lpNavHow}</p>
          <div className="lp-editorial-intro">
            <h2>{s.lpHowTitle}</h2>
            <p>{s.lpHowSub}</p>
          </div>
          <div className="lp-process-list">
            <article><span>01</span><div><h3>{s.lpStep1Title}</h3><p>{s.lpStep1Text}</p></div></article>
            <article><span>02</span><div><h3>{s.lpStep2Title}</h3><p>{s.lpStep2Text}</p></div></article>
            <article><span>03</span><div><h3>{s.lpStep3Title}</h3><p>{s.lpStep3Text}</p></div></article>
          </div>
        </div>
      </section>

      <section id={SECTIONS.shows} className="lp-editorial lp-scope lp-reveal">
        <div className="lp-wrap lp-scope-grid">
          <figure className="lp-hands-photo"><img src="/images/agriwise-hands-field.png" alt="Hands holding a young crop plant" /></figure>
          <div className="lp-scope-copy">
            <p className="lp-kicker">02 — {s.lpNavShows}</p>
            <h2>{s.lpCanTitle}</h2>
            <p className="lp-editorial-lead">{s.lpCanBody}</p>
            <ul className="lp-editorial-list">
              <li>{s.lpCan1}</li><li>{s.lpCan2}</li><li>{s.lpCan3}</li>
            </ul>
            {demo && <p className="lp-sample-note">{s.lpCanDemo}</p>}
          </div>
        </div>
      </section>

      <section id={SECTIONS.languages} className="lp-editorial lp-details lp-reveal">
        <div className="lp-wrap lp-details-grid">
          <article>
            <p className="lp-kicker">03 — {s.lpNavLang}</p>
            <h2>{s.lpLangTitle}</h2>
            <p>{s.lpLangBody}</p>
            <div className="lp-lang" role="group" aria-label={s.language}>
              <button aria-pressed={lang === "hi"} onClick={() => setLang("hi")}>हिंदी (Hindi)</button>
              <button aria-pressed={lang === "en"} onClick={() => setLang("en")}>English</button>
            </div>
            <p className="lp-footnote">{s.lpLangMixed}</p>
          </article>
          <article id={SECTIONS.privacy}>
            <p className="lp-kicker">04 — {s.lpNavPrivacy}</p>
            <h2>{s.lpPrivacyTitle}</h2>
            <ol className="lp-privacy-list"><li>{s.lpPrivacy1}</li><li>{s.lpPrivacy2}</li><li>{s.lpPrivacy3}</li></ol>
          </article>
        </div>
      </section>

      <section className="lp-closing lp-reveal">
        <img src="/images/agriwise-hero-farm.png" alt="Green crop field at sunrise" />
        <div className="lp-closing-overlay"><p className="lp-kicker">AGRIWISE / SAMPLE VILLAGE</p><h2>{s.lpFinalTitle}</h2><p>{s.lpFinalBody}</p><div className="lp-ctas"><button className="lp-btn lp-btn-primary" onClick={onStart}><span className="lp-btn-symbol" aria-hidden="true">↗</span>{s.lpStart}</button><button className="lp-btn lp-btn-secondary" onClick={onSample}>{s.lpSample}</button></div></div>
      </section>

      <footer className="lp-footer">
        <div className="lp-wrap lp-footer-row">
          <span>{s.lpFooter1}</span>
          <span>{s.lpFooter2}</span>
        </div>
      </footer>
    </main>
  );
}

// Sticky top bar on every screen. Section links appear on the home page only.
export function SiteHeader({ lang, setLang, showNav, onHome, onStart }: {
  lang: Language; setLang: (lang: Language) => void; showNav: boolean; onHome: () => void; onStart: () => void;
}) {
  const s = t[lang];
  return (
    <header className="lp-header">
      <div className="lp-wrap lp-header-row">
        <button className="lp-brand" onClick={onHome}>
          <span className="lp-brand-mark" aria-hidden="true" />AgriWise
        </button>
        {showNav && (
          <nav className="lp-nav" aria-label={s.lpNavLabel}>
            <a href={`#${SECTIONS.how}`}>{s.lpNavHow}</a>
            <a href={`#${SECTIONS.shows}`}>{s.lpNavShows}</a>
            <a href={`#${SECTIONS.languages}`}>{s.lpNavLang}</a>
            <a href={`#${SECTIONS.privacy}`}>{s.lpNavPrivacy}</a>
          </nav>
        )}
        <div className="lp-header-actions">
          <div className="lp-lang lp-lang-sm" role="group" aria-label={s.language}>
            <button aria-pressed={lang === "hi"} onClick={() => setLang("hi")}>हिंदी</button>
            <button aria-pressed={lang === "en"} onClick={() => setLang("en")}>English</button>
          </div>
          {showNav && (
            <button className="lp-btn lp-btn-primary lp-btn-sm" onClick={onStart}>
              <span className="lp-btn-symbol" aria-hidden="true">↗</span><span className="lp-hide-xs"> {s.lpStart}</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
