const HUD_STYLES = [
  {
    id: "capsule_wave",
    name: "Capsule Wave",
    size: "116 × 32 px",
    desc: "Minimal dark capsule with 9 reactive voice bars.",
  },
  {
    id: "orb_pulse",
    name: "Glowing Orb",
    size: "48 × 48 px",
    desc: "Compact acoustic orb with concentric voice halo.",
  },
  {
    id: "line_spectrum",
    name: "Line Spectrum",
    size: "136 × 30 px",
    desc: "Dual-phase fluid sine ribbon across dark glass.",
  },
  {
    id: "dual_mirror",
    name: "Mirrored Bars",
    size: "124 × 34 px",
    desc: "Symmetric center-axis studio equalizer.",
  },
  {
    id: "dot_matrix",
    name: "LED Matrix",
    size: "118 × 34 px",
    desc: "Discrete 9×3 precision meter with peak columns.",
  },
];

const STATE_MODES = [
  {
    id: "bangla",
    label: "Bangla",
    caption: "Voice-reactive listening · Ctrl+Space",
    sample: "আমি এখন অফিসে যাচ্ছি, পৌঁছে তোমাকে কল দিচ্ছি।",
    color: "#E5484D",
  },
  {
    id: "english",
    label: "English",
    caption: "Bangla → English mode · Ctrl+Alt+Space",
    sample: "I am heading to the office now and will call you once I arrive.",
    color: "#30A46C",
  },
  {
    id: "processing",
    label: "Processing",
    caption: "Smart Auto-Polish & stutter cleanup",
    sample: "Cleaning repetitions and applying natural punctuation...",
    color: "#3B82F6",
  },
  {
    id: "error",
    label: "Error",
    caption: "Fallback trigger · cascading to next API",
    sample: "Primary API quota reached — switching automatically to Backup #2.",
    color: "#F59E0B",
  },
];

let activeStyle = "capsule_wave";
let activeState = "bangla";
let selectedFile = "build_exe.bat";
let isDownloading = false;
let animTick = 0;

function getFiles() {
  return Array.isArray(window.TOMFLOW_WINDOWS_FILES) ? window.TOMFLOW_WINDOWS_FILES : [];
}

function getCurrentStateObj() {
  return STATE_MODES.find((s) => s.id === activeState) || STATE_MODES[0];
}

function getCurrentStyleObj() {
  return HUD_STYLES.find((s) => s.id === activeStyle) || HUD_STYLES[0];
}

function getAccentColor() {
  return getCurrentStateObj().color;
}

function computeEnergy(i, total, t) {
  const center = 1 - (Math.abs(i - (total - 1) / 2) / (total / 2)) * 0.42;
  if (activeState === "processing") {
    return 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(t * 4.2 - i * 0.65));
  }
  if (activeState === "error") {
    return 0.22 + 0.28 * (0.5 + 0.5 * Math.sin(t * 9.0 + i));
  }
  return (
    (0.28 +
      0.46 * (0.5 + 0.5 * Math.sin(t * 3.1 + i * 0.72)) +
      0.22 * (0.5 + 0.5 * Math.cos(t * 5.2 - i * 1.05))) *
    center
  );
}

function renderHudControls() {
  const styleListEl = document.getElementById("hud-style-list");
  const stateBtnsEl = document.getElementById("hud-state-btns");
  if (!styleListEl || !stateBtnsEl) return;

  styleListEl.innerHTML = HUD_STYLES.map((style) => {
    const active = style.id === activeStyle;
    return `
      <button type="button" class="hud-style-btn ${active ? "is-active" : ""}" data-hud-style="${style.id}">
        <div>
          <div class="hud-style-name">${style.name}</div>
          <div class="hud-style-desc">${style.desc}</div>
        </div>
        <span class="hud-style-size font-mono tabular-nums">${style.size}</span>
      </button>
    `;
  }).join("");

  stateBtnsEl.innerHTML = STATE_MODES.map((st) => {
    const active = st.id === activeState;
    return `<button type="button" class="state-btn ${active ? "is-active" : ""}" data-hud-state="${st.id}">${st.label}</button>`;
  }).join("");

  const stateObj = getCurrentStyleObj();
  const modeObj = getCurrentStateObj();
  const stageMeta = document.getElementById("hud-stage-meta");
  const stageCaption = document.getElementById("hud-stage-caption");
  const sampleText = document.getElementById("hud-sample-text");
  if (stageMeta) stageMeta.textContent = `${stateObj.name} · ${stateObj.size}`;
  if (stageCaption) stageCaption.textContent = modeObj.caption;
  if (sampleText) sampleText.textContent = modeObj.sample;
}

