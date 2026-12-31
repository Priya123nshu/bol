"""
TinyFlow — Native Desktop Studio App (Wispr Flow-inspired, Zero Browser)
- Dark high-contrast UI (no white-on-white Windows comboboxes)
- Daily History with clickable dark Date Pills, Search, Copy All Day, Export .txt, Time Saved stats
- Personal Dictionary (custom word/name replacements synced live to daemon)
- Voice Snippets (say a trigger phrase -> expands to full text)
- Live Settings (Language mode, Auto-Paste, Clean Fillers, Daemon Restart/Stop)
"""
from collections import Counter
import csv
from datetime import datetime, timedelta
import json
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog
import urllib.error
import urllib.request
from pathlib import Path

import pyperclip

DAEMON_DIR = Path(__file__).resolve().parent
ROOT_DIR = DAEMON_DIR.parent
DATA_DIR = ROOT_DIR / "data"
HISTORY_FILE = DATA_DIR / "history.jsonl"
CONFIG_FILE = DATA_DIR / "config.json"

# --- High-Contrast Dark Obsidian Palette ---
BG = "#0a0c10"
SIDEBAR = "#0e1117"
SURFACE = "#141821"
SURFACE_2 = "#1c222e"
SURFACE_HOVER = "#232a38"
BORDER = "#262d3d"
BORDER_HI = "#3a4459"
TEXT = "#f4f5f7"
TEXT_SOFT = "#c5cbd8"
MUTED = "#8891a4"
FAINT = "#5d6577"
ACCENT = "#3b82f6"
ACCENT_DARK = "#1d4ed8"
GREEN = "#22c55e"
GREEN_BG = "#12291c"
AMBER = "#f59e0b"
AMBER_BG = "#2b2111"
BLUE_BG = "#13223a"
CORAL = "#ff5247"
CORAL_BG = "#2e1618"

DEFAULT_CONFIG = {
    "mode": "auto",
    "clean": True,
    "auto_paste": True,
    "save_history": True,
    "track_apps": True,
    "save_audio": False,
    "show_floating_mic": True,
    "llm_provider": "gemini",
    "llm_api_key": "",
    "llm_model": "gemini-3.8-flash",
    "llm_base_url": "",
    "dictionary": [
        {"from": "anti gravity", "to": "Antigravity"},
        {"from": "whisper flow", "to": "Wispr Flow"},
        {"from": "westerflow", "to": "Wispr Flow"},
        {"from": "tiny flow", "to": "TinyFlow"},
    ],
    "snippets": [
        {"trigger": "my signoff", "expansion": "Best regards,\nPriyanshu"},
    ],
}

LLM_PROVIDERS = {
    "gemini": {
        "label": "Gemini",
        "default_model": "gemini-3.8-flash",
        "models": [
            "gemini-4-carbon",
            "gemini-4-neon",
            "gemini-4-hydrogen",
            "gemini-helium",
            "gemini-3.8-flash",
            "gemini-3.6-flash",
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-3.1-pro-preview",
            "gemini-flash-latest",
            "gemini-2.5-flash",
        ],
    },
    "openai": {
        "label": "OpenAI",
        "default_model": "gpt-6.2-sol",
        "url": "https://api.openai.com/v1/chat/completions",
        "models_url": "https://api.openai.com/v1/models",
        "models": [
            "gpt-6.3-astra",
            "gpt-6.2-astra",
            "gpt-6.2-sol",
            "gpt-6.1-sol",
            "gpt-6-luna",
            "gpt-5.6-sol",
            "gpt-5",
            "gpt-5-mini",
            "gpt-5-nano",
        ],
    },
    "anthropic": {
        "label": "Claude",
        "default_model": "claude-sonnet-4-6",
        "url": "https://api.anthropic.com/v1/messages",
        "models_url": "https://api.anthropic.com/v1/models",
        "models": [
            "claude-opus-4-8",
            "claude-opus-4-7",
            "claude-opus-4-6",
            "claude-sonnet-4-6",
            "claude-sonnet-4",
            "claude-haiku-4-5",
            "claude-opus-4",
        ],
    },
    "groq": {
        "label": "Groq",
        "default_model": "llama-3.3-70b-versatile",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "models_url": "https://api.groq.com/openai/v1/models",
        "models": [
            "llama-3.3-70b-versatile",
            "meta-llama/llama-4-maverick-17b-128e-instruct",
            "meta-llama/llama-4-scout-17b-16e-instruct",
            "llama-3.1-8b-instant",
            "qwen-qwq-32b",
            "deepseek-r1-distill-llama-70b",
        ],
    },
    "openrouter": {
        "label": "OpenRouter",
        "default_model": "google/gemini-3.8-flash",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "models_url": "https://openrouter.ai/api/v1/models",
        "models": [
            "openai/gpt-6.3-astra",
            "openai/gpt-6.2-sol",
            "openai/gpt-6-luna",
            "google/gemini-4-neon",
            "google/gemini-3.8-flash",
            "anthropic/claude-opus-4-6",
            "anthropic/claude-sonnet-4-6",
            "anthropic/claude-haiku-4-5",
            "deepseek/deepseek-r1",
            "meta-llama/llama-3.3-70b-instruct",
        ],
    },
    "custom": {
        "label": "Custom / Ollama",
        "default_model": "llama3.2",
        "url": "http://localhost:11434/v1/chat/completions",
        "models": [
            "llama3.2",
            "llama3.1",
            "qwen2.5",
            "gemma3",
            "deepseek-r1",
            "mistral",
        ],
    },
}


