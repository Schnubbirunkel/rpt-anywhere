import React from 'react';
import type { CoverTheme } from '../types';

const FALLBACK_PALETTES: [string, string][] = [
  ['#ff7a59', '#7c3aed'],
  ['#22d3ee', '#1e3a8a'],
  ['#f472b6', '#4c1d95'],
  ['#facc15', '#b91c1c'],
  ['#34d399', '#065f46'],
  ['#60a5fa', '#312e81'],
  ['#fb923c', '#831843'],
  ['#a3e635', '#14532d'],
];

function hashName(str: string): number {
  let h = 0;
  for (let i = 0; i < str.length; i++) {
    h = (h * 31 + str.charCodeAt(i)) >>> 0;
  }
  return h;
}

interface CoverArtProps {
  name: string;
  image?: string;
  theme?: CoverTheme;
}

export const CoverArt: React.FC<CoverArtProps> = ({ name, image, theme }) => {
  const [imgFailed, setImgFailed] = React.useState(false);

  React.useEffect(() => {
    setImgFailed(false);
  }, [image]);

  if (image && !imgFailed) {
    return (
      <img
        src={image}
        alt={name}
        onError={() => setImgFailed(true)}
        className="h-full w-full object-cover"
      />
    );
  }

  const cleanTitle = name.replace(/\s*\([^)]*\)\s*$/, '').toUpperCase();
  const displayTitle = cleanTitle.length > 22 ? cleanTitle.slice(0, 21) + '…' : cleanTitle;
  const h = hashName(name);
  const [c1, c2] = FALLBACK_PALETTES[h % FALLBACK_PALETTES.length];
  const uid = `cov-${h}`;

  return (
    <div className="relative h-full w-full overflow-hidden select-none">
      <svg
        viewBox="0 0 460 215"
        preserveAspectRatio="xMidYMid slice"
        className="h-full w-full block"
      >
        {theme === 'synth-red' && (
          <>
            <defs>
              <linearGradient id={`${uid}-sky`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#650d2a" />
                <stop offset="65%" stopColor="#8b1d41" />
                <stop offset="100%" stopColor="#46071c" />
              </linearGradient>
              <radialGradient id={`${uid}-sun`} cx="70%" cy="35%" r="28%">
                <stop offset="0%" stopColor="#ffb3ba" stopOpacity="0.95" />
                <stop offset="55%" stopColor="#ff6b81" stopOpacity="0.4" />
                <stop offset="100%" stopColor="#ff6b81" stopOpacity="0" />
              </radialGradient>
            </defs>
            <rect width="460" height="215" fill={`url(#${uid}-sky)`} />
            <rect width="460" height="215" fill={`url(#${uid}-sun)`} />
            <g stroke="#f472b6" strokeOpacity="0.45" strokeWidth="1.4">
              {[-180, -100, -30, 40, 110, 180, 260, 350, 460, 560, 640].map((x, idx) => (
                <line key={idx} x1="230" y1="102" x2={x} y2="215" />
              ))}
              {[106, 114, 124, 137, 153, 173, 197].map((y, idx) => (
                <line key={idx} x1="0" y1={y} x2="460" y2={y} />
              ))}
            </g>
          </>
        )}

        {theme === 'synth-purple' && (
          <>
            <defs>
              <linearGradient id={`${uid}-sky`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#2e1065" />
                <stop offset="60%" stopColor="#581c87" />
                <stop offset="100%" stopColor="#1e0b36" />
              </linearGradient>
              <radialGradient id={`${uid}-sun`} cx="70%" cy="34%" r="28%">
                <stop offset="0%" stopColor="#f5d0fe" stopOpacity="0.95" />
                <stop offset="50%" stopColor="#e879f9" stopOpacity="0.35" />
                <stop offset="100%" stopColor="#e879f9" stopOpacity="0" />
              </radialGradient>
            </defs>
            <rect width="460" height="215" fill={`url(#${uid}-sky)`} />
            <rect width="460" height="215" fill={`url(#${uid}-sun)`} />
            <g stroke="#c084fc" strokeOpacity="0.5" strokeWidth="1.4">
              {[-180, -100, -30, 40, 110, 180, 260, 350, 460, 560, 640].map((x, idx) => (
                <line key={idx} x1="230" y1="102" x2={x} y2="215" />
              ))}
              {[106, 114, 124, 137, 153, 173, 197].map((y, idx) => (
                <line key={idx} x1="0" y1={y} x2="460" y2={y} />
              ))}
            </g>
          </>
        )}

        {theme === 'moon-amber' && (
          <>
            <defs>
              <linearGradient id={`${uid}-bg`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#6b3d0e" />
                <stop offset="100%" stopColor="#3c2208" />
              </linearGradient>
            </defs>
            <rect width="460" height="215" fill={`url(#${uid}-bg)`} />
            {[
              [42, 34], [95, 58], [160, 28], [210, 74], [272, 42], [385, 92], [115, 110], [64, 135],
            ].map(([cx, cy], idx) => (
              <circle key={idx} cx={cx} cy={cy} r={idx % 2 === 0 ? 2 : 1.3} fill="#fde68a" opacity="0.55" />
            ))}
            <path
              d="M348 24 A44 44 0 1 1 304 82 A34 34 0 1 0 348 24 Z"
              fill="#fef08a"
            />
          </>
        )}

        {theme === 'moon-night' && (
          <>
            <defs>
              <linearGradient id={`${uid}-bg`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#0f172a" />
                <stop offset="100%" stopColor="#090e1a" />
              </linearGradient>
            </defs>
            <rect width="460" height="215" fill={`url(#${uid}-bg)`} />
            {[
              [34, 48], [88, 30], [140, 72], [190, 26], [248, 52], [302, 88], [412, 66], [70, 128], [220, 118],
            ].map(([cx, cy], idx) => (
              <circle key={idx} cx={cx} cy={cy} r={idx % 3 === 0 ? 2 : 1.2} fill="#e2e8f0" opacity="0.55" />
            ))}
            <path
              d="M360 22 A42 42 0 1 1 318 82 A33 33 0 1 0 360 22 Z"
              fill="#facc15"
            />
          </>
        )}

        {(theme === 'bricks-dark' || theme === 'bricks-purple') && (
          <>
            <rect
              width="460"
              height="215"
              fill={theme === 'bricks-purple' ? '#1e1b4b' : '#251015'}
            />
            {[0, 1, 2, 3, 4, 5, 6].map((row) =>
              [0, 1, 2, 3, 4, 5, 6, 7].map((col) => {
                const offset = (row % 2) * 32;
                const shade = ((row * 3 + col * 5) % 3) * 0.12;
                return (
                  <rect
                    key={`${row}-${col}`}
                    x={col * 64 - offset}
                    y={row * 32}
                    width="58"
                    height="26"
                    rx="3"
                    fill={theme === 'bricks-purple' ? '#4338ca' : '#5e1f2c'}
                    fillOpacity={0.55 + shade}
                  />
                );
              })
            )}
          </>
        )}

        {theme === 'stars' && (
          <>
            <defs>
              <linearGradient id={`${uid}-bg`} x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#162033" />
                <stop offset="100%" stopColor="#0f172a" />
              </linearGradient>
            </defs>
            <rect width="460" height="215" fill={`url(#${uid}-bg)`} />
            {Array.from({ length: 42 }).map((_, idx) => {
              const x = (idx * 73 + 19) % 445 + 8;
              const y = (idx * 47 + 13) % 190 + 10;
              const r = idx % 5 === 0 ? 2.6 : idx % 3 === 0 ? 1.8 : 1.1;
              return (
                <circle
                  key={idx}
                  cx={x}
                  cy={y}
                  r={r}
                  fill="#e2e8f0"
                  opacity={idx % 2 === 0 ? 0.85 : 0.45}
                />
              );
            })}
          </>
        )}

        {(theme === 'leaves-green' || theme === 'leaves-teal') && (
          <>
            <defs>
              <linearGradient id={`${uid}-bg`} x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor={theme === 'leaves-teal' ? '#114242' : '#14532d'} />
                <stop offset="100%" stopColor={theme === 'leaves-teal' ? '#092629' : '#0b2e19'} />
              </linearGradient>
            </defs>
            <rect width="460" height="215" fill={`url(#${uid}-bg)`} />
            {[
              [42, 36, -35], [132, 64, 25], [220, 32, -20], [315, 58, 35], [405, 42, -30],
              [78, 128, 40], [186, 118, -40], [285, 134, 15], [385, 124, -25], [348, 180, 30],
            ].map(([x, y, rot], idx) => (
              <ellipse
                key={idx}
                cx={x}
                cy={y}
                rx="26"
                ry="11"
                transform={`rotate(${rot} ${x} ${y})`}
                fill={theme === 'leaves-teal' ? '#2dd4bf' : '#84cc16'}
                fillOpacity={idx % 2 === 0 ? 0.55 : 0.35}
              />
            ))}
          </>
        )}

        {theme === 'waves' && (
          <>
            <rect width="460" height="215" fill="#172554" />
            <path
              d="M0 118 Q40 96 80 118 T160 118 T240 118 T320 118 T400 118 T480 118 L480 215 L0 215 Z"
              fill="#0284c7"
              opacity="0.65"
            />
            <path
              d="M0 144 Q40 124 80 144 T160 144 T240 144 T320 144 T400 144 T480 144 L480 215 L0 215 Z"
              fill="#22d3ee"
              opacity="0.75"
            />
            <path
              d="M0 172 Q40 154 80 172 T160 172 T240 172 T320 172 T400 172 T480 172 L480 215 L0 215 Z"
              fill="#67e8f9"
              opacity="0.65"
            />
          </>
        )}

        {theme === 'gears' && (
          <>
            <defs>
              <linearGradient id={`${uid}-bg`} x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#7c2d12" />
                <stop offset="100%" stopColor="#431407" />
              </linearGradient>
            </defs>
            <rect width="460" height="215" fill={`url(#${uid}-bg)`} />
            <circle cx="348" cy="70" r="56" fill="none" stroke="#ea580c" strokeWidth="24" opacity="0.5" />
            <circle cx="420" cy="162" r="34" fill="none" stroke="#f97316" strokeWidth="16" opacity="0.45" />
            <circle cx="255" cy="165" r="24" fill="none" stroke="#fb923c" strokeWidth="10" opacity="0.3" />
          </>
        )}

        {theme === 'clouds' && (
          <>
            <defs>
              <linearGradient id={`${uid}-bg`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#0284c7" />
                <stop offset="100%" stopColor="#0369a1" />
              </linearGradient>
            </defs>
            <rect width="460" height="215" fill={`url(#${uid}-bg)`} />
            <g fill="#e0f2fe" opacity="0.82">
              <circle cx="80" cy="72" r="28" />
              <circle cx="114" cy="64" r="34" />
              <circle cx="148" cy="74" r="24" />
              <circle cx="318" cy="96" r="24" />
              <circle cx="348" cy="88" r="32" />
              <circle cx="380" cy="98" r="22" />
            </g>
          </>
        )}

        {(!theme || theme === 'gradient') && (
          <>
            <defs>
              <linearGradient id={`${uid}-grad`} x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor={c1} />
                <stop offset="100%" stopColor={c2} />
              </linearGradient>
            </defs>
            <rect width="460" height="215" fill={`url(#${uid}-grad)`} />
            <circle cx="390" cy="42" r="115" fill="#ffffff" fillOpacity="0.09" />
            <circle cx="46" cy="215" r="95" fill="#ffffff" fillOpacity="0.06" />
            <circle cx="250" cy="192" r="54" fill="#ffffff" fillOpacity="0.09" />
          </>
        )}

        {/* Bottom readability gradient */}
        <defs>
          <linearGradient id={`${uid}-fade`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="45%" stopColor="#000000" stopOpacity="0" />
            <stop offset="100%" stopColor="#000000" stopOpacity="0.58" />
          </linearGradient>
        </defs>
        <rect width="460" height="215" fill={`url(#${uid}-fade)`} />
      </svg>

      {/* Bold arcade title stamp at bottom-left like screenshot */}
      <div className="pointer-events-none absolute inset-x-3.5 bottom-3 text-[20px] font-black tracking-wide text-white drop-shadow-[0_2px_6px_rgba(0,0,0,0.85)] leading-none truncate">
        {displayTitle}
      </div>
    </div>
  );
};