function buildHudStageMarkup() {
  const stage = document.getElementById("hud-widget-host");
  if (!stage) return;

  const accent = getAccentColor();

  if (activeStyle === "capsule_wave") {
    stage.className = "hud-widget capsule_wave";
    stage.style.borderColor = `${accent}66`;
    stage.innerHTML = Array.from({ length: 9 })
      .map((_, i) => `<span class="hud-bar" data-bar="${i}" style="height:10px;background:${accent}"></span>`)
      .join("");
  } else if (activeStyle === "orb_pulse") {
    stage.className = "hud-widget orb_pulse";
    stage.style.borderColor = `${accent}66`;
    stage.innerHTML = `
      <span id="hud-orb-halo" class="hud-orb-halo" style="width:44px;height:44px;background:${accent}2E"></span>
      <span id="hud-orb-core" class="hud-orb-core" style="background:${accent}"></span>
    `;
  } else if (activeStyle === "line_spectrum") {
    stage.className = "hud-widget line_spectrum";
    stage.style.borderColor = `${accent}66`;
    stage.innerHTML = `
      <svg viewBox="0 0 164 36" width="164" height="36" aria-hidden="true">
        <path id="hud-wave-sec" fill="none" stroke="${accent}" stroke-opacity="0.35" stroke-width="1.4" stroke-linecap="round"></path>
        <path id="hud-wave-main" fill="none" stroke="${accent}" stroke-width="2.2" stroke-linecap="round"></path>
      </svg>
    `;
  } else if (activeStyle === "dual_mirror") {
    stage.className = "hud-widget dual_mirror";
    stage.style.borderColor = `${accent}66`;
    stage.innerHTML =
      `<span class="hud-mirror-axis"></span>` +
      Array.from({ length: 11 })
        .map((_, i) => `<span class="hud-mirror-bar" data-mbar="${i}" style="height:8px;background:${accent}"></span>`)
        .join("");
  } else {
    stage.className = "hud-widget dot_matrix";
    stage.style.borderColor = `${accent}66`;
    stage.innerHTML = Array.from({ length: 9 })
      .map(
        (_, col) =>
          `<div class="hud-led-col">${[2, 1, 0]
            .map((row) => `<span class="hud-led-dot" data-led="${col}-${row}"></span>`)
            .join("")}</div>`
      )
      .join("");
  }
}

