import { useMemo, useState, useEffect } from "react";
import JSZip from "jszip";
import { Check, Copy, Download, FileCode2, Monitor, Moon, Sun } from "lucide-react";

import heroWorkstationImg from "./assets/images/hero_windows_dictation_1795822943905.jpg";
import mainWindowImg from "./assets/images/tomflow_desktop_ui_1795631365801.jpg";
import hudSheetImg from "./assets/images/ui_hud_styles_sheet_1795822945695.jpg";
import hudDesktopImg from "./assets/images/tomflow_floating_hud_1795631368352.jpg";
import { HudStylePreview } from "./components/HudStylePreview";

interface BundleFile {
  name: string;
  content: string;
  sizeBytes: number;
  lines: number;
}

const RAW_WINDOWS_BUNDLE = import.meta.glob("/tomflow_windows/*", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

const FILE_ORDER = [
  "README.md",
  "build_exe.bat",
  "run_app.bat",
  "requirements.txt",
  "main.py",
  "main_window.py",
  "hud_widget.py",
  "hotkey_engine.py",
  "audio_engine.py",
  "gemini_engine.py",
  "config_store.py",
  "make_icon.py",
];

const CAPABILITIES = [
  {
    index: "01",
    span: "lg:col-span-2",
    title: "Bangla, Banglish & Smart Auto-Polish",
    meta: "Ctrl + Space · Hold or Toggle",
    detail:
      "Speak natural Bangladeshi Bangla or mixed Banglish in Messenger, Chrome, Docs, or Word. Smart Auto-Polish removes repeated phrases, stutters, and fillers (হুঁ, হ্যাঁ, ও, তারপরে), applies natural দাঁড়ি-কমা punctuation, and formats digits in Bengali (১২৩) or English (123).",
  },
  {
    index: "02",
    span: "lg:col-span-1",
    title: "Bangla to Polished English",
    meta: "Ctrl + Alt + Space",
    detail:
      "Speak conversational Bangla and paste fluent, natural English at your cursor—cleaning repetitions and self-corrections before translation.",
  },
  {
    index: "03",
    span: "lg:col-span-2",
    title: "Multi-API Profiles & Ordered Fallback Chain",
    meta: "Gemini + Custom OpenAI Gateways",
    detail:
      "Save Official Google Gemini alongside any OpenAI-compatible provider (OpenRouter, Newmesh, Groq) using custom Endpoint URL + Secret Key. TomFlow auto-scans available models for 1-click selection, lets you reorder profile priority, and cascades automatically from primary to backup #2, #3, and beyond if a rate limit or timeout hits.",
  },
  {
    index: "04",
    span: "lg:col-span-1",
    title: "Compressed MP3 Fast Pipeline",
    meta: "~84% Smaller Upload",
    detail:
      "Compacts long pauses and encodes speech in RAM to 40 kbps mono MP3 with pre-warmed persistent connections for rapid responses.",
  },
  {
    index: "05",
    span: "lg:col-span-1",
    title: "5 Floating HUD Styles & Tray Control",
    meta: "Esc to Cancel · WS_EX_NOACTIVATE",
    detail:
      "Pick Capsule Wave, Glowing Orb, Fluid Ribbon, Mirrored Equalizer, or Dot Matrix—positioned Bottom-Center, Top-Center, or Near Cursor without stealing window focus.",
  },
  {
    index: "06",
    span: "lg:col-span-2",
    title: "Zero Voice History & Windows DPAPI Security",
    meta: "Local RAM Only · Open Source MIT",
    detail:
      "No audio files, transcripts, or history database are ever written to disk. API keys are encrypted locally using Windows CryptProtectData (DPAPI), custom accent vocabulary stays in local JSON, and your previous clipboard text is restored right after pasting.",
  },
];

const GALLERY_ITEMS = [
  {
    key: "desktop",
    src: mainWindowImg,
    alt: "TomFlow Windows Main Control Window with Dictation, Hotkeys, Dictionary, and Settings views",
    title: "Main Control Window",
    meta: "Obsidian & Light · Zero History",
    caption:
      "Four focused desktop views (Dictation, Hotkeys, Dictionary, Settings) styled with Fusion dark/light palettes, Win32 dark titlebar integration, and responsive DPI scaling.",
  },
  {
    key: "hud-sheet",
    src: hudSheetImg,
    alt: "Five selectable voice-reactive floating HUD styles in TomFlow",
    title: "5 Selectable Floating HUD Styles",
    meta: "60 FPS Voice-Reactive · Text-Free",
    caption:
      "Switch between Minimal Capsule Wave, Compact Glowing Orb, Fluid Ribbon Waveform, Mirrored Center Equalizer, and Micro LED Dot Matrix directly from Settings or System Tray.",
  },
  {
    key: "hud-overlay",
    src: hudDesktopImg,
    alt: "TomFlow compact floating wave HUD positioned cleanly above Windows taskbar",
    title: "Non-Intrusive Desktop Overlay",
    meta: "Win32 WS_EX_NOACTIVATE",
    caption:
      "Renders cleanly above your active browser, chat window, or editor without taking keyboard focus away from your cursor.",
  },
  {
    key: "workflow",
    src: heroWorkstationImg,
    alt: "Bangla and Banglish push-to-talk dictation workflow inside a Windows messaging app",
    title: "Direct Cursor Unicode Paste",
    meta: "Clipboard-Safe Ctrl+V",
    caption:
      "Pastes clean Bengali Unicode and mixed Banglish right where your cursor sits, then restores whatever you previously copied.",
  },
];

const BUILD_STEPS = [
  {
    step: "01",
    title: "Download & Extract TomFlow-Windows.zip",
    body: "Click Download Windows ZIP to generate the full Windows source package directly in your browser and extract it to any folder on Windows 10 or 11.",
  },
  {
    step: "02",
    title: "Install Python 3.10+ & Run build_exe.bat",
    body: "Ensure Python 3.10+ is installed with Add Python to PATH checked, then double-click build_exe.bat to compile a standalone dist\\TomFlow.exe.",
  },
  {
    step: "03",
    title: "Add Gemini or Custom API & Dictate",
    body: "Open Settings inside TomFlow, add Google Gemini or a custom Endpoint URL + Secret Key, click Save & Scan Models, choose your HUD style, and speak anywhere.",
  },
];

function BangladeshFlag({ className = "h-3.5 w-5" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 20 12"
      role="img"
      aria-label="Flag of Bangladesh"
      className={`${className} shrink-0 rounded-[2px] border border-black/15 dark:border-white/15`}
    >
      <rect width="20" height="12" fill="#006A4E" />
      <circle cx="9" cy="6" r="3.8" fill="#F42A41" />
    </svg>
  );
}

function buildBundleList(): BundleFile[] {
  const items: BundleFile[] = [];
  const encoder = new TextEncoder();

  for (const [fullPath, content] of Object.entries(RAW_WINDOWS_BUNDLE)) {
    const name = fullPath.split("/").pop() || fullPath;
    items.push({
      name,
      content,
      sizeBytes: encoder.encode(content).length,
      lines: content.split(/\r?\n/).length,
    });
  }

  items.sort((a, b) => {
    const ia = FILE_ORDER.indexOf(a.name);
    const ib = FILE_ORDER.indexOf(b.name);
    if (ia !== -1 && ib !== -1) return ia - ib;
    if (ia !== -1) return -1;
    if (ib !== -1) return 1;
    return a.name.localeCompare(b.name);
  });

  return items;
}

export default function App() {
  const files = useMemo(() => buildBundleList(), []);
  const [selectedName, setSelectedName] = useState<string>(
    () => files.find((f) => f.name === "build_exe.bat")?.name ?? files[0]?.name ?? ""
  );
  const [downloadingZip, setDownloadingZip] = useState<boolean>(false);
  const [error, setError] = useState<string>("");
  const [copiedFile, setCopiedFile] = useState<string>("");
  const [isDark, setIsDark] = useState<boolean>(true);
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});

  useEffect(() => {
    const root = document.documentElement;
    if (isDark) {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
  }, [isDark]);

  const activeFile = useMemo(
    () => files.find((f) => f.name === selectedName) ?? files[0] ?? null,
    [files, selectedName]
  );

  const totalBytes = useMemo(
    () => files.reduce((acc, f) => acc + f.sizeBytes, 0),
    [files]
  );

  const handleDownloadZip = async () => {
    if (!files.length || downloadingZip) return;
    try {
      setDownloadingZip(true);
      setError("");
      const zip = new JSZip();
      const folder = zip.folder("TomFlow-Windows");
      if (!folder) {
        throw new Error("Could not initialize ZIP archive.");
      }
      for (const file of files) {
        const normalized = file.name.endsWith(".bat")
          ? file.content.replace(/\r?\n/g, "\r\n")
          : file.content;
        folder.file(file.name, normalized);
      }
      const blob = await zip.generateAsync({
        type: "blob",
        compression: "DEFLATE",
        compressionOptions: { level: 6 },
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "TomFlow-Windows.zip";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate Windows ZIP package.");
    } finally {
      setDownloadingZip(false);
    }
  };

  const handleCopyCode = async (file: BundleFile) => {
    try {
      await navigator.clipboard.writeText(file.content);
      setCopiedFile(file.name);
      window.setTimeout(() => setCopiedFile(""), 1800);
    } catch {
      setError("Clipboard permission unavailable in this browser context.");
    }
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] dark:bg-[#111317] text-[#0F172A] dark:text-[#F4F4F6] transition-colors duration-150">
      {/* Top Bar Contract: 3 clean zones separated by gap-8 */}
      <header className="sticky top-0 z-30 border-b border-slate-200 dark:border-[#272B35] bg-[#F8FAFC]/95 dark:bg-[#111317]/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-[1200px] items-center justify-between gap-8 px-6 py-3.5">
          <a
            href="#overview"
            className="font-display text-lg font-bold tracking-tight text-slate-900 dark:text-[#F4F4F6] whitespace-nowrap shrink-0"
          >
            TomFlow
          </a>

          <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-slate-600 dark:text-[#9BA1A6]">
            <a
              href="#features"
              className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors whitespace-nowrap shrink-0"
            >
              Features
            </a>
            <a
              href="#hud-styles"
              className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors whitespace-nowrap shrink-0"
            >
              HUD Styles
            </a>
            <a
              href="#interface"
              className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors whitespace-nowrap shrink-0"
            >
              Interface
            </a>
            <a
              href="#build-guide"
              className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors whitespace-nowrap shrink-0"
            >
              Build EXE
            </a>
            <a
              href="#source-inspector"
              className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors whitespace-nowrap shrink-0"
            >
              Source
            </a>
          </nav>

          <div className="flex items-center shrink-0">
            <button
              type="button"
              onClick={handleDownloadZip}
              disabled={downloadingZip}
              className="inline-flex items-center gap-2 rounded-lg bg-[#E5484D] hover:bg-[#DC3E42] disabled:opacity-60 px-4 py-2 text-xs font-semibold text-white transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{downloadingZip ? "Packaging..." : "Download ZIP"}</span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1200px] px-6 py-12 space-y-20">
        {/* 1. Asymmetric Hero Split */}
        <section id="overview" className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-stretch">
          <div className="lg:col-span-6 flex flex-col justify-between gap-6 py-2">
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5 text-xs text-slate-500 dark:text-[#9BA1A6]">
                <span className="inline-flex items-center gap-1.5 font-medium text-slate-700 dark:text-[#F4F4F6]">
                  <BangladeshFlag />
                  <span>A Bangladeshi Product</span>
                </span>
                <span aria-hidden="true">·</span>
                <span>Windows 10 &amp; 11</span>
                <span aria-hidden="true">·</span>
                <span>MIT Open Source</span>
                <span aria-hidden="true">·</span>
                <span>Zero Voice History</span>
              </div>

              <h1 className="font-display text-[clamp(2.1rem,3.6vw,3.15rem)] leading-[1.12] font-bold tracking-tight text-balance">
                Bangla &amp; Banglish Push-to-Talk for Windows
              </h1>

              <p className="text-[15px] leading-relaxed text-slate-600 dark:text-[#9BA1A6] max-w-xl">
                Speak natural Bangladeshi Bangla or mixed Banglish in any Windows app with{" "}
                <code className="text-xs px-1.5 py-0.5 rounded bg-slate-100 dark:bg-[#181B21] border border-slate-200 dark:border-[#272B35]">
                  Ctrl+Space
                </code>
                , or translate directly into polished English with{" "}
                <code className="text-xs px-1.5 py-0.5 rounded bg-slate-100 dark:bg-[#181B21] border border-slate-200 dark:border-[#272B35]">
                  Ctrl+Alt+Space
                </code>
                . Built with automatic stutter cleanup, ordered multi-API fallback, compressed MP3 transport, and five selectable floating HUD styles.
              </p>
            </div>

            <div className="space-y-5">
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={handleDownloadZip}
                  disabled={downloadingZip}
                  className="inline-flex items-center gap-2 rounded-lg bg-[#E5484D] hover:bg-[#DC3E42] disabled:opacity-60 px-5 py-2.5 text-sm font-semibold text-white transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  <Download className="h-4 w-4" />
                  <span>{downloadingZip ? "Preparing ZIP..." : "Download TomFlow-Windows.zip"}</span>
                </button>

                <button
                  type="button"
                  onClick={() => setIsDark((d) => !d)}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-200 dark:border-[#272B35] bg-white dark:bg-[#181B21] px-4 py-2.5 text-xs font-medium text-slate-700 dark:text-[#F4F4F6] hover:bg-slate-100 dark:hover:bg-[#20242C] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  {isDark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
                  <span>{isDark ? "Light Theme" : "Obsidian Theme"}</span>
                </button>
              </div>

              <div className="grid grid-cols-3 gap-4 border-t border-slate-200 dark:border-[#272B35] pt-4 text-xs">
                <div>
                  <div className="font-mono font-semibold text-sm text-slate-900 dark:text-[#F4F4F6] tabular-nums">
                    5 Styles
                  </div>
                  <div className="text-slate-500 dark:text-[#9BA1A6] mt-0.5">Floating Voice HUD</div>
                </div>
                <div>
                  <div className="font-mono font-semibold text-sm text-slate-900 dark:text-[#F4F4F6] tabular-nums">
                    Multi-API
                  </div>
                  <div className="text-slate-500 dark:text-[#9BA1A6] mt-0.5">Ordered Backup Chain</div>
                </div>
                <div>
                  <div className="font-mono font-semibold text-sm text-slate-900 dark:text-[#F4F4F6] tabular-nums">
                    0 KB Saved
                  </div>
                  <div className="text-slate-500 dark:text-[#9BA1A6] mt-0.5">In-Memory Audio Only</div>
                </div>
              </div>

              <div className="border-t border-slate-200 dark:border-[#272B35] pt-3.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 dark:text-[#9BA1A6]">
                <span>
                  Made by{" "}
                  <strong className="font-medium text-slate-900 dark:text-[#F4F4F6]">
                    Md. Hassanul Hossain Tomal
                  </strong>
                </span>
                <span className="inline-flex items-center gap-1.5 text-slate-500 dark:text-[#9BA1A6]">
                  <BangladeshFlag />
                  <span>Built in Bangladesh</span>
                </span>
              </div>
            </div>
          </div>

          <div className="lg:col-span-6 rounded-xl border border-slate-200 dark:border-[#272B35] bg-white dark:bg-[#181B21] overflow-hidden flex flex-col">
            <div className="h-full min-h-[260px] w-full bg-slate-100 dark:bg-[#14171D]">
              {!brokenImages.hero ? (
                <img
                  src={heroWorkstationImg}
                  alt="TomFlow running on a Windows 11 laptop with Bengali Unicode dictation and floating wave HUD"
                  referrerPolicy="no-referrer"
                  onError={() => setBrokenImages((prev) => ({ ...prev, hero: true }))}
                  className="h-full w-full object-cover"
                />
              ) : (
                <div className="h-full w-full flex flex-col items-center justify-center gap-2 p-8 text-slate-500 dark:text-[#9BA1A6]">
                  <Monitor className="h-8 w-8" />
                  <span className="text-xs">TomFlow Windows Desktop Dictation</span>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* 2. Asymmetric Capabilities Bento Grid */}
        <section id="features" className="space-y-6">
          <div className="max-w-2xl space-y-1.5">
            <h2 className="font-display text-2xl font-semibold tracking-tight">
              Built for Fast Everyday Bangla Typing
            </h2>
            <p className="text-sm text-slate-600 dark:text-[#9BA1A6]">
              Every capability inside TomFlow runs locally on Windows using your own API keys and zero disk recording logs.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-px bg-slate-200 dark:bg-[#272B35] border border-slate-200 dark:border-[#272B35] rounded-xl overflow-hidden">
            {CAPABILITIES.map((cap) => (
              <article
                key={cap.index}
                className={`${cap.span} bg-white dark:bg-[#181B21] p-6 flex flex-col justify-between gap-4`}
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-4 text-xs text-slate-500 dark:text-[#9BA1A6]">
                    <span className="font-mono tabular-nums">{cap.meta}</span>
                  </div>
                  <h3 className="font-display text-base font-semibold text-slate-900 dark:text-[#F4F4F6]">
                    {cap.index}. {cap.title}
                  </h3>
                  <p className="text-[13px] leading-relaxed text-slate-600 dark:text-[#9BA1A6]">
                    {cap.detail}
                  </p>
                </div>
              </article>
            ))}
          </div>
        </section>

        {/* 3. Interactive Floating HUD Styles Studio */}
        <section id="hud-styles" className="space-y-6">
          <div className="max-w-2xl space-y-1.5">
            <h2 className="font-display text-2xl font-semibold tracking-tight">
              Five Selectable Floating Voice-Reactive HUD Styles
            </h2>
            <p className="text-sm text-slate-600 dark:text-[#9BA1A6]">
              Pick the overlay style that fits your desktop workflow. Preview each style and state live below before selecting it inside TomFlow Settings or the Windows System Tray.
            </p>
          </div>

          <HudStylePreview isDark={isDark} />
        </section>

        {/* 4. Main Control Window & Software Interface Gallery */}
        <section id="interface" className="space-y-6">
          <div className="max-w-2xl space-y-1.5">
            <h2 className="font-display text-2xl font-semibold tracking-tight">
              Main Control Window &amp; Desktop Interface
            </h2>
            <p className="text-sm text-slate-600 dark:text-[#9BA1A6]">
              Designed with PySide6 Fusion dark and light themes, crisp Bengali typography, responsive window scaling, and instant hotkey capture.
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
            {GALLERY_ITEMS.map((item) => (
              <div
                key={item.key}
                className="rounded-xl border border-slate-200 dark:border-[#272B35] bg-white dark:bg-[#181B21] overflow-hidden flex flex-col"
              >
                <div className="aspect-video w-full bg-slate-100 dark:bg-[#111317] overflow-hidden">
                  {!brokenImages[item.key] ? (
                    <img
                      src={item.src}
                      alt={item.alt}
                      referrerPolicy="no-referrer"
                      onError={() =>
                        setBrokenImages((prev) => ({ ...prev, [item.key]: true }))
                      }
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="h-full w-full flex flex-col items-center justify-center gap-2 text-slate-500 dark:text-[#9BA1A6]">
                      <Monitor className="h-8 w-8" />
                      <span className="text-xs">{item.title}</span>
                    </div>
                  )}
                </div>
                <div className="p-5 border-t border-slate-200 dark:border-[#272B35] space-y-1.5 flex-1">
                  <div className="flex items-center justify-between gap-4">
                    <h3 className="font-display text-sm font-semibold text-slate-900 dark:text-[#F4F4F6]">
                      {item.title}
                    </h3>
                    <span className="text-xs text-slate-500 dark:text-[#9BA1A6] whitespace-nowrap shrink-0">
                      {item.meta}
                    </span>
                  </div>
                  <p className="text-[13px] leading-relaxed text-slate-600 dark:text-[#9BA1A6]">
                    {item.caption}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* 5. Compile EXE & GitHub Pages Open-Source Guide */}
        <section id="build-guide" className="space-y-6">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="space-y-1.5 max-w-2xl">
              <h2 className="font-display text-2xl font-semibold tracking-tight">
                Compile TomFlow.exe &amp; Publish on GitHub
              </h2>
              <p className="text-sm text-slate-600 dark:text-[#9BA1A6]">
                Every source file is open source under the MIT License. Build your Windows executable in three steps or host this static site directly on GitHub Pages.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {BUILD_STEPS.map((item) => (
              <div
                key={item.step}
                className="rounded-xl border border-slate-200 dark:border-[#272B35] bg-white dark:bg-[#181B21] p-5 space-y-2"
              >
                <div className="font-mono text-xs text-[#E5484D] font-semibold tabular-nums">
                  Step {item.step}
                </div>
                <h3 className="font-display text-sm font-semibold">{item.title}</h3>
                <p className="text-[13px] leading-relaxed text-slate-600 dark:text-[#9BA1A6]">
                  {item.body}
                </p>
              </div>
            ))}
          </div>

          <div className="rounded-xl border border-slate-200 dark:border-[#272B35] bg-white dark:bg-[#181B21] p-6 flex flex-col md:flex-row md:items-center justify-between gap-6">
            <div className="space-y-1 max-w-2xl">
              <h3 className="font-display text-sm font-semibold text-slate-900 dark:text-[#F4F4F6]">
                GitHub Pages Static Deployment Ready
              </h3>
              <p className="text-[13px] leading-relaxed text-slate-600 dark:text-[#9BA1A6]">
                Push this repository to GitHub on the{" "}
                <code className="text-xs px-1.5 py-0.5 rounded bg-slate-100 dark:bg-[#111317] border border-slate-200 dark:border-[#272B35]">
                  main
                </code>{" "}
                branch and select either{" "}
                <code className="text-xs px-1.5 py-0.5 rounded bg-slate-100 dark:bg-[#111317] border border-slate-200 dark:border-[#272B35]">
                  /docs
                </code>{" "}
                or GitHub Actions in Pages settings. The source inspector and ZIP downloader run 100% client-side with zero backend server required.
              </p>
            </div>

            <button
              type="button"
              onClick={handleDownloadZip}
              disabled={downloadingZip}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 dark:border-[#272B35] bg-slate-50 dark:bg-[#111317] hover:bg-slate-100 dark:hover:bg-[#20242C] px-4 py-2.5 text-xs font-semibold text-slate-900 dark:text-[#F4F4F6] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{downloadingZip ? "Packaging..." : "Download Source ZIP"}</span>
            </button>
          </div>
        </section>

        {/* 6. Open-Source Windows Code Inspector */}
        <section id="source-inspector" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="font-display text-xl font-semibold">
                Windows Package Source Files
              </h2>
              <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-[#9BA1A6] mt-0.5 tabular-nums">
                <span>{files.length} files</span>
                <span aria-hidden="true">·</span>
                <span>{(totalBytes / 1024).toFixed(1)} KB total</span>
                <span aria-hidden="true">·</span>
                <span>Bundled inside TomFlow-Windows.zip</span>
              </div>
            </div>
          </div>

          {error && (
            <div className="rounded-lg border border-red-300 dark:border-red-900/60 bg-red-50 dark:bg-red-950/30 px-4 py-3 text-sm text-red-700 dark:text-red-300">
              {error}
            </div>
          )}

          <div className="rounded-xl border border-slate-200 dark:border-[#272B35] bg-white dark:bg-[#181B21] overflow-hidden grid grid-cols-1 lg:grid-cols-[260px_1fr]">
            <aside className="border-b lg:border-b-0 lg:border-r border-slate-200 dark:border-[#272B35] bg-slate-50 dark:bg-[#15181E] p-3 space-y-1">
              {files.map((file) => {
                const isActive = activeFile?.name === file.name;
                return (
                  <button
                    key={file.name}
                    type="button"
                    onClick={() => setSelectedName(file.name)}
                    className={`w-full flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-xs transition-colors cursor-pointer ${
                      isActive
                        ? "bg-white dark:bg-[#222630] border border-slate-200 dark:border-[#272B35] text-slate-900 dark:text-[#F4F4F6] font-semibold"
                        : "border border-transparent text-slate-600 dark:text-[#9BA1A6] hover:bg-slate-100 dark:hover:bg-[#1F232B]"
                    }`}
                  >
                    <span className="inline-flex items-center gap-2 truncate">
                      <FileCode2 className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate font-mono">{file.name}</span>
                    </span>
                    <span className="font-mono text-[11px] opacity-70 tabular-nums shrink-0">
                      {file.lines}L
                    </span>
                  </button>
                );
              })}
            </aside>

            <div className="flex flex-col min-w-0">
              {activeFile ? (
                <>
                  <div className="flex items-center justify-between gap-4 border-b border-slate-200 dark:border-[#272B35] px-4 py-3">
                    <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-[#9BA1A6] min-w-0">
                      <span className="font-mono font-semibold text-slate-900 dark:text-[#F4F4F6] truncate">
                        tomflow_windows/{activeFile.name}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span className="font-mono tabular-nums whitespace-nowrap">
                        {activeFile.lines} lines
                      </span>
                      <span aria-hidden="true">·</span>
                      <span className="font-mono tabular-nums whitespace-nowrap">
                        {(activeFile.sizeBytes / 1024).toFixed(1)} KB
                      </span>
                    </div>

                    <button
                      type="button"
                      onClick={() => handleCopyCode(activeFile)}
                      className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 dark:border-[#272B35] bg-slate-50 dark:bg-[#111317] px-3 py-1.5 text-xs font-medium hover:bg-slate-100 dark:hover:bg-[#20242C] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      {copiedFile === activeFile.name ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-[#30A46C]" />
                          <span>Copied</span>
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" />
                          <span>Copy</span>
                        </>
                      )}
                    </button>
                  </div>

                  <pre className="p-4 overflow-x-auto max-h-[520px] text-xs leading-relaxed font-mono text-slate-800 dark:text-slate-200 bg-slate-50/60 dark:bg-[#111317]">
                    <code>{activeFile.content}</code>
                  </pre>
                </>
              ) : (
                <div className="p-10 text-center text-sm text-slate-500 dark:text-[#9BA1A6]">
                  No package files available.
                </div>
              )}
            </div>
          </div>
        </section>
      </main>

      {/* Quiet Footer */}
      <footer className="border-t border-slate-200 dark:border-[#272B35] mt-16">
        <div className="mx-auto max-w-[1200px] px-6 py-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 text-xs text-slate-500 dark:text-[#9BA1A6]">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <span className="font-display font-semibold text-slate-900 dark:text-[#F4F4F6]">
              TomFlow
            </span>
            <span aria-hidden="true">·</span>
            <span className="inline-flex items-center gap-1.5 font-medium text-slate-700 dark:text-[#F4F4F6]">
              <BangladeshFlag />
              <span>A Bangladeshi Product</span>
            </span>
            <span aria-hidden="true">·</span>
            <span>Made by Md. Hassanul Hossain Tomal</span>
            <span aria-hidden="true">·</span>
            <span>MIT Open Source</span>
          </div>

          <div className="flex flex-wrap items-center gap-5">
            <a href="#features" className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors">
              Features
            </a>
            <a href="#hud-styles" className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors">
              HUD Styles
            </a>
            <a href="#interface" className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors">
              Interface
            </a>
            <a href="#build-guide" className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors">
              Build EXE
            </a>
            <a href="#source-inspector" className="hover:text-slate-900 dark:hover:text-[#F4F4F6] transition-colors">
              Source
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
