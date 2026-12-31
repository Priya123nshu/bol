<p align="center">
  <img src="icon-192.png" width="112" alt="BOL Logo" style="border-radius: 24px;">
</p>

<h1 align="center">BOL — On-Device Voice Dictation (English &amp; Hindi)</h1>

<p align="center">
  A free, 100% local, privacy-first voice dictation app powered by Telegram's <a href="https://github.com/dkaraush/tinyasr">TinyASR</a> — <b>Wispr Flow–style Caps Lock dictation on Windows laptops</b>, and a <b>"dictate, then copy" web app on Android &amp; iPhone</b>.
</p>

---

### Features
- **100% On-Device & Offline-Capable:** Quantized INT4 models (~32 MB each) run directly on your CPU — your voice never leaves your device.
- **English, Hindi & Auto-Detect:** Supports `Auto (EN/HI)`, `English`, `Hindi` (Devanagari + inline English), and `हिन्दी Pure`.
- **Laptop (Windows) Caps Lock Flow:**
  - **Hold Caps Lock** anywhere → speak → **release** to paste directly at your cursor (preserves your existing clipboard!)
  - **Double-Tap Caps Lock** → hands-free mode → **single-tap** to stop & paste
  - **Smart Popup** when no text box is selected (copies to clipboard + shows a floating card)
  - **`Ctrl + Shift + L`** to switch languages anywhere · **`Shift + Caps Lock`** for normal Caps Lock
- **Phone (Android & iPhone) — Dictate, Then Copy:**
  - Runs 100% locally in your mobile browser (web apps cannot type directly into other apps on phones).
  - Dictate in English or Hindi, then tap **Copy** (or **Share**) to paste into WhatsApp, Messages, Gmail, Notes, or any other app.
- **Daily History & Speaking Insights:** Tracks Words Per Minute (WPM), speed vs typing, speaking clarity %, filler words cleaned, daily streak, EN/HI split, and time-of-day activity.
- **Personal Dictionary & Voice Snippets:** Auto-fix custom names/terms and expand short voice triggers.
- **AI Daily Summary (Bring Your Own Key):** Plug in your own Gemini, OpenAI, Claude, Groq, OpenRouter, or local Ollama key to turn a full day's dictations into a **Daily Digest**, **Meeting Notes**, **To-Do List**, or **Key Insights**.

---

## 📱 How to Use on Mobile (Android & iPhone) — Dictate, Then Copy

Because BOL on mobile is a web app, it cannot type directly into other apps the way a system keyboard or Wispr Flow does. Instead, you **dictate in BOL, then tap Copy** (or Share) to paste into any app.

1. Open **https://priya123nshu.github.io/bol/** in **Chrome** (Android) or **Safari** (iPhone).
2. Tap **Allow** when asked for Microphone permission.
3. *(Optional)* Add it to your Home Screen for quick access:
   - **Android (Chrome):** Tap **⋮** (top right) → **Add to Home screen** → **Install**.
   - **iPhone (Safari):** Tap **Share** (bottom) → **Add to Home Screen** → **Add**.
4. Tap the mic to dictate in English or Hindi, then tap **Copy** (confirmed with `Copied ✓`) and paste into WhatsApp, Notes, or any other app.

---

## 💻 How to Install on Windows Laptop — 2 Minutes

### Prerequisites
- [Python 3.10+](https://www.python.org/downloads/) (check *"Add Python to PATH"* during install)
- [Node.js 20+](https://nodejs.org/)
- [Git](https://git-scm.com/)

### Step-by-Step Setup
1. Open **PowerShell** or **Command Prompt** and clone BOL:
   ```bash
   git clone https://github.com/Priya123nshu/bol.git
   cd bol
   ```
2. Run the 1-click Windows installer:
   ```bash
   desktop\install_windows.bat
   ```
   This automatically:
   - Installs `pyperclip`
   - Registers **BOL** in Windows Task Scheduler so it starts silently every time you turn on your laptop
   - Creates the **BOL** shortcut icon on your Desktop
3. Click into **any text box** (Chrome, VS Code, WhatsApp, Notepad, Word, etc.), **hold Caps Lock**, speak, and release — your words paste straight where your cursor is!
4. Double-click the **BOL** icon on your Desktop anytime to view **Daily History**, **WPM Insights**, **Personal Dictionary**, **Snippets**, and **AI Daily Summary (BYOK)**.

---

### Credits & License
Built on top of Telegram's open-source [TinyASR](https://github.com/dkaraush/tinyasr) (Apache 2.0).