def fetch_provider_models(provider: str, api_key: str, base_url: str = "") -> list[str]:
    """Fetch the live list of available models from the selected LLM provider API."""
    api_key = (api_key or "").strip()
    if provider == "gemini":
        if not api_key:
            raise ValueError("Enter your Gemini API key to fetch live models.")
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}&pageSize=100"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = []
        for m in data.get("models", []):
            methods = m.get("supportedGenerationMethods") or []
            if "generateContent" in methods:
                name = (m.get("name") or "").replace("models/", "")
                if name:
                    out.append(name)
        return sorted(set(out), reverse=True)

    if provider == "anthropic":
        if not api_key:
            raise ValueError("Enter your Claude API key to fetch live models.")
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/models",
            headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return [m["id"] for m in data.get("data", []) if m.get("id")]

    if provider == "custom":
        # Try Ollama /api/tags or OpenAI-compatible /v1/models
        base = (base_url or "http://localhost:11434/v1/chat/completions").strip()
        root = base.split("/v1/")[0].rstrip("/")
        try:
            with urllib.request.urlopen(f"{root}/api/tags", timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            names = [m["name"] for m in data.get("models", []) if m.get("name")]
            if names:
                return names
        except Exception:
            pass
        models_url = f"{root}/v1/models"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        req = urllib.request.Request(models_url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return sorted([m["id"] for m in data.get("data", []) if m.get("id")])

    # OpenAI / Groq / OpenRouter
    models_url = LLM_PROVIDERS[provider].get("models_url")
    if not models_url:
        return LLM_PROVIDERS[provider]["models"]
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    elif provider != "openrouter":
        raise ValueError(f"Enter your {LLM_PROVIDERS[provider]['label']} API key to fetch live models.")
    req = urllib.request.Request(models_url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    ids = [m["id"] for m in data.get("data", []) if m.get("id")]
    if provider == "openai":
        skip = ("whisper", "tts", "dall-e", "embedding", "moderation", "babbage", "davinci", "audio", "realtime", "transcribe", "sora", "image")
        ids = [i for i in ids if not any(s in i.lower() for s in skip)]
    return sorted(set(ids), reverse=True)

SUMMARY_PRESETS = {
    "daily": (
        "Daily Digest",
        "You are an executive assistant analyzing a user's chronological voice dictations from morning to night. "
        "Note that dictations may include English and Hindi (Hinglish). Produce a crisp, well-structured Daily Digest in English with these sections:\n"
        "1. Overview (2-3 sentences of what the day was about)\n"
        "2. Key Accomplishments & Work Done (bullet points)\n"
        "3. Meetings & Conversations (any meeting details, discussions, or decisions mentioned)\n"
        "4. Action Items & Follow-ups (checkbox list [ ] with any deadlines/people)\n"
        "5. Notable Ideas & Insights\n"
        "Be accurate and grounded strictly in the provided dictations—do not invent facts.",
    ),
    "meeting": (
        "Meeting Notes",
        "Extract structured Meeting Notes from these voice dictations (English/Hindi). Include:\n"
        "- Meeting Context & Topics Discussed\n"
        "- Key Decisions Made\n"
        "- Action Items (Owner / Task / Timeline if mentioned)\n"
        "- Open Questions & Next Steps\n"
        "Stay strictly grounded in the dictations.",
    ),
    "tasks": (
        "To-Do & Tasks",
        "Extract every task, commitment, reminder, and follow-up implied or stated in these voice dictations. "
        "Group them into High Priority, Today/Soon, and Ideas/Later as clean [ ] checklist items.",
    ),
    "insights": (
        "Key Insights",
        "Analyze these voice dictations from the day and distill the most valuable insights, ideas, learnings, "
        "recurring themes, and mental patterns into concise bullet points.",
    ),
}


def call_byok_llm(provider: str, api_key: str, model: str, base_url: str, system_prompt: str, user_prompt: str) -> str:
    provider = provider if provider in LLM_PROVIDERS else "gemini"
    model = (model or LLM_PROVIDERS[provider]["default_model"]).strip()
    api_key = (api_key or "").strip()

    if provider != "custom" and not api_key:
        raise ValueError(f"Please enter your {LLM_PROVIDERS[provider]['label']} API key first.")

    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cands = data.get("candidates") or []
        if not cands:
            raise ValueError(f"No response from Gemini: {data}")
        parts = cands[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip()

    if provider == "anthropic":
        url = LLM_PROVIDERS["anthropic"]["url"]
        payload = {
            "model": model,
            "max_tokens": 2048,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        blocks = data.get("content") or []
        return "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()

    # OpenAI / Groq / OpenRouter / Custom OpenAI-compatible (e.g. Ollama)
    # Omit temperature so reasoning/GPT-5/GPT-6 models (which only allow default=1) always work
    url = (base_url.strip() if provider == "custom" and base_url.strip() else LLM_PROVIDERS[provider]["url"])
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    choices = data.get("choices") or []
    if not choices:
        raise ValueError(f"Empty response: {data}")
    return (choices[0].get("message", {}).get("content") or "").strip()


def ensure_daemon_running():
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pyw):
            pyw = "pythonw"
        subprocess.Popen([pyw, str(DAEMON_DIR / "tinyflow_daemon.py")], cwd=str(ROOT_DIR), creationflags=flags)
    except Exception:
        pass


def stop_daemon():
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        cmd = (
            "Get-CimInstance Win32_Process | Where-Object { "
            "$_.Name -in @('pythonw.exe','python.exe','node.exe') -and "
            "($_.CommandLine -like '*tinyflow_daemon.py*' -or $_.CommandLine -like '*asr_worker.mjs*') "
            "} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", cmd], creationflags=flags, timeout=6)
    except Exception:
        pass


def load_config() -> dict:
    try:
        if not CONFIG_FILE.exists():
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
            return json.loads(json.dumps(DEFAULT_CONFIG))
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        merged = json.loads(json.dumps(DEFAULT_CONFIG))
        merged.update(cfg)
        return merged
    except Exception:
        return json.loads(json.dumps(DEFAULT_CONFIG))


def save_config(cfg: dict):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def load_entries() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []
    items = []
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    items.append(json.loads(line))
                except Exception:
                    pass
    except Exception:
        pass
    return items


def save_all_entries(items: list[dict]):
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def short_date_label(date_str: str) -> str:
    if date_str == "ALL":
        return "All Days"
    today = datetime.now().strftime("%Y-%m-%d")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    if date_str == today:
        return "Today"
    if date_str == yesterday:
        return "Yesterday"
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return dt.strftime("%b %d")
    except Exception:
        return date_str


def time_saved_str(words: int) -> str:
    # Average typing ~40 wpm vs speaking ~150 wpm -> ~0.0183 min saved per word
    mins = words * (1.0 / 40.0 - 1.0 / 150.0)
    if mins < 1.0:
        return f"{int(round(mins * 60))}s"
    return f"{mins:.1f}m"


class TinyFlowApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("BOL — On-Device Voice Studio")
        try:
            ico_path = DAEMON_DIR / "bol.ico"
            if ico_path.exists():
                self.root.iconbitmap(str(ico_path))
        except Exception:
            pass
        self.root.geometry("960x740")
        self.root.minsize(780, 620)
        self.root.configure(bg=BG)

        self.cfg = load_config()
        self.all_entries: list[dict] = []
        self.last_mtime: float = -1.0
        self.selected_date: str = datetime.now().strftime("%Y-%m-%d")
        self.current_tab: str = "history"
        self.nav_buttons: dict[str, tk.Button] = {}

        self._build_layout()
        self._refresh_history(force=True)
        self._show_tab("history")
        self._poll()

    def _build_layout(self):
        # --- Left Sidebar ---
        self.sidebar = tk.Frame(self.root, bg=SIDEBAR, width=224)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Subtle vertical divider
        tk.Frame(self.root, bg=BORDER, width=1).pack(side="left", fill="y")

        # Main content host
        self.main = tk.Frame(self.root, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)

        # Brand Header
        brand = tk.Frame(self.sidebar, bg=SIDEBAR, padx=18, pady=20)
        brand.pack(fill="x")
        tk.Label(brand, text="BOL", fg=TEXT, bg=SIDEBAR, font=("Georgia", 22, "bold")).pack(anchor="w")

        status_pill = tk.Frame(brand, bg=GREEN_BG, padx=9, pady=4)
        status_pill.pack(anchor="w", pady=(8, 0))
        self.status_dot = tk.Label(status_pill, text="●", fg=GREEN, bg=GREEN_BG, font=("Segoe UI", 9, "bold"))
        self.status_dot.pack(side="left", padx=(0, 5))
        self.status_txt = tk.Label(status_pill, text="Caps Lock Active", fg="#86efac", bg=GREEN_BG, font=("Segoe UI Semibold", 8))
        self.status_txt.pack(side="left")

        # Navigation
        nav_wrap = tk.Frame(self.sidebar, bg=SIDEBAR, padx=12, pady=8)
        nav_wrap.pack(fill="x")

        nav_items = [
            ("history", "  History"),
            ("summary", "  AI Summary"),
            ("insights", "  Insights"),
            ("dictionary", "  Dictionary"),
            ("snippets", "  Snippets"),
            ("settings", "  Settings"),
        ]
        icons = {"history": "◷", "summary": "✦", "insights": "◔", "dictionary": "Aa", "snippets": "⚡", "settings": "⚙"}
        for key, label in nav_items:
            btn = tk.Button(
                nav_wrap,
                text=f" {icons[key]}{label}",
                anchor="w",
                command=lambda k=key: self._show_tab(k),
                bg=SIDEBAR,
                fg=TEXT_SOFT,
                activebackground=SURFACE_2,
                activeforeground=TEXT,
                bd=0,
                padx=12,
                pady=10,
                cursor="hand2",
                font=("Segoe UI Semibold", 10),
            )
            btn.pack(fill="x", pady=2)
            self.nav_buttons[key] = btn

        # Bottom Daily Flow Card in Sidebar
        spacer = tk.Frame(self.sidebar, bg=SIDEBAR)
        spacer.pack(fill="both", expand=True)

        flow_card = tk.Frame(self.sidebar, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
        flow_card.pack(fill="x", padx=12, pady=14)
        tk.Label(flow_card, text="TODAY'S BOL FLOW", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w")
        self.sb_words = tk.Label(flow_card, text="0 words", fg=TEXT, bg=SURFACE, font=("Segoe UI Bold", 14))
        self.sb_words.pack(anchor="w", pady=(4, 0))
        self.sb_saved = tk.Label(flow_card, text="0s saved vs typing", fg=GREEN, bg=SURFACE, font=("Segoe UI Semibold", 9))
        self.sb_saved.pack(anchor="w", pady=(2, 0))
        tk.Label(flow_card, text="Hold Caps Lock · 2× Hands-Free", fg=FAINT, bg=SURFACE, font=("Segoe UI", 8)).pack(anchor="w", pady=(8, 0))

    def _show_tab(self, tab: str):
        self.current_tab = tab
        for k, btn in self.nav_buttons.items():
            if k == tab:
                btn.config(bg=SURFACE_2, fg=TEXT)
            else:
                btn.config(bg=SIDEBAR, fg=MUTED)
        for w in self.main.winfo_children():
            w.destroy()

        if tab == "history":
            self._build_history_page()
        elif tab == "summary":
            self._build_summary_page()
        elif tab == "insights":
            self._build_insights_page()
        elif tab == "dictionary":
            self._build_dictionary_page()
        elif tab == "snippets":
            self._build_snippets_page()
        elif tab == "settings":
            self._build_settings_page()

    # =========================================================================
    # PAGE 1: HISTORY (with dark Date Pills — zero contrast issues!)
    # =========================================================================
    def _build_history_page(self):
        # Top Header
        top = tk.Frame(self.main, bg=BG, padx=24, pady=18)
        top.pack(fill="x")
        tk.Label(top, text="Dictation History", fg=TEXT, bg=BG, font=("Segoe UI Semibold", 16)).pack(side="left")

        actions = tk.Frame(top, bg=BG)
        actions.pack(side="right")
        self.export_btn = self._dark_btn(actions, "Export .txt", self._export_day)
        self.export_btn.pack(side="right", padx=(8, 0))
        self.copy_day_btn = self._accent_btn(actions, "Copy All Day", self._copy_all_day)
        self.copy_day_btn.pack(side="right")

        # 3 KPI Cards
        kpi_row = tk.Frame(self.main, bg=BG, padx=24)
        kpi_row.pack(fill="x", pady=(0, 14))
        self.kpi_words = self._kpi_card(kpi_row, "WORDS", "0")
        self.kpi_count = self._kpi_card(kpi_row, "DICTATIONS", "0")
        self.kpi_saved = self._kpi_card(kpi_row, "TIME SAVED", "0s", value_color=GREEN)

        # Custom Dark Date Pill Selector (Replaces white Windows Combobox!)
        self.date_bar = tk.Frame(self.main, bg=BG, padx=24)
        self.date_bar.pack(fill="x", pady=(0, 10))

        # Search bar
        search_wrap = tk.Frame(self.main, bg=BG, padx=24)
        search_wrap.pack(fill="x", pady=(0, 10))
        search_inner = tk.Frame(search_wrap, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=10, pady=2)
        search_inner.pack(fill="x")
        tk.Label(search_inner, text="⌕", fg=MUTED, bg=SURFACE, font=("Segoe UI", 12)).pack(side="left", padx=(0, 6))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._render_history_cards())
        self.search_entry = tk.Entry(
            search_inner, textvariable=self.search_var,
            bg=SURFACE, fg=TEXT, insertbackground=TEXT, bd=0,
            font=("Segoe UI", 10),
        )
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=6)

        # Scrollable Dictation Feed
        feed_wrap = tk.Frame(self.main, bg=BG, padx=20)
        feed_wrap.pack(fill="both", expand=True, pady=(0, 12))

        self.canvas = tk.Canvas(feed_wrap, bg=BG, highlightthickness=0)
        sb = tk.Scrollbar(feed_wrap, orient="vertical", command=self.canvas.yview)
        self.cards_frame = tk.Frame(self.canvas, bg=BG)
        self.cards_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.win_id = self.canvas.create_window((0, 0), window=self.cards_frame, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self.win_id, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        self._render_date_pills()
        self._render_history_cards()

    def _on_mousewheel(self, e):
        try:
            if self.current_tab == "history" and hasattr(self, "canvas") and self.canvas.winfo_exists():
                self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        except Exception:
            pass

    def _kpi_card(self, parent, title: str, value: str, value_color: str = TEXT) -> tk.Label:
        card = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=12)
        card.pack(side="left", fill="x", expand=True, padx=(0, 10))
        tk.Label(card, text=title, fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w")
        val = tk.Label(card, text=value, fg=value_color, bg=SURFACE, font=("Segoe UI Bold", 18))
        val.pack(anchor="w", pady=(3, 0))
        return val

    def _render_date_pills(self):
        if self.current_tab != "history" or not hasattr(self, "date_bar") or not self.date_bar.winfo_exists():
            return
        for w in self.date_bar.winfo_children():
            w.destroy()

        today = datetime.now().strftime("%Y-%m-%d")
        dates = sorted({e.get("date", today) for e in self.all_entries} | {today}, reverse=True)[:7]
        dates.append("ALL")

        for d in dates:
            active = (d == self.selected_date)
            bg = ACCENT if active else SURFACE
            fg = "#ffffff" if active else TEXT_SOFT
            bd_col = ACCENT if active else BORDER
            btn = tk.Button(
                self.date_bar,
                text=short_date_label(d),
                command=lambda day=d: self._select_date(day),
                bg=bg, fg=fg,
                activebackground=ACCENT_DARK if active else SURFACE_HOVER,
                activeforeground="#ffffff",
                bd=0, highlightthickness=1, highlightbackground=bd_col,
                padx=12, pady=5, cursor="hand2", font=("Segoe UI Semibold", 9),
            )
            btn.pack(side="left", padx=(0, 6))

    def _select_date(self, day: str):
        self.selected_date = day
        self._render_date_pills()
        self._render_history_cards()

    def _filtered_entries(self) -> list[dict]:
        q = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        if self.selected_date == "ALL":
            items = list(self.all_entries)
        else:
            items = [e for e in self.all_entries if e.get("date") == self.selected_date]
        if q:
            items = [e for e in items if q in e.get("text", "").lower() or q in e.get("target", "").lower()]
        return list(reversed(items))

    def _render_history_cards(self):
        if self.current_tab != "history" or not hasattr(self, "cards_frame") or not self.cards_frame.winfo_exists():
            return
        for w in self.cards_frame.winfo_children():
            w.destroy()

        items = self._filtered_entries()
        total_words = sum(int(it.get("words", 0)) for it in items)
        self.kpi_words.config(text=str(total_words))
        self.kpi_count.config(text=str(len(items)))
        self.kpi_saved.config(text=time_saved_str(total_words))

        if not items:
            empty = tk.Frame(self.cards_frame, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=24, pady=42)
            empty.pack(fill="x", padx=4, pady=8)
            tk.Label(empty, text="No dictations yet for this view", fg=TEXT, bg=SURFACE, font=("Segoe UI Semibold", 12)).pack()
            tk.Label(
                empty,
                text="Hold Caps Lock anywhere on your laptop to speak.\nEverything you dictate is pasted at your cursor and logged here automatically.",
                fg=MUTED, bg=SURFACE, justify="center", font=("Segoe UI", 10),
            ).pack(pady=(6, 0))
            return

        for it in items:
            card = tk.Frame(self.cards_frame, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=12)
            card.pack(fill="x", padx=4, pady=5)

            top = tk.Frame(card, bg=SURFACE)
            top.pack(fill="x", pady=(0, 8))

            # Time
            t_str = f"{it.get('date', '')} · {it.get('time', '')}" if self.selected_date == "ALL" else it.get("time", "")
            tk.Label(top, text=t_str, fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="left", padx=(0, 8))

            # Language badge
            lang = (it.get("lang") or "EN").upper()
            l_bg = AMBER_BG if lang.startswith("HI") else BLUE_BG
            l_fg = "#fcd34d" if lang.startswith("HI") else "#93c5fd"
            tk.Label(top, text=lang, fg=l_fg, bg=l_bg, padx=7, pady=1, font=("Segoe UI Semibold", 8)).pack(side="left", padx=(0, 6))

            # WPM badge (if recorded)
            wpm = int(it.get("wpm") or 0)
            if wpm > 0:
                tk.Label(top, text=f"{wpm} wpm", fg="#86efac", bg=GREEN_BG, padx=7, pady=1, font=("Segoe UI Semibold", 8)).pack(side="left", padx=(0, 8))

            # Target app badge
            target = (it.get("target") or "App")[:32]
            where = f"→ {target}" if it.get("pasted") else "Popup · Copied"
            tk.Label(top, text=where, fg=FAINT, bg=SURFACE, font=("Segoe UI", 9)).pack(side="left")

            # Card buttons
            btns = tk.Frame(top, bg=SURFACE)
            btns.pack(side="right")

            def make_copy(txt, ref):
                def _do():
                    pyperclip.copy(txt)
                    ref.config(text="Copied ✓", fg=GREEN, bg=GREEN_BG)
                    self.root.after(1100, lambda: ref.winfo_exists() and ref.config(text="Copy", fg=TEXT_SOFT, bg=SURFACE_2))
                return _do

            def make_del(eid):
                def _do():
                    save_all_entries([x for x in self.all_entries if x.get("id") != eid])
                    self._refresh_history(force=True)
                return _do

            cbtn = tk.Button(
                btns, text="Copy", bg=SURFACE_2, fg=TEXT_SOFT, activebackground=SURFACE_HOVER, activeforeground=TEXT,
                bd=0, padx=10, pady=3, cursor="hand2", font=("Segoe UI Semibold", 8),
            )
            cbtn.config(command=make_copy(it.get("text", ""), cbtn))
            cbtn.pack(side="left", padx=(0, 6))

            dbtn = tk.Button(
                btns, text="✕", command=make_del(it.get("id")),
                bg=SURFACE_2, fg=MUTED, activebackground=CORAL_BG, activeforeground=CORAL,
                bd=0, padx=7, pady=3, cursor="hand2", font=("Segoe UI", 8),
            )
            dbtn.pack(side="left")

            tk.Label(
                card, text=it.get("text", ""), fg=TEXT, bg=SURFACE,
                justify="left", anchor="w", wraplength=640, font=("Segoe UI", 10),
            ).pack(fill="x")

    def _copy_all_day(self):
        items = list(reversed(self._filtered_entries()))
        if not items:
            return
        combined = "\n\n".join(f"[{it.get('time', '')}] {it.get('text', '')}" for it in items)
        pyperclip.copy(combined)
        self.copy_day_btn.config(text="Copied All ✓", bg=GREEN_BG, fg=GREEN)
        self.root.after(1200, lambda: self.copy_day_btn.winfo_exists() and self.copy_day_btn.config(text="Copy All Day", bg=ACCENT, fg="#ffffff"))

    def _export_day(self):
        items = list(reversed(self._filtered_entries()))
        if not items:
            return
        fname = f"tinyflow-{self.selected_date.lower()}.txt"
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=fname, filetypes=[("Text files", "*.txt")])
        if not path:
            return
        content = "\n\n".join(f"[{it.get('date', '')} {it.get('time', '')}] ({it.get('lang', 'EN')})\n{it.get('text', '')}" for it in items)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

    # =========================================================================
    # PAGE 1A: DAILY AI SUMMARY (BRING YOUR OWN LLM KEY)
    # =========================================================================
    def _build_summary_page(self):
        self.cfg = load_config()
        if not hasattr(self, "summary_preset"):
            self.summary_preset = "daily"
        if not hasattr(self, "summary_date"):
            self.summary_date = datetime.now().strftime("%Y-%m-%d")

        top = tk.Frame(self.main, bg=BG, padx=24, pady=16)
        top.pack(fill="x")
        tk.Label(top, text="Daily AI Summary (BYOK)", fg=TEXT, bg=BG, font=("Segoe UI Semibold", 16)).pack(anchor="w")
        tk.Label(top, text="Bring your own API key to summarize your day's dictations into insights, meeting notes, and tasks.", fg=MUTED, bg=BG, font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))

        # --- Provider & API Key Card ---
        cfg_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=12)
        cfg_card.pack(fill="x", padx=24, pady=(0, 10))

        # Provider pills
        tk.Label(cfg_card, text="LLM PROVIDER", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 6))
        prow = tk.Frame(cfg_card, bg=SURFACE)
        prow.pack(fill="x", pady=(0, 10))
        cur_p = self.cfg.get("llm_provider", "gemini")
        if cur_p not in LLM_PROVIDERS:
            cur_p = "gemini"

        for pkey, pinfo in LLM_PROVIDERS.items():
            active = (pkey == cur_p)

            def pick_p(k=pkey):
                self.cfg = load_config()
                self.cfg["llm_provider"] = k
                self.cfg["llm_model"] = LLM_PROVIDERS[k]["default_model"]
                save_config(self.cfg)
                self._show_tab("summary")

            tk.Button(
                prow, text=pinfo["label"], command=pick_p,
                bg=ACCENT if active else SURFACE_2,
                fg="#ffffff" if active else TEXT_SOFT,
                activebackground=ACCENT_DARK if active else SURFACE_HOVER,
                activeforeground="#ffffff",
                bd=0, padx=11, pady=5, cursor="hand2", font=("Segoe UI Semibold", 8),
            ).pack(side="left", padx=(0, 6))

        # API Key + Model inputs
        krow = tk.Frame(cfg_card, bg=SURFACE)
        krow.pack(fill="x")

        tk.Label(krow, text="API Key:", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="left", padx=(0, 6))
        key_var = tk.StringVar(value=self.cfg.get("llm_api_key", ""))
        key_entry = tk.Entry(
            krow, textvariable=key_var, show="•",
            bg=SURFACE_2, fg=TEXT, insertbackground=TEXT,
            bd=0, highlightthickness=1, highlightbackground=BORDER_HI, width=28, font=("Segoe UI", 9),
        )
        key_entry.pack(side="left", ipady=5, ipadx=8)

        shown = [False]

        def toggle_show():
            shown[0] = not shown[0]
            key_entry.config(show="" if shown[0] else "•")
            show_btn.config(text="Hide" if shown[0] else "Show")

        show_btn = tk.Button(
            krow, text="Show", command=toggle_show,
            bg=SURFACE_2, fg=MUTED, activebackground=SURFACE_HOVER, activeforeground=TEXT,
            bd=0, padx=8, pady=5, cursor="hand2", font=("Segoe UI", 8),
        )
        show_btn.pack(side="left", padx=(4, 12))

        tk.Label(krow, text="Model:", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="left", padx=(0, 6))
        model_var = tk.StringVar(value=self.cfg.get("llm_model") or LLM_PROVIDERS[cur_p]["default_model"])
        tk.Entry(
            krow, textvariable=model_var,
            bg=SURFACE_2, fg=TEXT, insertbackground=TEXT,
            bd=0, highlightthickness=1, highlightbackground=BORDER_HI, width=20, font=("Segoe UI", 9),
        ).pack(side="left", fill="x", expand=True, ipady=5, ipadx=8)

        if not hasattr(self, "fetched_models"):
            self.fetched_models = {}

        def open_model_picker(models_list: list[str] | None = None):
            pool = models_list or self.fetched_models.get(cur_p) or LLM_PROVIDERS[cur_p]["models"]
            dlg = tk.Toplevel(self.root)
            dlg.title(f"Choose {LLM_PROVIDERS[cur_p]['label']} Model")
            dlg.geometry("420x460")
            dlg.configure(bg=BG)
            dlg.transient(self.root)
            dlg.grab_set()

            tk.Label(
                dlg,
                text=f"{LLM_PROVIDERS[cur_p]['label']} Models ({len(pool)})",
                fg=TEXT, bg=BG, font=("Segoe UI Semibold", 12),
            ).pack(anchor="w", padx=16, pady=(14, 6))

            q_var = tk.StringVar()
            tk.Entry(
                dlg, textvariable=q_var,
                bg=SURFACE, fg=TEXT, insertbackground=TEXT,
                bd=0, highlightthickness=1, highlightbackground=BORDER_HI, font=("Segoe UI", 10),
            ).pack(fill="x", padx=16, pady=(0, 8), ipady=6, ipadx=8)

            box_wrap = tk.Frame(dlg, bg=BG, padx=16)
            box_wrap.pack(fill="both", expand=True, pady=(0, 12))
            lb = tk.Listbox(
                box_wrap, bg=SURFACE, fg=TEXT, selectbackground=ACCENT, selectforeground="#ffffff",
                bd=0, highlightthickness=1, highlightbackground=BORDER, font=("Consolas", 10),
            )
            lsb = tk.Scrollbar(box_wrap, orient="vertical", command=lb.yview)
            lb.configure(yscrollcommand=lsb.set)
            lb.pack(side="left", fill="both", expand=True)
            lsb.pack(side="right", fill="y")

            def fill_list(*_):
                q = q_var.get().strip().lower()
                lb.delete(0, "end")
                for m in pool:
                    if not q or q in m.lower():
                        lb.insert("end", m)

            q_var.trace_add("write", fill_list)
            fill_list()

            def pick_selected(_ev=None):
                sel = lb.curselection()
                if not sel:
                    return
                chosen = lb.get(sel[0])
                model_var.set(chosen)
                self.cfg = load_config()
                self.cfg["llm_model"] = chosen
                save_config(self.cfg)
                dlg.destroy()

            lb.bind("<Double-Button-1>", pick_selected)
            lb.bind("<Return>", pick_selected)

            foot = tk.Frame(dlg, bg=BG, padx=16, pady=8)
            foot.pack(fill="x")
            self._accent_btn(foot, "Select Model", pick_selected).pack(side="right")
            self._dark_btn(foot, "Cancel", dlg.destroy).pack(side="right", padx=(0, 8))

        def do_fetch_models():
            fetch_btn.config(state="disabled", text="Fetching…")

            def bg():
                try:
                    ms = fetch_provider_models(cur_p, key_var.get(), base_var.get())
                    self.fetched_models[cur_p] = ms
                    self.root.after(0, lambda: (
                        fetch_btn.winfo_exists() and fetch_btn.config(state="normal", text="↻ Live"),
                        status_lbl.winfo_exists() and status_lbl.config(text=f"Loaded {len(ms)} live {LLM_PROVIDERS[cur_p]['label']} models!", fg=GREEN),
                        open_model_picker(ms),
                    ))
                except Exception as ex:
                    msg = str(ex)[:90]
                    self.root.after(0, lambda: (
                        fetch_btn.winfo_exists() and fetch_btn.config(state="normal", text="↻ Live"),
                        status_lbl.winfo_exists() and status_lbl.config(text=f"Fetch failed: {msg}", fg=CORAL),
                    ))

            threading.Thread(target=bg, daemon=True).start()

        tk.Button(
            krow, text="▾ Models", command=lambda: open_model_picker(),
            bg=SURFACE_2, fg=TEXT_SOFT, activebackground=SURFACE_HOVER, activeforeground=TEXT,
            bd=0, highlightthickness=1, highlightbackground=BORDER_HI,
            padx=9, pady=5, cursor="hand2", font=("Segoe UI Semibold", 8),
        ).pack(side="left", padx=(6, 4))

        fetch_btn = tk.Button(
            krow, text="↻ Live", command=do_fetch_models,
            bg=BLUE_BG, fg="#93c5fd", activebackground=SURFACE_HOVER, activeforeground="#ffffff",
            bd=0, padx=9, pady=5, cursor="hand2", font=("Segoe UI Semibold", 8),
        )
        fetch_btn.pack(side="left")

        base_var = tk.StringVar(value=self.cfg.get("llm_base_url") or LLM_PROVIDERS["custom"]["url"])
        if cur_p == "custom":
            urow = tk.Frame(cfg_card, bg=SURFACE)
            urow.pack(fill="x", pady=(8, 0))
            tk.Label(urow, text="Endpoint URL:", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="left", padx=(0, 6))
            tk.Entry(
                urow, textvariable=base_var,
                bg=SURFACE_2, fg=TEXT, insertbackground=TEXT,
                bd=0, highlightthickness=1, highlightbackground=BORDER_HI, font=("Segoe UI", 9),
            ).pack(side="left", fill="x", expand=True, ipady=5, ipadx=8)

        # --- Day + Summary Style Selector ---
        sel_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=12)
        sel_card.pack(fill="x", padx=24, pady=(0, 10))

        # Date pills
        drow = tk.Frame(sel_card, bg=SURFACE)
        drow.pack(fill="x", pady=(0, 8))
        tk.Label(drow, text="DAY:", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(side="left", padx=(0, 8))
        today = datetime.now().strftime("%Y-%m-%d")
        dates = sorted({e.get("date", today) for e in self.all_entries} | {today}, reverse=True)[:6]
        dates.append("ALL")
        for d in dates:
            active = (d == self.summary_date)

            def pick_d(day=d):
                self.summary_date = day
                self._show_tab("summary")

            tk.Button(
                drow, text=short_date_label(d), command=pick_d,
                bg=ACCENT if active else SURFACE_2,
                fg="#ffffff" if active else TEXT_SOFT,
                activebackground=ACCENT_DARK if active else SURFACE_HOVER,
                activeforeground="#ffffff",
                bd=0, padx=10, pady=4, cursor="hand2", font=("Segoe UI Semibold", 8),
            ).pack(side="left", padx=(0, 5))

        # Preset pills + Generate button
        srow = tk.Frame(sel_card, bg=SURFACE)
        srow.pack(fill="x")
        tk.Label(srow, text="STYLE:", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(side="left", padx=(0, 8))
        for skey, (slabel, _) in SUMMARY_PRESETS.items():
            active = (skey == self.summary_preset)

            def pick_s(k=skey):
                self.summary_preset = k
                self._show_tab("summary")

            tk.Button(
                srow, text=slabel, command=pick_s,
                bg=GREEN_BG if active else SURFACE_2,
                fg=GREEN if active else TEXT_SOFT,
                activebackground=SURFACE_HOVER,
                activeforeground=TEXT,
                bd=0, padx=10, pady=5, cursor="hand2", font=("Segoe UI Semibold", 8),
            ).pack(side="left", padx=(0, 6))

        # Action bar
        act = tk.Frame(self.main, bg=BG, padx=24, pady=2)
        act.pack(fill="x", pady=(0, 8))

        day_items = list(self.all_entries) if self.summary_date == "ALL" else [e for e in self.all_entries if e.get("date") == self.summary_date]
        day_words = sum(int(e.get("words", 0)) for e in day_items)

        status_lbl = tk.Label(
            act,
            text=f"{len(day_items)} dictations ({day_words:,} words) ready for {short_date_label(self.summary_date)}",
            fg=MUTED, bg=BG, font=("Segoe UI", 9),
        )
        status_lbl.pack(side="left")

        # Output Box
        out_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
        out_card.pack(fill="both", expand=True, padx=24, pady=(0, 14))

        out_head = tk.Frame(out_card, bg=SURFACE)
        out_head.pack(fill="x", pady=(0, 8))
        tk.Label(out_head, text="SUMMARY OUTPUT", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(side="left")

        out_text = tk.Text(
            out_card, wrap="word",
            bg=SURFACE_2, fg=TEXT, insertbackground=TEXT,
            selectbackground=ACCENT, bd=0, highlightthickness=1, highlightbackground=BORDER,
            padx=12, pady=10, font=("Segoe UI", 10),
        )
        out_sb = tk.Scrollbar(out_card, orient="vertical", command=out_text.yview)
        out_text.configure(yscrollcommand=out_sb.set)

        def copy_summary():
            txt = out_text.get("1.0", "end").strip()
            if not txt:
                return
            pyperclip.copy(txt)
            copy_s_btn.config(text="Copied ✓", fg=GREEN, bg=GREEN_BG)
            self.root.after(1100, lambda: copy_s_btn.winfo_exists() and copy_s_btn.config(text="Copy", fg=TEXT_SOFT, bg=SURFACE_2))

        def save_summary_md():
            txt = out_text.get("1.0", "end").strip()
            if not txt:
                return
            p = filedialog.asksaveasfilename(defaultextension=".md", initialfile=f"tinyflow-summary-{self.summary_date}.md", filetypes=[("Markdown", "*.md"), ("Text", "*.txt")])
            if p:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(txt)

        save_s_btn = self._dark_btn(out_head, "Save .md", save_summary_md)
        save_s_btn.pack(side="right", padx=(6, 0))
        copy_s_btn = self._dark_btn(out_head, "Copy", copy_summary)
        copy_s_btn.pack(side="right")

        out_text.pack(side="left", fill="both", expand=True)
        out_sb.pack(side="right", fill="y")

        # Load previously saved summary for this date + preset if present
        sum_file = DATA_DIR / "summaries" / f"{self.summary_date}-{self.summary_preset}.md"
        if sum_file.exists():
            try:
                out_text.insert("1.0", sum_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        else:
            out_text.insert("1.0", "Enter your API key above and click '✦ Generate Summary' to analyze everything you dictated today.")

        def run_summary():
            # Persist key/model settings locally first
            self.cfg = load_config()
            self.cfg["llm_provider"] = cur_p
            self.cfg["llm_api_key"] = key_var.get().strip()
            self.cfg["llm_model"] = model_var.get().strip() or LLM_PROVIDERS[cur_p]["default_model"]
            if cur_p == "custom":
                self.cfg["llm_base_url"] = base_var.get().strip()
            save_config(self.cfg)

            if not day_items:
                status_lbl.config(text="No dictations recorded for this day yet.", fg=AMBER)
                return

            gen_btn.config(state="disabled", text="Summarizing…")
            status_lbl.config(text=f"Sending {len(day_items)} dictations to {LLM_PROVIDERS[cur_p]['label']}…", fg=ACCENT)

            transcript_blob = "\n".join(
                f"[{e.get('date', '')} {e.get('time', '')}] ({e.get('lang', 'EN')} · {e.get('target', 'App')}): {e.get('text', '')}"
                for e in day_items
            )
            sys_prompt = SUMMARY_PRESETS[self.summary_preset][1]
            user_prompt = f"Here are my chronological voice dictations for {short_date_label(self.summary_date)}:\n\n{transcript_blob}"

            def bg_call():
                try:
                    result = call_byok_llm(
                        provider=cur_p,
                        api_key=self.cfg["llm_api_key"],
                        model=self.cfg["llm_model"],
                        base_url=self.cfg.get("llm_base_url", ""),
                        system_prompt=sys_prompt,
                        user_prompt=user_prompt,
                    )
                    sum_dir = DATA_DIR / "summaries"
                    sum_dir.mkdir(parents=True, exist_ok=True)
                    sum_file.write_text(result, encoding="utf-8")

                    def on_ok():
                        if not out_text.winfo_exists():
                            return
                        out_text.delete("1.0", "end")
                        out_text.insert("1.0", result)
                        status_lbl.config(text=f"Done · Saved to data/summaries/{sum_file.name}", fg=GREEN)
                        gen_btn.config(state="normal", text="✦ Generate Summary")

                    self.root.after(0, on_ok)
                except urllib.error.HTTPError as he:
                    body = he.read().decode("utf-8", errors="ignore")[:400]
                    msg = f"API Error ({he.code}): {body}"
                    one_line = " ".join(msg.split())[:88]
                    self.root.after(0, lambda: (
                        status_lbl.winfo_exists() and status_lbl.config(text=one_line, fg=CORAL),
                        out_text.winfo_exists() and (out_text.delete("1.0", "end"), out_text.insert("1.0", msg)),
                        gen_btn.winfo_exists() and gen_btn.config(state="normal", text="✦ Generate Summary"),
                    ))
                except Exception as ex:
                    msg = str(ex)
                    one_line = " ".join(msg.split())[:88]
                    self.root.after(0, lambda: (
                        status_lbl.winfo_exists() and status_lbl.config(text=one_line, fg=CORAL),
                        out_text.winfo_exists() and (out_text.delete("1.0", "end"), out_text.insert("1.0", msg)),
                        gen_btn.winfo_exists() and gen_btn.config(state="normal", text="✦ Generate Summary"),
                    ))

            threading.Thread(target=bg_call, daemon=True).start()

        gen_btn = self._accent_btn(act, "✦ Generate Summary", run_summary)
        gen_btn.pack(side="right")

    # =========================================================================
    # PAGE 1B: SPEAKING INSIGHTS & ANALYTICS (WPM, Clarity, Language, Apps, Hours)
    # =========================================================================
    def _compute_streak(self, dates_set: set[str]) -> int:
        if not dates_set:
            return 0
        streak = 0
        cur = datetime.now().date()
        if cur.strftime("%Y-%m-%d") not in dates_set:
            cur = cur - timedelta(days=1)
        while cur.strftime("%Y-%m-%d") in dates_set:
            streak += 1
            cur = cur - timedelta(days=1)
        return streak

    def _build_insights_page(self):
        top = tk.Frame(self.main, bg=BG, padx=24, pady=18)
        top.pack(fill="x")
        tk.Label(top, text="Speaking Insights", fg=TEXT, bg=BG, font=("Segoe UI Semibold", 16)).pack(side="left")
        self._dark_btn(top, "Export All CSV", self._export_csv).pack(side="right")

        entries = self.all_entries
        total_words = sum(int(e.get("words", 0)) for e in entries)
        total_sec = sum(float(e.get("audio_sec", 0) or 0) for e in entries)
        total_fillers = sum(int(e.get("fillers", 0) or 0) for e in entries)
        wpm_vals = [int(e.get("wpm", 0)) for e in entries if int(e.get("wpm", 0) or 0) > 0]
        avg_wpm = int(round(sum(wpm_vals) / len(wpm_vals))) if wpm_vals else 0
        max_wpm = max(wpm_vals) if wpm_vals else 0
        streak = self._compute_streak({e.get("date", "") for e in entries if e.get("date")})
        speed_x = f"{(avg_wpm / 40.0):.1f}× vs typing" if avg_wpm else "Speak to measure"
        clarity = round(100.0 * total_words / max(1, total_words + total_fillers), 1) if total_words else 100.0

        # 4 KPI Cards
        kpi_row = tk.Frame(self.main, bg=BG, padx=24)
        kpi_row.pack(fill="x", pady=(0, 14))
        self._kpi_card(kpi_row, "AVG SPEAKING SPEED", f"{avg_wpm} wpm" if avg_wpm else "—", value_color=ACCENT)
        self._kpi_card(kpi_row, "ALL-TIME WORDS", f"{total_words:,}")
        self._kpi_card(kpi_row, "TIME SAVED", time_saved_str(total_words), value_color=GREEN)
        self._kpi_card(kpi_row, "ACTIVE STREAK", f"{streak} day{'s' if streak != 1 else ''}", value_color=AMBER)

        # Two-column middle section
        mid = tk.Frame(self.main, bg=BG, padx=24)
        mid.pack(fill="x", pady=(0, 12))

        # Left card: Pace & Clarity
        pace = tk.Frame(mid, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=14)
        pace.pack(side="left", fill="both", expand=True, padx=(0, 10))
        tk.Label(pace, text="PACE & CLARITY", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 10))

        avg_len = round(total_words / len(entries), 1) if entries else 0
        speak_min = f"{total_sec / 60.0:.1f} min" if total_sec >= 60 else f"{int(round(total_sec))} sec"
        metrics = [
            ("Speed vs Typing", speed_x, GREEN),
            ("Fastest Burst", f"{max_wpm} wpm" if max_wpm else "—", TEXT),
            ("Speaking Clarity", f"{clarity}% ({total_fillers} fillers cleaned)", TEXT),
            ("Total Audio Spoken", speak_min, TEXT_SOFT),
            ("Avg Words / Dictation", f"{avg_len} words", TEXT_SOFT),
        ]
        for k, v, col in metrics:
            r = tk.Frame(pace, bg=SURFACE)
            r.pack(fill="x", pady=3)
            tk.Label(r, text=k, fg=MUTED, bg=SURFACE, font=("Segoe UI", 9)).pack(side="left")
            tk.Label(r, text=v, fg=col, bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="right")

        # Right card: Language Split + Time of Day
        right_col = tk.Frame(mid, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=14)
        right_col.pack(side="left", fill="both", expand=True)
        tk.Label(right_col, text="LANGUAGE SPLIT (EN vs HI)", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 8))

        en_w = sum(int(e.get("words", 0)) for e in entries if not (e.get("lang") or "EN").upper().startswith("HI"))
        hi_w = sum(int(e.get("words", 0)) for e in entries if (e.get("lang") or "").upper().startswith("HI"))
        tot_l = max(1, en_w + hi_w)
        en_pct = int(round(100 * en_w / tot_l)) if (en_w + hi_w) else 0
        hi_pct = 100 - en_pct if (en_w + hi_w) else 0

        bar_c = tk.Canvas(right_col, height=14, bg=SURFACE_2, highlightthickness=0)
        bar_c.pack(fill="x", pady=(0, 6))
        bar_c.update_idletasks()
        bar_c.create_rectangle(0, 0, int(3.0 * en_pct), 14, fill=ACCENT, outline="")
        bar_c.create_rectangle(int(3.0 * en_pct), 0, 300, 14, fill=AMBER if hi_pct else SURFACE_2, outline="")

        l_leg = tk.Frame(right_col, bg=SURFACE)
        l_leg.pack(fill="x", pady=(0, 12))
        tk.Label(l_leg, text=f"● English {en_pct}% ({en_w:,}w)", fg="#93c5fd", bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="left")
        tk.Label(l_leg, text=f"● Hindi {hi_pct}% ({hi_w:,}w)", fg="#fcd34d", bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="right")

        tk.Label(right_col, text="TIME OF DAY", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(4, 6))
        buckets = {"Morning": 0, "Afternoon": 0, "Evening": 0, "Night": 0}
        for e in entries:
            h = e.get("hour")
            if h is None:
                continue
            if 5 <= h < 12:
                buckets["Morning"] += int(e.get("words", 0))
            elif 12 <= h < 17:
                buckets["Afternoon"] += int(e.get("words", 0))
            elif 17 <= h < 21:
                buckets["Evening"] += int(e.get("words", 0))
            else:
                buckets["Night"] += int(e.get("words", 0))
        max_b = max(1, max(buckets.values()))
        for label, val in buckets.items():
            br = tk.Frame(right_col, bg=SURFACE)
            br.pack(fill="x", pady=2)
            tk.Label(br, text=label, fg=MUTED, bg=SURFACE, width=10, anchor="w", font=("Segoe UI", 8)).pack(side="left")
            bg_bar = tk.Frame(br, bg=SURFACE_2, height=8)
            bg_bar.pack(side="left", fill="x", expand=True, padx=6)
            fill_w = max(2, int(130 * val / max_b)) if val else 0
            if fill_w:
                tk.Frame(bg_bar, bg=ACCENT, height=8, width=fill_w).pack(side="left")
            tk.Label(br, text=f"{val}w", fg=TEXT_SOFT, bg=SURFACE, width=6, anchor="e", font=("Segoe UI", 8)).pack(side="right")

        # Bottom card: Top Apps
        apps_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=14)
        apps_card.pack(fill="x", padx=24, pady=(0, 14))
        tk.Label(apps_card, text="TOP APPS YOU DICTATE INTO", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 8))

        app_counts = Counter()
        for e in entries:
            t = (e.get("target") or "Other").strip()
            # Shorten long window titles to the app name (after last " - ")
            short_t = t.split(" - ")[-1][:28] if " - " in t else t[:28]
            app_counts[short_t] += int(e.get("words", 0))
        top_apps = app_counts.most_common(5)
        if not top_apps:
            tk.Label(apps_card, text="Dictate into a few apps to see your breakdown here.", fg=FAINT, bg=SURFACE, font=("Segoe UI", 9)).pack(anchor="w")
        else:
            max_a = max(1, top_apps[0][1])
            for name, wcount in top_apps:
                ar = tk.Frame(apps_card, bg=SURFACE)
                ar.pack(fill="x", pady=3)
                tk.Label(ar, text=name, fg=TEXT_SOFT, bg=SURFACE, width=26, anchor="w", font=("Segoe UI", 9)).pack(side="left")
                bar_bg = tk.Frame(ar, bg=SURFACE_2, height=9)
                bar_bg.pack(side="left", fill="x", expand=True, padx=8)
                tk.Frame(bar_bg, bg=GREEN, height=9, width=max(4, int(260 * wcount / max_a))).pack(side="left")
                tk.Label(ar, text=f"{wcount:,} words", fg=MUTED, bg=SURFACE, width=11, anchor="e", font=("Segoe UI Semibold", 8)).pack(side="right")

    def _export_csv(self):
        if not self.all_entries:
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="tinyflow-history.csv", filetypes=[("CSV files", "*.csv")])
        if not path:
            return
        fields = ["date", "time", "lang", "words", "audio_sec", "wpm", "fillers", "pasted", "target", "text"]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for e in self.all_entries:
                writer.writerow(e)

    # =========================================================================
    # PAGE 2: PERSONAL DICTIONARY (Wispr Flow signature feature!)
    # =========================================================================
    def _build_dictionary_page(self):
        top = tk.Frame(self.main, bg=BG, padx=24, pady=18)
        top.pack(fill="x")
        tk.Label(top, text="Personal Dictionary", fg=TEXT, bg=BG, font=("Segoe UI Semibold", 16)).pack(anchor="w")
        tk.Label(top, text="Automatically fix names, brands, or technical terms right before pasting.", fg=MUTED, bg=BG, font=("Segoe UI", 10)).pack(anchor="w", pady=(3, 0))

        # Add row
        add_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=14)
        add_card.pack(fill="x", padx=24, pady=(0, 14))

        row = tk.Frame(add_card, bg=SURFACE)
        row.pack(fill="x")
        tk.Label(row, text="Heard as:", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="left", padx=(0, 6))
        from_var = tk.StringVar()
        tk.Entry(row, textvariable=from_var, bg=SURFACE_2, fg=TEXT, insertbackground=TEXT, bd=0, highlightthickness=1, highlightbackground=BORDER_HI, width=22, font=("Segoe UI", 10)).pack(side="left", ipady=5, ipadx=8)

        tk.Label(row, text="  →  Replace with:", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="left", padx=(6, 6))
        to_var = tk.StringVar()
        tk.Entry(row, textvariable=to_var, bg=SURFACE_2, fg=TEXT, insertbackground=TEXT, bd=0, highlightthickness=1, highlightbackground=BORDER_HI, width=22, font=("Segoe UI", 10)).pack(side="left", ipady=5, ipadx=8)

        def add_rule():
            a, b = from_var.get().strip(), to_var.get().strip()
            if not a or not b:
                return
            self.cfg = load_config()
            self.cfg.setdefault("dictionary", []).insert(0, {"from": a, "to": b})
            save_config(self.cfg)
            self._show_tab("dictionary")

        self._accent_btn(row, "+ Add", add_rule).pack(side="right")

        # Rules list
        list_wrap = tk.Frame(self.main, bg=BG, padx=24)
        list_wrap.pack(fill="both", expand=True)
        self.cfg = load_config()
        for idx, item in enumerate(self.cfg.get("dictionary", [])):
            r = tk.Frame(list_wrap, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10)
            r.pack(fill="x", pady=4)
            tk.Label(r, text=item.get("from", ""), fg=MUTED, bg=SURFACE, font=("Segoe UI", 10)).pack(side="left")
            tk.Label(r, text="   →   ", fg=ACCENT, bg=SURFACE, font=("Segoe UI Bold", 10)).pack(side="left")
            tk.Label(r, text=item.get("to", ""), fg=TEXT, bg=SURFACE, font=("Segoe UI Semibold", 10)).pack(side="left")

            def remove_rule(i=idx):
                self.cfg = load_config()
                self.cfg["dictionary"].pop(i)
                save_config(self.cfg)
                self._show_tab("dictionary")

            tk.Button(r, text="Remove", command=remove_rule, bg=SURFACE_2, fg=MUTED, activebackground=CORAL_BG, activeforeground=CORAL, bd=0, padx=10, pady=3, cursor="hand2", font=("Segoe UI", 8)).pack(side="right")

    # =========================================================================
    # PAGE 3: VOICE SNIPPETS (Wispr Flow signature feature!)
    # =========================================================================
    def _build_snippets_page(self):
        top = tk.Frame(self.main, bg=BG, padx=24, pady=18)
        top.pack(fill="x")
        tk.Label(top, text="Voice Snippets", fg=TEXT, bg=BG, font=("Segoe UI Semibold", 16)).pack(anchor="w")
        tk.Label(top, text="Say a short trigger phrase (e.g. 'my email' or 'my signoff') and TinyFlow expands it automatically.", fg=MUTED, bg=BG, font=("Segoe UI", 10)).pack(anchor="w", pady=(3, 0))

        add_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=14)
        add_card.pack(fill="x", padx=24, pady=(0, 14))

        r1 = tk.Frame(add_card, bg=SURFACE)
        r1.pack(fill="x", pady=(0, 8))
        tk.Label(r1, text="When I say:", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(side="left", padx=(0, 8))
        trig_var = tk.StringVar()
        tk.Entry(r1, textvariable=trig_var, bg=SURFACE_2, fg=TEXT, insertbackground=TEXT, bd=0, highlightthickness=1, highlightbackground=BORDER_HI, width=28, font=("Segoe UI", 10)).pack(side="left", ipady=5, ipadx=8)

        tk.Label(add_card, text="Expand to:", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 9)).pack(anchor="w", pady=(4, 4))
        exp_box = tk.Text(add_card, height=3, bg=SURFACE_2, fg=TEXT, insertbackground=TEXT, bd=0, highlightthickness=1, highlightbackground=BORDER_HI, padx=8, pady=6, font=("Segoe UI", 10))
        exp_box.pack(fill="x")

        def add_snippet():
            tr = trig_var.get().strip()
            ex = exp_box.get("1.0", "end").strip()
            if not tr or not ex:
                return
            self.cfg = load_config()
            self.cfg.setdefault("snippets", []).insert(0, {"trigger": tr, "expansion": ex})
            save_config(self.cfg)
            self._show_tab("snippets")

        self._accent_btn(add_card, "+ Add Snippet", add_snippet).pack(anchor="e", pady=(10, 0))

        list_wrap = tk.Frame(self.main, bg=BG, padx=24)
        list_wrap.pack(fill="both", expand=True)
        self.cfg = load_config()
        for idx, sn in enumerate(self.cfg.get("snippets", [])):
            c = tk.Frame(list_wrap, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=10)
            c.pack(fill="x", pady=4)
            h = tk.Frame(c, bg=SURFACE)
            h.pack(fill="x")
            tk.Label(h, text=f'⚡ "{sn.get("trigger", "")}"', fg="#fcd34d", bg=AMBER_BG, padx=8, pady=2, font=("Segoe UI Semibold", 9)).pack(side="left")

            def remove_sn(i=idx):
                self.cfg = load_config()
                self.cfg["snippets"].pop(i)
                save_config(self.cfg)
                self._show_tab("snippets")

            tk.Button(h, text="Remove", command=remove_sn, bg=SURFACE_2, fg=MUTED, activebackground=CORAL_BG, activeforeground=CORAL, bd=0, padx=10, pady=3, cursor="hand2", font=("Segoe UI", 8)).pack(side="right")
            tk.Label(c, text=sn.get("expansion", ""), fg=TEXT, bg=SURFACE, justify="left", anchor="w", wraplength=640, font=("Segoe UI", 10)).pack(fill="x", pady=(6, 0))

    # =========================================================================
    # PAGE 4: SETTINGS (Live sync to daemon!)
    # =========================================================================
    def _build_settings_page(self):
        self.cfg = load_config()
        top = tk.Frame(self.main, bg=BG, padx=24, pady=18)
        top.pack(fill="x")
        tk.Label(top, text="Settings", fg=TEXT, bg=BG, font=("Segoe UI Semibold", 16)).pack(anchor="w")
        tk.Label(top, text="Changes take effect immediately on your next Caps Lock press.", fg=MUTED, bg=BG, font=("Segoe UI", 10)).pack(anchor="w", pady=(3, 0))

        # Language Mode
        lang_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=18, pady=14)
        lang_card.pack(fill="x", padx=24, pady=(0, 12))
        tk.Label(lang_card, text="RECOGNITION LANGUAGE", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 8))
        lrow = tk.Frame(lang_card, bg=SURFACE)
        lrow.pack(fill="x")
        modes = [("auto", "Auto (EN / HI)"), ("en", "English"), ("hi", "Hindi"), ("hi-Deva", "हिन्दी Pure")]
        cur_m = self.cfg.get("mode", "auto")
        for key, label in modes:
            active = (key == cur_m)

            def set_m(k=key):
                self.cfg = load_config()
                self.cfg["mode"] = k
                save_config(self.cfg)
                self._show_tab("settings")

            tk.Button(
                lrow, text=label, command=set_m,
                bg=ACCENT if active else SURFACE_2,
                fg="#ffffff" if active else TEXT_SOFT,
                activebackground=ACCENT_DARK if active else SURFACE_HOVER,
                activeforeground="#ffffff",
                bd=0, padx=14, pady=7, cursor="hand2", font=("Segoe UI Semibold", 9),
            ).pack(side="left", padx=(0, 8))

        # Toggles
        tog_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=18, pady=14)
        tog_card.pack(fill="x", padx=24, pady=(0, 12))
        tk.Label(tog_card, text="BEHAVIOR", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 8))

        self._toggle_row(tog_card, "Show Floating Mic Button on Screen", "Keep a draggable 🎙 BOL / ■ Stop pill floating above all apps (or press Ctrl+Shift+B).", "show_floating_mic")
        self._toggle_row(tog_card, "Auto-Paste into Active Text Box", "Pastes directly at your cursor; shows popup if no text box is selected.", "auto_paste")
        self._toggle_row(tog_card, "Clean Filler Words (um, uh, hmm)", "Removes stray filler sounds for cleaner writing.", "clean")

        # Storage & Privacy controls (choose what to store!)
        store_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=18, pady=14)
        store_card.pack(fill="x", padx=24, pady=(0, 12))
        tk.Label(store_card, text="STORAGE & PRIVACY (WHAT TO STORE)", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 8))
        self._toggle_row(store_card, "Save Daily Dictation History", "Store transcripts & WPM insights locally in e:\\tinyasr\\data\\history.jsonl.", "save_history")
        self._toggle_row(store_card, "Track Active App Names", "Record which app (Antigravity, Chrome, etc.) you pasted into.", "track_apps")
        self._toggle_row(store_card, "Save Voice Audio Clips (.wav)", "Keep 16 kHz audio recordings in e:\\tinyasr\\data\\audio\\ (uses disk space).", "save_audio")

        # Phone Mobile Link card
        phone_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=18, pady=12)
        phone_card.pack(fill="x", padx=24, pady=(0, 12))
        tk.Label(phone_card, text="PHONE LINK (ANDROID & IPHONE)", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 6))
        url_file = DATA_DIR / "mobile_url.txt"
        phone_url = url_file.read_text(encoding="utf-8").strip() if url_file.exists() else "Starting mobile tunnel…"
        prow = tk.Frame(phone_card, bg=SURFACE)
        prow.pack(fill="x")
        tk.Label(prow, text=phone_url, fg="#93c5fd", bg=SURFACE, font=("Consolas", 9)).pack(side="left")

        def copy_phone_url():
            if phone_url.startswith("https://"):
                pyperclip.copy(phone_url)
                pbtn.config(text="Copied ✓", fg=GREEN, bg=GREEN_BG)
                self.root.after(1200, lambda: pbtn.winfo_exists() and pbtn.config(text="Copy Phone Link", fg="#ffffff", bg=ACCENT))

        pbtn = self._accent_btn(prow, "Copy Phone Link", copy_phone_url)
        pbtn.pack(side="right")

        # Daemon controls + Shortcuts
        ctrl_card = tk.Frame(self.main, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=18, pady=14)
        ctrl_card.pack(fill="x", padx=24, pady=(0, 12))
        tk.Label(ctrl_card, text="BACKGROUND ENGINE & SHORTCUTS", fg=MUTED, bg=SURFACE, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(0, 8))

        shortcuts = (
            "• Hold Caps Lock       — Push-to-Talk (release to paste)\n"
            "• Double-Tap Caps Lock — Hands-Free mode (single tap to stop)\n"
            "• Ctrl + Shift + B     — Show / Hide floating BOL mic button\n"
            "• Ctrl + Shift + L     — Cycle language anywhere\n"
            "• Shift + Caps Lock    — Normal Windows Caps Lock"
        )
        tk.Label(ctrl_card, text=shortcuts, fg=TEXT_SOFT, bg=SURFACE, justify="left", font=("Consolas", 9)).pack(anchor="w", pady=(0, 12))

        brow = tk.Frame(ctrl_card, bg=SURFACE)
        brow.pack(fill="x")

        def do_restart():
            stop_daemon()
            ensure_daemon_running()
            self.status_txt.config(text="Restarted ✓")
            self.root.after(1500, lambda: self.status_txt.config(text="Caps Lock Active"))

        def do_stop():
            stop_daemon()
            self.status_dot.config(fg=AMBER)
            self.status_txt.config(text="Stopped", fg="#fcd34d")

        self._accent_btn(brow, "Restart Background Engine", do_restart).pack(side="left", padx=(0, 8))
        self._dark_btn(brow, "Stop Engine", do_stop).pack(side="left")

    def _toggle_row(self, parent, title: str, desc: str, key: str):
        row = tk.Frame(parent, bg=SURFACE)
        row.pack(fill="x", pady=6)
        left = tk.Frame(row, bg=SURFACE)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=title, fg=TEXT, bg=SURFACE, font=("Segoe UI Semibold", 10)).pack(anchor="w")
        tk.Label(left, text=desc, fg=MUTED, bg=SURFACE, font=("Segoe UI", 9)).pack(anchor="w")

        val = bool(self.cfg.get(key, True))

        def flip():
            self.cfg = load_config()
            self.cfg[key] = not bool(self.cfg.get(key, True))
            save_config(self.cfg)
            self._show_tab("settings")

        tk.Button(
            row,
            text="ON" if val else "OFF",
            command=flip,
            bg=GREEN_BG if val else SURFACE_2,
            fg=GREEN if val else MUTED,
            activebackground=SURFACE_HOVER,
            activeforeground=TEXT,
            bd=0, width=7, pady=5, cursor="hand2", font=("Segoe UI Bold", 9),
        ).pack(side="right")

    # =========================================================================
    # Helpers & Live Polling
    # =========================================================================
    def _accent_btn(self, parent, text: str, cmd) -> tk.Button:
        return tk.Button(
            parent, text=text, command=cmd,
            bg=ACCENT, fg="#ffffff", activebackground=ACCENT_DARK, activeforeground="#ffffff",
            bd=0, padx=14, pady=6, cursor="hand2", font=("Segoe UI Semibold", 9),
        )

    def _dark_btn(self, parent, text: str, cmd) -> tk.Button:
        return tk.Button(
            parent, text=text, command=cmd,
            bg=SURFACE_2, fg=TEXT_SOFT, activebackground=SURFACE_HOVER, activeforeground=TEXT,
            bd=0, highlightthickness=1, highlightbackground=BORDER,
            padx=12, pady=6, cursor="hand2", font=("Segoe UI Semibold", 9),
        )

    def _refresh_history(self, force: bool = False):
        mtime = HISTORY_FILE.stat().st_mtime if HISTORY_FILE.exists() else 0.0
        if not force and mtime == self.last_mtime:
            return
        self.last_mtime = mtime
        self.all_entries = load_entries()

        # Update sidebar Today's Flow stats
        today = datetime.now().strftime("%Y-%m-%d")
        today_words = sum(int(e.get("words", 0)) for e in self.all_entries if e.get("date") == today)
        self.sb_words.config(text=f"{today_words:,} words")
        self.sb_saved.config(text=f"{time_saved_str(today_words)} saved vs typing")

        if self.current_tab == "history":
            self._render_date_pills()
            self._render_history_cards()

    def _poll(self):
        self._refresh_history(force=False)
        self.root.after(1500, self._poll)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    ensure_daemon_running()
    TinyFlowApp().run()
