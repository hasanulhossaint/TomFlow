import { useEffect, useState } from "react";

export type HudStyleId =
  | "capsule_wave"
  | "orb_pulse"
  | "line_spectrum"
  | "dual_mirror"
  | "dot_matrix";

export type HudStateMode = "dictate" | "translate" | "processing" | "error";

interface HudOption {
  id: HudStyleId;
  name: string;
  sizeLabel: string;
  summary: string;
}

export const HUD_STYLE_OPTIONS: HudOption[] = [
  {
    id: "capsule_wave",
    name: "Minimal Capsule Wave",
    sizeLabel: "116×32 px",
    summary: "Compact rounded capsule with indicator dot and 9 voice-reactive equalizer bars.",
  },
  {
    id: "orb_pulse",
    name: "Compact Glowing Orb",
    sizeLabel: "48×48 px",
    summary: "Circular breathing halo and reactive inner core that expands cleanly with speech.",
  },
  {
    id: "line_spectrum",
    name: "Fluid Ribbon Waveform",
    sizeLabel: "136×30 px",
    summary: "Slim horizontal pill drawing a continuous multi-harmonic audio wave ribbon.",
  },
  {
    id: "dual_mirror",
    name: "Mirrored Center Equalizer",
    sizeLabel: "124×34 px",
    summary: "Symmetrical 9-bar studio equalizer radiating outward from a crisp center horizon.",
  },
  {
    id: "dot_matrix",
    name: "Micro LED Dot Matrix",
    sizeLabel: "118×34 px",
    summary: "Hardware-style 9×3 micro-LED dot meter that lights up row by row with voice gain.",
  },
];

const BAR_INDICES = [0, 1, 2, 3, 4, 5, 6, 7, 8];