function animateHudFrame() {
  animTick += 0.045;
  const accent = getAccentColor();

  if (activeStyle === "capsule_wave") {
    const bars = document.querySelectorAll("[data-bar]");
    bars.forEach((bar, i) => {
      const h = Math.round(5 + computeEnergy(i, 9, animTick) * 20);
      bar.style.height = `${h}px`;
    });
  } else if (activeStyle === "orb_pulse") {
    const halo = document.getElementById("hud-orb-halo");
    const core = document.getElementById("hud-orb-core");
    const e = computeEnergy(2, 5, animTick);
    if (halo) {
      const size = Math.round(32 + e * 28);
      halo.style.width = `${size}px`;
      halo.style.height = `${size}px`;
    }
    if (core) {
      const csize = Math.round(16 + e * 10);
      core.style.width = `${csize}px`;
      core.style.height = `${csize}px`;
    }
  } else if (activeStyle === "line_spectrum") {
    const main = document.getElementById("hud-wave-main");
    const sec = document.getElementById("hud-wave-sec");
    if (main && sec) {
      let dMain = "";
      let dSec = "";
      for (let x = 0; x <= 164; x += 6) {
        const norm = x / 164;
        const env = Math.sin(norm * Math.PI);
        const y1 = 18 + Math.sin(norm * 10 + animTick * 3.4) * 10 * env;
        const y2 = 18 + Math.sin(norm * 8 - animTick * 2.5 + 1.2) * 7 * env;
        dMain += `${x === 0 ? "M" : "L"}${x} ${y1.toFixed(1)} `;
        dSec += `${x === 0 ? "M" : "L"}${x} ${y2.toFixed(1)} `;
      }
      main.setAttribute("d", dMain);
      sec.setAttribute("d", dSec);
    }
  } else if (activeStyle === "dual_mirror") {
    const bars = document.querySelectorAll("[data-mbar]");
    bars.forEach((bar, i) => {
      const h = Math.round(4 + computeEnergy(i, 11, animTick) * 24);
      bar.style.height = `${h}px`;
    });
  } else if (activeStyle === "dot_matrix") {
    for (let col = 0; col < 9; col++) {
      const level = computeEnergy(col, 9, animTick);
      const lit = Math.max(1, Math.round(level * 3));
      for (let row = 0; row < 3; row++) {
        const dot = document.querySelector(`[data-led="${col}-${row}"]`);
        if (dot) {
          dot.style.backgroundColor = row < lit ? accent : "#2C313D";
        }
      }
    }
  }

  window.requestAnimationFrame(animateHudFrame);
}

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function renderSourceInspector() {
  const files = getFiles();
  const listEl = document.getElementById("file-list");
  const summaryEl = document.getElementById("bundle-summary");
  const activePathEl = document.getElementById("active-file-path");
  const activeLinesEl = document.getElementById("active-file-lines");
  const activeSizeEl = document.getElementById("active-file-size");
  const codeEl = document.getElementById("source-code-body");

  if (!files.length || !listEl || !codeEl) return;

  const totalBytes = files.reduce((sum, f) => sum + (f.sizeBytes || 0), 0);
  if (summaryEl) {
    summaryEl.textContent = `${files.length} files · ${(totalBytes / 1024).toFixed(1)} KB total · Bundled inside TomFlow-Windows.zip`;
  }

  const current = files.find((f) => f.name === selectedFile) || files[0];
  selectedFile = current.name;

  listEl.innerHTML = files
    .map((file) => {
      const isActive = file.name === current.name;
      return `
        <button type="button" class="file-tab-btn ${isActive ? "is-active" : ""}" data-file-name="${escapeHtml(file.name)}">
          <span class="file-tab-name">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"></path>
              <polyline points="14 2 14 8 20 8"></polyline>
              <path d="m10 13-2 2 2 2"></path>
              <path d="m14 17 2-2-2-2"></path>
            </svg>
            <span class="font-mono">${escapeHtml(file.name)}</span>
          </span>
          <span class="file-tab-lines font-mono tabular-nums">${file.lines}L</span>
        </button>
      `;
    })
    .join("");

  if (activePathEl) activePathEl.textContent = `tomflow_windows/${current.name}`;
  if (activeLinesEl) activeLinesEl.textContent = `${current.lines} lines`;
  if (activeSizeEl) activeSizeEl.textContent = `${(current.sizeBytes / 1024).toFixed(1)} KB`;
  codeEl.textContent = current.content;
}

function showError(msg) {
  const errEl = document.getElementById("bundle-error");
  if (!errEl) return;
  if (!msg) {
    errEl.hidden = true;
    errEl.textContent = "";
  } else {
    errEl.hidden = false;
    errEl.textContent = msg;
  }
}

