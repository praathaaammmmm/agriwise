// Original decorative illustration of a crop field (no external image).
// It is scenery only: it represents no data, place or measurement.
export function FieldArt({ height = 230, idSuffix = "a" }: { height?: number; idSuffix?: string }) {
  const sky = `sky-${idSuffix}`;
  const field = `field-${idSuffix}`;
  return (
    <svg viewBox="0 0 430 230" preserveAspectRatio="xMidYMid slice" height={height} role="img" aria-hidden="true" style={{ display: "block", width: "100%" }}>
      <defs>
        <linearGradient id={sky} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1f6b4a" />
          <stop offset="1" stopColor="#7cc26b" />
        </linearGradient>
        <linearGradient id={field} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#2f7d3a" />
          <stop offset="1" stopColor="#0b3b2c" />
        </linearGradient>
      </defs>
      <rect width="430" height="230" fill={`url(#${sky})`} />
      <circle cx="350" cy="58" r="30" fill="#f6e27a" opacity="0.9" />
      <path d="M0 120 C 90 92, 170 104, 250 96 S 380 84, 430 100 L430 230 L0 230 Z" fill="#3f8f45" />
      <path d="M0 140 C 110 118, 210 132, 300 120 S 400 116, 430 124 L430 230 L0 230 Z" fill={`url(#${field})`} />
      {Array.from({ length: 9 }).map((_, i) => (
        <path key={i} d={`M${-40 + i * 60} 230 Q ${170 + i * 10} 150, ${215 + i * 4} 138`} stroke="#9be15d" strokeWidth="3" fill="none" opacity="0.45" />
      ))}
      {Array.from({ length: 14 }).map((_, i) => {
        const x = 10 + i * 31;
        const h = 34 + (i % 3) * 10;
        return (
          <g key={i} stroke="#c8ef8f" strokeWidth="2.5" fill="none" strokeLinecap="round">
            <path d={`M${x} 230 L${x} ${230 - h}`} />
            <path d={`M${x} ${226 - h * 0.5} q 8 -10 14 -12`} />
            <path d={`M${x} ${222 - h * 0.7} q -8 -10 -14 -12`} />
          </g>
        );
      })}
    </svg>
  );
}