export function HudStylePreview({ isDark }: { isDark: boolean }) {
  const [activeStyle, setActiveStyle] = useState<HudStyleId>("capsule_wave");
  const [hudState, setHudState] = useState<HudStateMode>("dictate");
  const [phase, setPhase] = useState<number>(0);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setPhase((p) => (p + 0.22) % (Math.PI * 200));
    }, 55);
    return () => window.clearInterval(timer);
  }, []);

  const selectedMeta =
    HUD_STYLE_OPTIONS.find((opt) => opt.id === activeStyle) ?? HUD_STYLE_OPTIONS[0];

  const accentHex =
    hudState === "translate"
      ? "#3B82F6"
      : hudState === "processing"
      ? "#30A46C"
      : hudState === "error"
      ? "#DC2626"
      : "#E5484D";

  const barHex =
    hudState === "error"
      ? "#EF4444"
      : isDark
      ? "#F4F4F6"
      : "#0F172A";

  const hudBgHex = isDark ? "#14161B" : "#FFFFFF";
  const hudBorderHex = isDark ? "#2A2E37" : "#CBD5E1";

  const getBarNorm = (idx: number): number => {
    const dist = Math.abs(idx - 4) / 4;
    const weight = 1 - 0.52 * Math.pow(dist, 1.3);
    if (hudState === "processing") {
      return 0.22 + 0.45 * weight * (0.5 + 0.5 * Math.sin(phase * 1.15 - idx * 0.65));
    }
    if (hudState === "error") {
      return 0.2 + 0.26 * weight * (0.5 + 0.5 * Math.sin(phase * 2.2));
    }
    const wave = 0.5 + 0.5 * Math.sin(phase * 1.35 - idx * 0.72);
    const micro = 0.5 + 0.5 * Math.cos(phase * 2.0 + idx * 1.1);
    return Math.min(1, Math.max(0.16, 0.18 + weight * (0.42 + 0.32 * wave + 0.1 * micro)));
  };

  const buildRibbonPoints = (): string => {
    const pts: string[] = [];
    const steps = 28;
    const startX = 27;
    const endX = 124;
    const cy = 15;
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const x = startX + t * (endX - startX);
      const env = Math.sin(t * Math.PI);
      const amp =
        hudState === "processing"
          ? 5.0 * Math.sin(phase * 1.6 - t * 9)
          : hudState === "error"
          ? 3.2 * Math.sin(phase * 2.6 - t * 14)
          : 8.5 * Math.sin(phase * 2.1 - t * 11.5);
      const y = cy + env * amp;
      pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    }
    return pts.join(" ");
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
      {/* Left: Style Selector List */}
      <div className="lg:col-span-5 flex flex-col justify-between gap-2">
        {HUD_STYLE_OPTIONS.map((opt, index) => {
          const isActive = opt.id === activeStyle;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => setActiveStyle(opt.id)}
              className={`w-full text-left rounded-lg border px-4 py-3 transition-colors cursor-pointer ${
                isActive
                  ? "bg-white dark:bg-[#1C2028] border-slate-300 dark:border-[#39404F] text-slate-900 dark:text-[#F4F4F6]"
                  : "bg-transparent border-slate-200 dark:border-[#272B35] text-slate-600 dark:text-[#9BA1A6] hover:bg-slate-50 dark:hover:bg-[#181B21]"
              }`}
            >
              <div className="flex items-center justify-between gap-4">
                <span className="font-display text-sm font-semibold">
                  0{index + 1}. {opt.name}
                </span>
                <span className="font-mono text-[11px] text-slate-500 dark:text-[#9BA1A6] tabular-nums whitespace-nowrap shrink-0">
                  {opt.sizeLabel}
                </span>
              </div>
              <p className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-[#9BA1A6]">
                {opt.summary}
              </p>
            </button>
          );
        })}
      </div>

      {/* Right: Interactive Live HUD Stage */}
      <div className="lg:col-span-7 rounded-xl border border-slate-200 dark:border-[#272B35] bg-white dark:bg-[#181B21] p-6 flex flex-col justify-between gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 dark:border-[#272B35] pb-4">
          <div>
            <div className="text-xs text-slate-500 dark:text-[#9BA1A6]">
              Interactive Desktop Overlay Preview · Win32 WS_EX_NOACTIVATE
            </div>
            <h3 className="font-display text-base font-semibold text-slate-900 dark:text-[#F4F4F6] mt-0.5">
              {selectedMeta.name}
            </h3>
          </div>

          <div className="flex flex-wrap items-center gap-1 p-1 rounded-lg bg-slate-100 dark:bg-[#111317] border border-slate-200 dark:border-[#272B35]">
            {(
              [
                ["dictate", "Bangla"],
                ["translate", "English"],
                ["processing", "Processing"],
                ["error", "Error"],
              ] as const
            ).map(([mode, label]) => (
              <button
                key={mode}
                type="button"
                onClick={() => setHudState(mode)}
                className={`px-2.5 py-1 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  hudState === mode
                    ? "bg-white dark:bg-[#222630] text-slate-900 dark:text-[#F4F4F6]"
                    : "text-slate-600 dark:text-[#9BA1A6] hover:text-slate-900 dark:hover:text-[#F4F4F6]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Simulated Windows Desktop Backdrop with Live HUD */}
        <div
          className={`relative rounded-lg border p-8 min-h-[210px] flex flex-col items-center justify-center transition-colors ${
            isDark
              ? "bg-[#0E1014] border-[#272B35]"
              : "bg-[#EEF2F6] border-slate-200"
          }`}
        >
          <div className="text-xs text-slate-500 dark:text-[#88909A] mb-6 text-center max-w-sm">
            Text-free floating overlay stays above your active cursor without stealing focus from Chrome, Messenger, or Word.
          </div>

          <div className="flex items-center justify-center h-16">
            {activeStyle === "capsule_wave" && (
              <svg width="174" height="48" viewBox="0 0 116 32" aria-label="Minimal Capsule Wave HUD preview">
                <rect
                  x="1"
                  y="1"
                  width="114"
                  height="30"
                  rx="15"
                  fill={hudBgHex}
                  stroke={hudBorderHex}
                  strokeWidth="1"
                />
                <circle cx="16" cy="16" r="3.5" fill={accentHex} />
                {BAR_INDICES.map((i) => {
                  const h = Math.max(3, getBarNorm(i) * 16);
                  return (
                    <rect
                      key={i}
                      x={30 + i * 8.2}
                      y={16 - h / 2}
                      width="2.6"
                      height={h}
                      rx="1.3"
                      fill={barHex}
                    />
                  );
                })}
              </svg>
            )}

            {activeStyle === "orb_pulse" && (
              <svg width="72" height="72" viewBox="0 0 48 48" aria-label="Compact Glowing Orb HUD preview">
                <circle
                  cx="24"
                  cy="24"
                  r="21"
                  fill={hudBgHex}
                  stroke={hudBorderHex}
                  strokeWidth="1.2"
                />
                <circle
                  cx="24"
                  cy="24"
                  r={12.5 + 3.8 * (0.5 + 0.5 * Math.sin(phase * 1.4))}
                  fill="none"
                  stroke={accentHex}
                  strokeOpacity="0.45"
                  strokeWidth="2"
                />
                <circle
                  cx="24"
                  cy="24"
                  r={6.2 + 2.4 * (0.5 + 0.5 * Math.sin(phase * 1.8))}
                  fill={accentHex}
                />
              </svg>
            )}

            {activeStyle === "line_spectrum" && (
              <svg width="204" height="45" viewBox="0 0 136 30" aria-label="Fluid Ribbon Waveform HUD preview">
                <rect
                  x="1"
                  y="1"
                  width="134"
                  height="28"
                  rx="14"
                  fill={hudBgHex}
                  stroke={hudBorderHex}
                  strokeWidth="1"
                />
                <circle cx="15" cy="15" r="3.5" fill={accentHex} />
                <polyline
                  fill="none"
                  stroke={barHex}
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  points={buildRibbonPoints()}
                />
              </svg>
            )}

            {activeStyle === "dual_mirror" && (
              <svg width="186" height="51" viewBox="0 0 124 34" aria-label="Mirrored Center Equalizer HUD preview">
                <rect
                  x="1"
                  y="1"
                  width="122"
                  height="32"
                  rx="16"
                  fill={hudBgHex}
                  stroke={hudBorderHex}
                  strokeWidth="1"
                />
                <circle cx="16" cy="17" r="3.5" fill={accentHex} />
                <line
                  x1="28"
                  y1="17"
                  x2="112"
                  y2="17"
                  stroke={barHex}
                  strokeOpacity="0.22"
                  strokeWidth="1"
                />
                {BAR_INDICES.map((i) => {
                  const half = Math.max(2.2, getBarNorm(i) * 9.5);
                  return (
                    <rect
                      key={i}
                      x={30 + i * 9}
                      y={17 - half}
                      width="2.8"
                      height={half * 2}
                      rx="1.4"
                      fill={i === 4 ? accentHex : barHex}
                    />
                  );
                })}
              </svg>
            )}

            {activeStyle === "dot_matrix" && (
              <svg width="177" height="51" viewBox="0 0 118 34" aria-label="Micro LED Dot Matrix HUD preview">
                <rect
                  x="1"
                  y="1"
                  width="116"
                  height="32"
                  rx="16"
                  fill={hudBgHex}
                  stroke={hudBorderHex}
                  strokeWidth="1"
                />
                <circle cx="16" cy="17" r="3.5" fill={accentHex} />
                {BAR_INDICES.map((col) => {
                  const norm = getBarNorm(col);
                  const lit = norm < 0.36 ? 1 : norm < 0.68 ? 2 : 3;
                  return [0, 1, 2].map((row) => {
                    const rowRank = 3 - row;
                    const isLit = rowRank <= lit;
                    return (
                      <circle
                        key={`${col}-${row}`}
                        cx={32.7 + col * 8.8}
                        cy={10.5 + row * 6.6}
                        r="1.7"
                        fill={isLit ? (row === 0 ? accentHex : barHex) : hudBorderHex}
                        fillOpacity={isLit ? 1 : 0.6}
                      />
                    );
                  });
                })}
              </svg>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-500 dark:text-[#9BA1A6]">
          <span>Selectable Positions: Bottom-Center · Top-Center · Near Cursor</span>
          <span>Switchable from Settings or Windows Tray</span>
        </div>
      </div>
    </div>
  );
}