async function handleDownloadZip() {
  const files = getFiles();
  if (!files.length || isDownloading) return;
  if (typeof window.JSZip !== "function") {
    showError("ZIP packager library is still loading. Please try again in a moment.");
    return;
  }

  const buttons = document.querySelectorAll("[data-download-zip]");
  try {
    isDownloading = true;
    showError("");
    buttons.forEach((btn) => {
      btn.setAttribute("disabled", "true");
      const label = btn.querySelector("[data-zip-label]");
      if (label) label.textContent = "Packaging ZIP...";
    });

    const zip = new window.JSZip();
    const folder = zip.folder("TomFlow-Windows");
    for (const file of files) {
      const content = file.name.endsWith(".bat")
        ? file.content.replace(/\r?\n/g, "\r\n")
        : file.content;
      folder.file(file.name, content);
    }

    const blob = await zip.generateAsync({
      type: "blob",
      compression: "DEFLATE",
      compressionOptions: { level: 6 },
    });

    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "TomFlow-Windows.zip";
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
  } catch (err) {
    showError(err instanceof Error ? err.message : "Failed to build TomFlow-Windows.zip.");
  } finally {
    isDownloading = false;
    buttons.forEach((btn) => {
      btn.removeAttribute("disabled");
      const label = btn.querySelector("[data-zip-label]");
      if (label) label.textContent = btn.getAttribute("data-default-label") || "Download ZIP";
    });
  }
}

function updateThemeButton() {
  const isDark = document.documentElement.classList.contains("dark");
  const label = document.getElementById("theme-toggle-label");
  const sun = document.getElementById("theme-icon-sun");
  const moon = document.getElementById("theme-icon-moon");
  if (label) label.textContent = isDark ? "Light Theme" : "Obsidian Theme";
  if (sun) sun.style.display = isDark ? "inline" : "none";
  if (moon) moon.style.display = isDark ? "none" : "inline";
}

function bindEvents() {
  document.addEventListener("click", async (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;

    const styleBtn = target.closest("[data-hud-style]");
    if (styleBtn) {
      activeStyle = styleBtn.getAttribute("data-hud-style") || "capsule_wave";
      renderHudControls();
      buildHudStageMarkup();
      return;
    }

    const stateBtn = target.closest("[data-hud-state]");
    if (stateBtn) {
      activeState = stateBtn.getAttribute("data-hud-state") || "bangla";
      renderHudControls();
      buildHudStageMarkup();
      return;
    }

    const fileBtn = target.closest("[data-file-name]");
    if (fileBtn) {
      selectedFile = fileBtn.getAttribute("data-file-name") || "build_exe.bat";
      renderSourceInspector();
      return;
    }

    if (target.closest("[data-download-zip]")) {
      await handleDownloadZip();
      return;
    }

    if (target.closest("#theme-toggle-btn")) {
      document.documentElement.classList.toggle("dark");
      updateThemeButton();
      return;
    }

    if (target.closest("#copy-code-btn")) {
      const files = getFiles();
      const current = files.find((f) => f.name === selectedFile) || files[0];
      const label = document.getElementById("copy-code-label");
      if (!current) return;
      try {
        await navigator.clipboard.writeText(current.content);
        if (label) label.textContent = "Copied";
        window.setTimeout(() => {
          if (label) label.textContent = "Copy";
        }, 1600);
      } catch {
        showError("Clipboard permission unavailable in this browser context.");
      }
    }
  });

  document.querySelectorAll("img[data-fallback-img]").forEach((img) => {
    img.addEventListener("error", () => {
      img.style.display = "none";
      const fallback = img.parentElement && img.parentElement.querySelector("[data-img-fallback]");
      if (fallback) fallback.classList.add("is-visible");
    });
  });
}

function init() {
  updateThemeButton();
  renderHudControls();
  buildHudStageMarkup();
  renderSourceInspector();
  bindEvents();
  window.requestAnimationFrame(animateHudFrame);
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
