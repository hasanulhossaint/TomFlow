<div align="center">

<a href="#features">
  <img src="./assets/readme/tomflow-hero.svg" alt="TomFlow — A Bangladeshi Product by Md. Hassanul Hossain Tomal" width="100%" />
</a>

<br /><br />

![A Bangladeshi Product](https://img.shields.io/badge/Origin-A_Bangladeshi_Product-006A4E?style=for-the-badge&labelColor=181B21)
![Creator](https://img.shields.io/badge/Made_by-Md._Hassanul_Hossain_Tomal-E5484D?style=for-the-badge&labelColor=181B21)
![Platform](https://img.shields.io/badge/Windows-10_%26_11-181B21?style=for-the-badge&logo=windows11&logoColor=F4F4F6&labelColor=111317)
![Python](https://img.shields.io/badge/Python-3.10%2B_%7C_PySide6-30A46C?style=for-the-badge&logo=python&logoColor=F4F4F6&labelColor=181B21)
![License](https://img.shields.io/badge/License-MIT_Open_Source-272B35?style=for-the-badge&labelColor=181B21)

<br />

[Features](#features) · [5 HUD Styles](#5-floating-voice-reactive-hud-styles) · [Screenshots](#screenshots--interface) · [How It Was Built](#how-tomflow-is-built) · [Install & Build EXE](#installation--build-exe) · [API Setup](#multi-api--fallback-configuration) · [GitHub Pages](#github-pages-deployment)

</div>

---

## Overview

**TomFlow** is an open-source, privacy-first **Bangla & Banglish Push-to-Talk voice-to-text** desktop application for **Windows 10 and Windows 11**, engineered in Bangladesh by **Md. Hassanul Hossain Tomal**.

Hold or toggle **`Ctrl + Space`** inside any Windows app—Messenger, WhatsApp, Chrome, Microsoft Word, VS Code, or Gmail—speak naturally in Bangladeshi Bangla or mixed Banglish, and TomFlow cleans up stutters/repetitions, adds natural **`দাঁড়ি-কমা`** punctuation, and pastes polished Unicode directly at your cursor while keeping **zero voice history on disk**.

---

<a id="features"></a>
## Core Features

| Capability | Details |
| :--- | :--- |
| **Bangla & Banglish Dictation** | Speak conversational Bangladeshi Bangla or mixed English-Bangla sentences (`Ctrl + Space`). Supports Bengali (`১২৩`) or English (`123`) digit formatting. |
| **Bangla → Polished English** | Dedicated **`Ctrl + Alt + Space`** hotkey translates spoken Bangla directly into clean, natural English at your cursor. |
| **Smart Auto-Polish & Stutter Cleanup** | Automatically strips repeated words, restarts, and filler phrases (`হুঁ`, `হ্যাঁ`, `ও`, `তারপরে তারপরে`) using prompt rules plus Bengali Unicode whitespace regex cleanup. |
| **Multi-API Profiles + Model Scanner** | Save **Google Gemini (Official)** alongside unlimited **OpenAI-compatible providers** (OpenRouter, Newmesh/NewAPI, Groq, custom URLs). Auto-scans `/models` and recommends the best fast model with 1-click selection. |
| **Ordered Auto-Fallback Chain** | Arrange saved APIs with **Move Up / Move Down** priority (`#1 Active → #2 Backup → #3...`). Any error, timeout, or rate limit cascades automatically to the next working API. |
| **Compressed RAM-Only Audio** | Compacts pauses over `500 ms` down to `200 ms` and encodes speech purely in memory to **40 kbps mono MP3** (`~84%` smaller than WAV) with persistent pre-warmed clients. |
| **5 Voice-Reactive HUD Styles** | Text-free `60 FPS` floating overlay (`WS_EX_NOACTIVATE`) that never steals keyboard focus. Switch styles anytime from Settings or the Windows System Tray. |
| **Zero History & Windows DPAPI** | No audio recordings or transcripts are ever saved to disk. API keys are encrypted locally with Windows `CryptProtectData` (DPAPI), and your previous clipboard text is restored right after pasting. |

---

<a id="5-floating-voice-reactive-hud-styles"></a>
## 5 Floating Voice-Reactive HUD Styles

<div align="center">
  <img src="./assets/readme/tomflow-hud-showcase.svg" alt="5 Animated Floating Voice-Reactive HUD Styles" width="100%" />
</div>

| Style | Dimensions | Visual Behavior |
| :--- | :--- | :--- |
| **01. Capsule Wave** | `116 × 32 px` | Minimal dark capsule with 9 smooth crimson vertical voice bars reacting in real time. |
| **02. Glowing Orb** | `48 × 48 px` | Ultra-compact concentric acoustic halo with breathing crimson resonance rings. |
| **03. Line Spectrum** | `136 × 30 px` | Dual-phase fluid sine ribbon responding smoothly to vocal cadence. |
| **04. Mirrored Bars** | `124 × 34 px` | Center-axis symmetrical equalizer bars expanding cleanly above and below the baseline. |
| **05. LED Matrix** | `118 × 34 px` | Tactile precision dot-matrix level meter with peak-hold accent columns. |

> **Tip:** Select **Bottom-Center**, **Top-Center**, or **Near Cursor** positioning inside Settings, click **`Preview`** to test any style live for `2.2s`, or switch styles directly from the Windows System Tray icon.

---

<a id="screenshots--interface"></a>
## Screenshots & Interface

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <img src="./src/assets/images/hero_windows_dictation_1795822943905.jpg" alt="TomFlow Bangla and Banglish Dictation Workflow" width="100%" />
      <br />
      <strong>Direct Cursor Unicode Paste</strong><br />
      <sub>Speak naturally anywhere on Windows and paste clean Bengali or English text without leaving your app.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="./src/assets/images/tomflow_desktop_ui_1795631365801.jpg" alt="TomFlow Main Control Window" width="100%" />
      <br />
      <strong>Main Control Window (Obsidian &amp; Light)</strong><br />
      <sub>Four clean views — Dictation, Hotkeys, Dictionary, and Settings — built in PySide6 with Win32 dark titlebar integration.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="./src/assets/images/ui_hud_styles_sheet_1795822945695.jpg" alt="Five Selectable Floating HUD Styles" width="100%" />
      <br />
      <strong>5 Selectable HUD Styles &amp; Live Preview</strong><br />
      <sub>Pick your favorite voice-reactive HUD in Settings or the System Tray without interrupting active windows.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="./src/assets/images/tomflow_floating_hud_1795631368352.jpg" alt="TomFlow Non-Intrusive Floating Overlay" width="100%" />
      <br />
      <strong>Zero-Focus-Steal Desktop Overlay</strong><br />
      <sub>Renders cleanly above browsers, editors, and chat windows using Win32 <code>WS_EX_NOACTIVATE</code>.</sub>
    </td>
  </tr>
</table>

---

<a id="how-tomflow-is-built"></a>
## How TomFlow Is Built

<div align="center">
  <img src="./assets/readme/tomflow-pipeline.svg" alt="TomFlow End-to-End Architecture Pipeline" width="100%" />
</div>

### Tech Stack & Engineering Breakdown

TomFlow combines native **Win32 hooks**, **zero-disk audio processing**, **DPAPI local encryption**, and a **PySide6 GPU-smooth vector UI**, paired with a **React + Vite + JSZip** static open-source portal:

<details open>
<summary><strong>Desktop Source Architecture (<code>tomflow_windows/</code>)</strong></summary>

| File | Responsibility |
| :--- | :--- |
| `main.py` | Application coordinator, single-instance `QLocalServer` guard, Windows System Tray menu (including live HUD Style switcher), audio/hotkey lifecycle orchestration. |
| `main_window.py` | `PySide6` Fusion Obsidian/Light Control Window (`Dictation`, `Hotkeys`, `Dictionary`, `Settings`), priority profile reordering (`Move Up`/`Move Down`), model scanner UI, live HUD `Preview` trigger. |
| `hud_widget.py` | Custom `QPainter` `60 FPS` frameless always-on-top overlay implementing all 5 selectable HUD styles (`capsule_wave`, `orb_pulse`, `line_spectrum`, `dual_mirror`, `dot_matrix`) with `WS_EX_NOACTIVATE`. |
| `hotkey_engine.py` | Native Win32 `WH_KEYBOARD_LL` global hook for instant `Ctrl+Space`, `Ctrl+Alt+Space`, and `Esc` cancellation in both **Hold** and **Toggle** modes. |
| `audio_engine.py` | `sounddevice` 16 kHz mono capture into RAM, voice RMS metering for the HUD, silence/long-pause compaction, and `lameenc` 40 kbps mono MP3 encoding in memory. |
| `gemini_engine.py` | Persistent client warm-up, ordered Multi-API Fallback Cascade (`get_fallback_candidates()`), custom `/models` scanning + best-model scorer, Smart Auto-Polish prompts, and Bengali Unicode regex cleanup. |
| `config_store.py` | JSON config store with Windows `CryptProtectData` (DPAPI) encrypted API keys, ordered profile priority management, HUD style settings, and custom Banglish dictionary. |
| `make_icon.py` | Programmatically renders crisp multi-resolution `.ico` / tray assets during EXE packaging. |
| `build_exe.bat` | One-click virtual environment + `PySide6`/`lameenc` install + `PyInstaller` single-file `dist\TomFlow.exe` builder. |
| `run_app.bat` | Launches TomFlow directly from Python without compiling an `.exe`. |

</details>

<details>
<summary><strong>Open-Source Landing Page &amp; Static Packager (<code>src/</code> &amp; <code>docs/</code>)</strong></summary>

- **Frontend:** `React 19`, `TypeScript`, `Tailwind CSS v4`, `Lucide Icons`.
- **Interactive HUD Studio:** `src/components/HudStylePreview.tsx` lets visitors test all 5 HUD styles and states (`Bangla`, `English`, `Processing`, `Error`) live in browser.
- **Zero-Backend ZIP Export:** `App.tsx` bundles `tomflow_windows/*` via Vite `import.meta.glob` and generates `TomFlow-Windows.zip` directly client-side using **JSZip** so GitHub Pages works 100% statically.

</details>

---

<a id="installation--build-exe"></a>
## Installation & Build EXE (Windows 10 / 11)

### Prerequisites
- **Windows 10 or Windows 11** (64-bit)
- **Python 3.10+** — Download from [python.org/downloads](https://www.python.org/downloads/) and make sure **"Add Python to PATH"** is checked during setup.

### Option A — Build Standalone `TomFlow.exe` (Recommended)

1. Download **`TomFlow-Windows.zip`** from the live landing page (or clone this repo and open the `tomflow_windows` folder).
2. Extract the ZIP to any permanent folder (e.g., `C:\Tools\TomFlow`).
3. Double-click **`build_exe.bat`**.
   - It automatically creates `.venv`, installs `requirements.txt` (`PySide6`, `sounddevice`, `numpy`, `lameenc`, `google-genai`, `openai`, `pyinstaller`, etc.), generates the app icon, and compiles a single standalone executable.
4. Once finished, run:
   ```text
   tomflow_windows\dist\TomFlow.exe
   ```

### Option B — Run Directly Without Compiling

1. Open `tomflow_windows` and double-click **`run_app.bat`**.
2. First run installs dependencies automatically and launches TomFlow in the system tray.

---

<a id="multi-api--fallback-configuration"></a>
## Multi-API & Fallback Configuration

TomFlow lets you connect both **Google Gemini** and any **OpenAI-compatible endpoint** (such as **Newmesh/NewAPI**, **OpenRouter**, **Groq**, or local proxies):

1. Open TomFlow **Settings → API Providers**.
2. Choose **Google Gemini (Official)** with an AI Studio API key, **OR** click **`+ Add Custom API`** and enter:
   - **Provider Name** (e.g., `Newmesh`, `OpenRouter`)
   - **API Endpoint URL** (e.g., `https://api.example.com/v1`)
   - **Secret Key**
3. Click **`Save & Scan Models`** — TomFlow fetches live models from the provider, recommends the fastest audio/multimodal model, and lets you select any model in 1 click.
4. Add multiple backup APIs and click **`Move Up` / `Move Down`** to set your fallback order (`#1 Active` → `#2 Backup` → `#3...`).
5. Enable **Ordered Auto-Fallback Chain**: if `#1` hits a quota limit, 429 error, or timeout, TomFlow automatically retries `#2`, `#3`, and so on seamlessly.

### Global Hotkeys

| Shortcut | Action |
| :--- | :--- |
| **`Ctrl + Space`** | Dictate Bangla / Banglish & paste at cursor (Hold or Toggle mode) |
| **`Ctrl + Alt + Space`** | Speak Bangla → paste fluent, polished English |
| **`Esc`** | Immediately cancel recording or processing mid-speech |

---

<a id="github-pages-deployment"></a>
## GitHub Pages Deployment

This repository is ready to publish as a static open-source website on **GitHub Pages** with **zero backend**:

1. Push all files (including `docs/` and `.github/workflows/pages.yml`) to your GitHub **`main`** branch.
2. Open your repository **Settings → Pages** and select **either**:
   - **Deploy from a branch** → Branch: **`main`** → Folder: **`/docs`** → **Save** *(instant, zero build wait)*
   - **OR** **Source: GitHub Actions** *(automatically rebuilds & deploys `./dist` on every push to `main`)*

> **Note:** Do not select `/ (root)` under branch deployment—always choose **`/docs`** (or **GitHub Actions**) so GitHub serves the compiled static bundle instead of uncompiled `.tsx` files.

---

## License & Author

Licensed under the **MIT License** — see [`LICENSE`](./LICENSE).

<div align="center">
  <img src="./assets/readme/tomflow-footer-wave.svg" alt="A Bangladeshi Product — Made by Md. Hassanul Hossain Tomal" width="100%" />
</div>
