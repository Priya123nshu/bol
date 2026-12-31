<p align="center">
  <img src="icon-192.png" width="112" alt="BOL Logo" style="border-radius: 24px;">
</p>

<h1 align="center">BOL — On-Device Voice Dictation (English &amp; Hindi)</h1>

<p align="center">
  A free, 100% local, privacy-first alternative to Wispr Flow for <b>Mobile Phones (Android &amp; iPhone)</b> and <b>Windows Laptops</b> — powered by Telegram's <a href="https://github.com/dkaraush/tinyasr">TinyASR</a>.
</p>

---

### Features
- **100% On-Device & Offline-Capable:** Quantized INT4 models (~32 MB each) run directly on your CPU — your voice never leaves your device.
- **English, Hindi & Auto-Detect:** Supports `Auto (EN/HI)`, `English`, `Hindi` (Devanagari + inline English), and `हिन्दी Pure`.
- **Laptop (Windows) Caps Lock Flow:**
  - **Hold Caps Lock** anywhere → speak → **release** to paste directly at your cursor
  - **Double-Tap Caps Lock** → hands-free mode → **single-tap** to stop & paste
  - **Smart Popup** when no text box is selected (copies to clipboard + shows a floating card)
  - **`Ctrl + Shift + L`** to switch languages anywhere · **`Shift + Caps Lock`** for normal Caps Lock
- **Daily History & Speaking Insights:** Tracks Words Per Minute (WPM), speed vs typing, speaking clarity %, filler words cleaned, daily streak, EN/HI split, and time-of-day activity.
- **Personal Dictionary & Voice Snippets:** Auto-fix custom names/terms and expand short voice triggers.
- **AI Daily Summary (Bring Your Own Key):** Plug in your own Gemini, OpenAI, Claude, Groq, OpenRouter, or local Ollama key to turn a full day's dictations into a **Daily Digest**, **Meeting Notes**, **To-Do List**, or **Key Insights**.

---

## 📱 How to Install on Mobile (Android & iPhone) — 30 Seconds

No app store or download needed!

1. Open **https://priya123nshu.github.io/bol/** in **Chrome** (Android) or **Safari** (iPhone).
2. Tap **Allow** when asked for Microphone permission.
3. Install it to your Home Screen like a native app:
   - **Android (Chrome):** Tap **⋮** (top right) → **Add to Home screen** → **Install**.
   - **iPhone (Safari):** Tap **Share** (bottom) → **Add to Home Screen** → **Add**.
4. Tap the **BOL** icon on your Home Screen and start speaking in English or Hindi!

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
