<p align="center">
  <img src="icon-192.png" width="112" alt="BOL Logo" style="border-radius: 24px;">
</p>

<h1 align="center">BOL — On-Device Voice Dictation (English &amp; Hindi)</h1>

<p align="center">
  A free, 100% local, privacy-first voice dictation app powered by Telegram's <a href="https://github.com/dkaraush/tinyasr">TinyASR</a> — with a <b>Windows Laptop App</b> (Caps Lock + floating mic pill), a <b>Native Android APK</b> (floating mic pill over WhatsApp &amp; all apps), and a <b>Mobile Web App</b> (Android &amp; iPhone).
</p>

---

### Features Across All Platforms
- **100% On-Device & Offline Transcription:** Quantized INT4 models (~32 MB each) run directly on your CPU — your voice never leaves your device.
- **English, Hindi & Auto-Detect:** Supports `Auto (EN/HI)`, `English`, `Hindi` (Devanagari + inline English), and `हिन्दी Pure`.
- **Daily History & Speaking Insights:** Tracks Words Per Minute (WPM), speed vs typing, speaking clarity %, filler words cleaned, daily streak, EN/HI split, and time-of-day activity.
- **AI Daily Summary (Bring Your Own Key):** Plug in your own Gemini, OpenAI, Claude, Groq, OpenRouter, or local Ollama key to turn a full day's dictations into a **Daily Digest**, **Meeting Notes**, **To-Do List**, or **Key Insights**.

---

## 🤖 Android App (Native APK with Floating `🎙 BOL` Pill)

Runs 100% offline with a draggable floating **`🎙 BOL` / `■ Stop`** button over WhatsApp and all apps, plus full **Daily History**, **WPM Insights**, and **BYOK AI Summary**!

1. Download **`BOL-android.apk`** from **[GitHub Releases](https://github.com/Priya123nshu/bol/releases/tag/v1.0-android)** on your Android phone and install it.
2. Open **BOL** and allow:
   - **1. Microphone Access**
   - **2. Display Over Other Apps**
3. Tap **Start Floating BOL Button**.
4. Open **WhatsApp** (or any app) → tap **`🎙 BOL`** → speak → tap **`■ Stop`** → your text is transcribed offline and copied straight to your clipboard paste bar for 1-tap paste!

*(Android source code is included in [`android/`](android/).)*

---

## 💻 Windows Laptop App (Caps Lock + Floating `🎙 BOL` Pill)

Wispr Flow–style dictation on Windows: pastes directly at your cursor in **WhatsApp, Antigravity, Chrome, VS Code, Notepad, Word**, and preserves your existing clipboard (text, images, files, rich text).

### Prerequisites
- [Python 3.10+](https://www.python.org/downloads/) (check *"Add Python to PATH"* during install)
- [Node.js 20+](https://nodejs.org/)
- [Git](https://git-scm.com/)

### Step-by-Step Setup
```bash
git clone https://github.com/Priya123nshu/bol.git
cd bol
desktop\install_windows.bat
```
- **Hold Caps Lock** anywhere → speak → **release** to paste directly at your cursor
- **Double-Tap Caps Lock** → hands-free mode → **single-tap** to stop & paste
- **Floating `🎙 BOL` Pill** → click to record, click **`■ Stop`** to paste (`Ctrl + Shift + B` to show/hide)
- **`Ctrl + Shift + L`** → switch language anywhere · **`Shift + Caps Lock`** → normal Caps Lock
- **Double-click `BOL` on your Desktop** → Daily History, WPM Insights, Personal Dictionary, Voice Snippets, and AI Summary (BYOK)

---

## 🌐 Mobile Web App (iPhone & Any Browser — Dictate, Then Copy)

Because web apps cannot float over or type into other apps on phones, the web version uses a simple **"dictate, then copy"** flow:

1. Open **https://priya123nshu.github.io/bol/** in Safari (iPhone) or Chrome (Android).
2. Allow Microphone access and *(optional)* tap **Share → Add to Home Screen**.
3. Tap the mic to dictate in English or Hindi, then tap **Copy** (confirmed with `Copied ✓`) or **Share** to paste into any app.

---

### Credits & License
Built on top of Telegram's open-source [TinyASR](https://github.com/dkaraush/tinyasr) (Apache 2.0).
