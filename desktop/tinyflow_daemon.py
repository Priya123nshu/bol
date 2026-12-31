"""
TinyFlow Native Background Daemon (Zero Browser, Zero Website, Zero Extra Dependencies)
- Runs silently in the Windows background (uses native winmm.dll mic + headless Node.js TinyASR WASM)
- Hold Caps Lock: Push-to-Talk -> pastes directly at your cursor on release
- Double-Tap Caps Lock: Hands-Free -> single-tap Caps Lock to stop & paste
- Ctrl+Shift+L: Cycle language (Auto EN/HI -> English -> Hindi -> Hindi Pure Devanagari)
- Shift+Caps Lock: Normal Windows Caps Lock
"""
import array
import ctypes
from ctypes import wintypes
from datetime import datetime
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import traceback
import wave
from pathlib import Path

import pyperclip

DAEMON_DIR = Path(__file__).resolve().parent
ROOT_DIR = DAEMON_DIR.parent
DATA_DIR = ROOT_DIR / "data"
HISTORY_FILE = DATA_DIR / "history.jsonl"
CONFIG_FILE = DATA_DIR / "config.json"
WORKER_JS = DAEMON_DIR / "asr_worker.mjs"

DEFAULT_CONFIG = {
    "mode": "auto",
    "clean": True,
    "auto_paste": True,
    "save_history": True,
    "track_apps": True,
    "save_audio": False,
    "show_floating_mic": True,
    "dictionary": [
        {"from": "anti gravity", "to": "Antigravity"},
        {"from": "whisper flow", "to": "Wispr Flow"},
        {"from": "westerflow", "to": "Wispr Flow"},
        {"from": "tiny flow", "to": "TinyFlow"},
    ],
    "snippets": [
        {"trigger": "my signoff", "expansion": "Best regards,\nYour Name"},
    ],
}


def load_config() -> dict:
    try:
        if not CONFIG_FILE.exists():
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
            return dict(DEFAULT_CONFIG)
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        merged = dict(DEFAULT_CONFIG)
        merged.update(cfg)
        return merged
    except Exception:
        return dict(DEFAULT_CONFIG)


def apply_dictionary_and_snippets(text: str, cfg: dict) -> str:
    import re
    out = text.strip()
    # 1) Exact or phrase snippet triggers (case-insensitive)
    for sn in cfg.get("snippets", []):
        trig = (sn.get("trigger") or "").strip()
        exp = sn.get("expansion") or ""
        if not trig or not exp:
            continue
        if out.lower().strip(".,!? ") == trig.lower():
            return exp
        out = re.sub(rf"\b{re.escape(trig)}\b", lambda _: exp, out, flags=re.IGNORECASE)
    # 2) Custom dictionary word/phrase replacements (case-insensitive)
    for item in cfg.get("dictionary", []):
        src = (item.get("from") or "").strip()
        dst = (item.get("to") or "").strip()
        if not src or not dst:
            continue
        out = re.sub(rf"\b{re.escape(src)}\b", lambda _: dst, out, flags=re.IGNORECASE)
    return out.strip()

# --- Win32 APIs ---
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
winmm = ctypes.windll.winmm
ole32 = ctypes.windll.ole32

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
# Non-HGLOBAL GDI/owner-display formats (Windows auto-synthesizes CF_BITMAP from CF_DIB/CF_DIBV5)
_NON_HGLOBAL_FORMATS = {2, 3, 9, 14, 0x80, 0x81, 0x82, 0x83, 0x8E}

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
user32.EnumClipboardFormats.restype = wintypes.UINT
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD

kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
kernel32.GlobalFree.restype = ctypes.c_void_p

UIA_EditControlTypeId = 50004
UIA_ComboBoxControlTypeId = 50003
UIA_DocumentControlTypeId = 50030
UIA_PaneControlTypeId = 50033
UIA_IsValuePatternAvailablePropertyId = 30043
UIA_ValueIsReadOnlyPropertyId = 30046
UIA_IsTextPattern2AvailablePropertyId = 30119
UIA_IsTextEditPatternAvailablePropertyId = 30129
DESKTOP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "NotifyIconOverflowWindow", "Shell_SecondaryTrayWnd"}
EXPLORER_CLASSES = {"CabinetWClass", "ExploreWClass"}


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


class VARIANT_BOOL_STRUCT(ctypes.Structure):
    _fields_ = [
        ("vt", wintypes.WORD),
        ("wReserved1", wintypes.WORD),
        ("wReserved2", wintypes.WORD),
        ("wReserved3", wintypes.WORD),
        ("val", ctypes.c_longlong),
        ("pad", ctypes.c_longlong),
    ]


def _make_guid(s: str) -> GUID:
    g = GUID()
    ole32.CLSIDFromString(s, ctypes.byref(g))
    return g


def _get_window_title(hwnd: int) -> str:
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def save_wav_clip(audio_f32: array.array, entry_id: int) -> str:
    try:
        audio_dir = DATA_DIR / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        out_path = audio_dir / f"{entry_id}.wav"
        pcm16 = array.array("h", (max(-32768, min(32767, int(s * 32767))) for s in audio_f32))
        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm16.tobytes())
        return str(out_path)
    except Exception:
        traceback.print_exc()
        return ""


def save_history_entry(
    text: str,
    lang: str,
    ms: int,
    pasted: bool,
    target: str,
    audio_sec: float = 0.0,
    fillers: int = 0,
    audio_f32: array.array | None = None,
    cfg: dict | None = None,
):
    try:
        cfg = cfg or {}
        if not cfg.get("save_history", True):
            return
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        entry_id = int(time.time() * 1000)
        words = len(text.split())
        wpm = int(round(words / (audio_sec / 60.0))) if audio_sec >= 0.4 and words > 0 else 0
        wpm = min(wpm, 320)  # Clamp outlier bursts on <0.5s clips
        audio_path = save_wav_clip(audio_f32, entry_id) if (cfg.get("save_audio", False) and audio_f32) else ""
        stored_target = (target or ("Active App" if pasted else "Popup")) if cfg.get("track_apps", True) else ("App" if pasted else "Popup")
        entry = {
            "id": entry_id,
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%I:%M %p").lstrip("0"),
            "hour": now.hour,
            "ts": now.isoformat(timespec="seconds"),
            "lang": lang or "EN",
            "ms": int(ms or 0),
            "audio_sec": round(audio_sec, 2),
            "wpm": wpm,
            "fillers": int(fillers),
            "pasted": bool(pasted),
            "target": stored_target,
            "words": words,
            "audio_file": audio_path,
            "text": text,
        }
        with open(HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        traceback.print_exc()


def _get_class_name(hwnd: int) -> str:
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def is_text_input_focused() -> bool:
    """Return True if an editable text box / caret is currently focused in Windows."""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        if _get_class_name(hwnd) in DESKTOP_CLASSES:
            return False

        # 1) Fast Win32 caret check (Notepad, Word, classic Win32 text fields)
        tid = user32.GetWindowThreadProcessId(hwnd, None)
        gti = GUITHREADINFO()
        gti.cbSize = ctypes.sizeof(GUITHREADINFO)
        if user32.GetGUIThreadInfo(tid, ctypes.byref(gti)) and gti.hwndCaret:
            return True

        # 2) Windows UI Automation focused element check (Chrome, Antigravity, VS Code, Electron, UWP)
        ole32.CoInitialize(None)
        clsid = _make_guid("{ff48dba4-60ef-4201-aa87-54103eef594e}")
        iid = _make_guid("{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}")
        uia = ctypes.c_void_p()
        if ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(uia)) != 0 or not uia.value:
            return True  # Fallback: allow paste if UIA unavailable

        try:
            vtbl = ctypes.cast(ctypes.cast(uia, ctypes.POINTER(ctypes.c_void_p)).contents, ctypes.POINTER(ctypes.c_void_p))
            get_focused = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(vtbl[8])
            release_uia = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtbl[2])

            elem = ctypes.c_void_p()
            if get_focused(uia, ctypes.byref(elem)) != 0 or not elem.value:
                release_uia(uia)
                return False

            ev = ctypes.cast(ctypes.cast(elem, ctypes.POINTER(ctypes.c_void_p)).contents, ctypes.POINTER(ctypes.c_void_p))
            get_ctrl_type = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))(ev[21])
            get_prop = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(VARIANT_BOOL_STRUCT))(ev[10])
            release_elem = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(ev[2])

            ct = ctypes.c_int(0)
            get_ctrl_type(elem, ctypes.byref(ct))

            def _bool_prop(prop_id: int) -> bool:
                var = VARIANT_BOOL_STRUCT()
                return get_prop(elem, prop_id, ctypes.byref(var)) == 0 and var.vt == 11 and (var.val & 0xFFFF) != 0

            cls_name = _get_class_name(hwnd)
            editable = False
            if ct.value in (UIA_EditControlTypeId, UIA_ComboBoxControlTypeId):
                editable = not _bool_prop(UIA_ValueIsReadOnlyPropertyId)
            elif _bool_prop(UIA_IsTextEditPatternAvailablePropertyId) or _bool_prop(UIA_IsTextPattern2AvailablePropertyId):
                editable = not _bool_prop(UIA_ValueIsReadOnlyPropertyId)
            elif ct.value == UIA_DocumentControlTypeId and _bool_prop(UIA_IsValuePatternAvailablePropertyId):
                editable = not _bool_prop(UIA_ValueIsReadOnlyPropertyId)
            elif ct.value == UIA_PaneControlTypeId and cls_name not in EXPLORER_CLASSES and _get_window_title(hwnd):
                # WebView2 / UWP / Electron chat apps (e.g. WhatsApp Desktop) expose their input surface as Pane (50033)
                editable = True

            release_elem(elem)
            release_uia(uia)
            if not editable:
                print(f"[BOL] No editable box detected (ct={ct.value}, title={_get_window_title(hwnd)!r})", flush=True)
            return editable
        except Exception:
            return False
    except Exception:
        return True

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_HOTKEY = 0x0312
LLKHF_INJECTED = 0x10

MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
HOTKEY_LANG_ID = 2
HOTKEY_PILL_ID = 3
VK_L = 0x4C
VK_B = 0x42

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_CAPITAL = 0x14
VK_V = 0x56

HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class _INPUTunion(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUTunion)]


user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL

# --- Native Windows winmm.dll WaveIn (16 kHz, 16-bit mono PCM) ---
WAVE_MAPPER = 0xFFFFFFFF
WAVE_FORMAT_PCM = 1
WHDR_DONE = 0x00000001
CALLBACK_NULL = 0x00000000


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wintypes.WORD),
        ("nChannels", wintypes.WORD),
        ("nSamplesPerSec", wintypes.DWORD),
        ("nAvgBytesPerSec", wintypes.DWORD),
        ("nBlockAlign", wintypes.WORD),
        ("wBitsPerSample", wintypes.WORD),
        ("cbSize", wintypes.WORD),
    ]


class WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.c_char_p),
        ("dwBufferLength", wintypes.DWORD),
        ("dwBytesRecorded", wintypes.DWORD),
        ("dwUser", ctypes.c_size_t),
        ("dwFlags", wintypes.DWORD),
        ("dwLoops", wintypes.DWORD),
        ("lpNext", ctypes.c_void_p),
        ("reserved", ctypes.c_size_t),
    ]


winmm.waveInOpen.argtypes = [
    ctypes.POINTER(ctypes.c_void_p), wintypes.UINT, ctypes.POINTER(WAVEFORMATEX),
    ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD,
]
winmm.waveInOpen.restype = wintypes.UINT
winmm.waveInPrepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), wintypes.UINT]
winmm.waveInUnprepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), wintypes.UINT]
winmm.waveInAddBuffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), wintypes.UINT]
winmm.waveInStart.argtypes = [ctypes.c_void_p]
winmm.waveInStop.argtypes = [ctypes.c_void_p]
winmm.waveInReset.argtypes = [ctypes.c_void_p]
winmm.waveInClose.argtypes = [ctypes.c_void_p]


class WinMMRecorder:
    """Zero-dependency native Windows 16 kHz mono PCM microphone recorder."""
    def __init__(self, sample_rate: int = 16000, chunk_ms: int = 50):
        self.sample_rate = sample_rate
        self.chunk_bytes = int(sample_rate * 2 * chunk_ms / 1000)  # 1600 bytes = 800 samples
        self._lock = threading.Lock()
        self._active = False
        self._thread: threading.Thread | None = None
        self._pcm_bytes = bytearray()

    def start(self):
        with self._lock:
            if self._active:
                return
            self._active = True
            self._pcm_bytes = bytearray()
            self._thread = threading.Thread(target=self._record_loop, daemon=True)
            self._thread.start()

    def _record_loop(self):
        hwi = ctypes.c_void_p()
        wfx = WAVEFORMATEX(
            wFormatTag=WAVE_FORMAT_PCM,
            nChannels=1,
            nSamplesPerSec=self.sample_rate,
            nAvgBytesPerSec=self.sample_rate * 2,
            nBlockAlign=2,
            wBitsPerSample=16,
            cbSize=0,
        )
        rc = winmm.waveInOpen(ctypes.byref(hwi), WAVE_MAPPER, ctypes.byref(wfx), 0, 0, CALLBACK_NULL)
        if rc != 0:
            print(f"[TinyFlow] waveInOpen failed: {rc}", flush=True)
            self._active = False
            return

        num_bufs = 6
        raw_bufs = [ctypes.create_string_buffer(self.chunk_bytes) for _ in range(num_bufs)]
        hdrs = []
        for b in raw_bufs:
            h = WAVEHDR(lpData=ctypes.cast(b, ctypes.c_char_p), dwBufferLength=self.chunk_bytes)
            winmm.waveInPrepareHeader(hwi, ctypes.byref(h), ctypes.sizeof(WAVEHDR))
            winmm.waveInAddBuffer(hwi, ctypes.byref(h), ctypes.sizeof(WAVEHDR))
            hdrs.append((b, h))

        winmm.waveInStart(hwi)
        try:
            while self._active:
                got_any = False
                for b, h in hdrs:
                    if h.dwFlags & WHDR_DONE:
                        got_any = True
                        if h.dwBytesRecorded > 0:
                            self._pcm_bytes.extend(b.raw[: h.dwBytesRecorded])
                        h.dwFlags &= ~WHDR_DONE
                        h.dwBytesRecorded = 0
                        if self._active:
                            winmm.waveInAddBuffer(hwi, ctypes.byref(h), ctypes.sizeof(WAVEHDR))
                if not got_any:
                    time.sleep(0.01)
        finally:
            winmm.waveInStop(hwi)
            winmm.waveInReset(hwi)
            # Drain any partially recorded buffer on stop
            for b, h in hdrs:
                if h.dwBytesRecorded > 0:
                    self._pcm_bytes.extend(b.raw[: h.dwBytesRecorded])
                winmm.waveInUnprepareHeader(hwi, ctypes.byref(h), ctypes.sizeof(WAVEHDR))
            winmm.waveInClose(hwi)

    def stop(self) -> array.array:
        with self._lock:
            self._active = False
            t = self._thread
            self._thread = None
        if t and t.is_alive():
            t.join(timeout=1.0)
        # Convert 16-bit signed PCM -> float32 in [-1.0, 1.0]
        raw = bytes(self._pcm_bytes)
        n = len(raw) // 2
        if n == 0:
            return array.array("f")
        samples_i16 = array.array("h")
        samples_i16.frombytes(raw[: n * 2])
        inv = 1.0 / 32768.0
        return array.array("f", (s * inv for s in samples_i16))


_clipboard_lock = threading.Lock()


def _open_clipboard_with_retry(attempts: int = 12, delay: float = 0.015) -> bool:
    for _ in range(attempts):
        if user32.OpenClipboard(None):
            return True
        time.sleep(delay)
    return False


def _save_clipboard_snapshot() -> list[tuple[int, bytes]] | None:
    """Capture all HGLOBAL-backed clipboard formats (text, rich text, HTML, images, files)."""
    if not _open_clipboard_with_retry():
        return None
    snapshot: list[tuple[int, bytes]] = []
    try:
        fmt = user32.EnumClipboardFormats(0)
        while fmt:
            if fmt not in _NON_HGLOBAL_FORMATS:
                handle = user32.GetClipboardData(fmt)
                if handle:
                    size = kernel32.GlobalSize(handle)
                    if size > 0:
                        ptr = kernel32.GlobalLock(handle)
                        if ptr:
                            try:
                                snapshot.append((fmt, ctypes.string_at(ptr, size)))
                            finally:
                                kernel32.GlobalUnlock(handle)
            fmt = user32.EnumClipboardFormats(fmt)
    finally:
        user32.CloseClipboard()
    return snapshot


def _set_clipboard_unicode(text: str) -> int:
    """Write UTF-16LE text to the Windows clipboard and return the new sequence number."""
    encoded = text.encode("utf-16-le") + b"\x00\x00"
    if not _open_clipboard_with_retry():
        raise RuntimeError("Could not open Windows clipboard to write transcript")
    try:
        user32.EmptyClipboard()
        hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
        if not hmem:
            raise MemoryError("GlobalAlloc failed")
        ptr = kernel32.GlobalLock(hmem)
        if not ptr:
            kernel32.GlobalFree(hmem)
            raise RuntimeError("GlobalLock failed")
        try:
            ctypes.memmove(ptr, encoded, len(encoded))
        finally:
            kernel32.GlobalUnlock(hmem)
        if not user32.SetClipboardData(CF_UNICODETEXT, hmem):
            kernel32.GlobalFree(hmem)
            raise RuntimeError("SetClipboardData failed")
    finally:
        user32.CloseClipboard()
    return int(user32.GetClipboardSequenceNumber())


def _restore_clipboard_snapshot(snapshot: list[tuple[int, bytes]] | None, expected_seq: int | None):
    """Restore saved clipboard formats only if nothing else changed the clipboard in the meantime."""
    if snapshot is None:
        return
    if expected_seq is not None and int(user32.GetClipboardSequenceNumber()) != expected_seq:
        return
    if not _open_clipboard_with_retry():
        return
    try:
        user32.EmptyClipboard()
        for fmt, data in snapshot:
            if not data:
                continue
            hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not hmem:
                continue
            ptr = kernel32.GlobalLock(hmem)
            if not ptr:
                kernel32.GlobalFree(hmem)
                continue
            try:
                ctypes.memmove(ptr, data, len(data))
            finally:
                kernel32.GlobalUnlock(hmem)
            if not user32.SetClipboardData(fmt, hmem):
                kernel32.GlobalFree(hmem)
    finally:
        user32.CloseClipboard()


def paste_at_cursor(text: str):
    """Save clipboard (all formats), paste transcript with Ctrl+V, then restore original clipboard."""
    with _clipboard_lock:
        snapshot = _save_clipboard_snapshot()
        expected_seq: int | None = None
        try:
            expected_seq = _set_clipboard_unicode(text)
            time.sleep(0.05)
            extra = ctypes.pointer(wintypes.ULONG(0))
            scan_ctrl = user32.MapVirtualKeyW(VK_CONTROL, 0)
            scan_v = user32.MapVirtualKeyW(VK_V, 0)
            down = (INPUT * 2)(
                INPUT(type=INPUT_KEYBOARD, union=_INPUTunion(ki=KEYBDINPUT(VK_CONTROL, scan_ctrl, 0, 0, extra))),
                INPUT(type=INPUT_KEYBOARD, union=_INPUTunion(ki=KEYBDINPUT(VK_V, scan_v, 0, 0, extra))),
            )
            up = (INPUT * 2)(
                INPUT(type=INPUT_KEYBOARD, union=_INPUTunion(ki=KEYBDINPUT(VK_V, scan_v, KEYEVENTF_KEYUP, 0, extra))),
                INPUT(type=INPUT_KEYBOARD, union=_INPUTunion(ki=KEYBDINPUT(VK_CONTROL, scan_ctrl, KEYEVENTF_KEYUP, 0, extra))),
            )
            user32.SendInput(2, ctypes.byref(down), ctypes.sizeof(INPUT))
            time.sleep(0.025)
            user32.SendInput(2, ctypes.byref(up), ctypes.sizeof(INPUT))
            # Give the target app time to read the pasted clipboard before restoring
            time.sleep(0.25)
        finally:
            _restore_clipboard_snapshot(snapshot, expected_seq)


class FloatingHUD:
    """Non-focus-stealing floating BOL mic/stop pill + Wispr Flow-style fallback transcript popup."""
    def __init__(self, on_toggle_record=None, on_hide_dock=None):
        self._q: queue.Queue = queue.Queue()
        self.on_toggle_record = on_toggle_record
        self.on_hide_dock = on_hide_dock
        self.dock_visible = True
        self.ok = False

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def show(self, text: str, color: str = "#ff4d3d", auto_hide_ms: int = 0, recording: bool = False):
        self._q.put(("show", text, color, auto_hide_ms, recording))

    def set_dock_visible(self, visible: bool):
        self.dock_visible = bool(visible)
        self._q.put(("dock_vis", "", "", 0, self.dock_visible))

    def show_popup(self, text: str, lang: str = ""):
        self._q.put(("popup", text, lang, 0, False))

    def hide_popup(self):
        self._q.put(("hide_popup", "", "", 0, False))

    def hide(self):
        self._q.put(("hide", "", "", 0, False))

    def _run(self):
        try:
            root = tk.Tk()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-alpha", 0.96)
            root.configure(bg="#111318")

            frame = tk.Frame(root, bg="#111318", highlightbackground="#323848", highlightthickness=1, padx=10, pady=7)
            frame.pack()

            # Drag handle
            drag_lbl = tk.Label(frame, text="⋮⋮", fg="#5d6577", bg="#111318", cursor="fleur", font=("Segoe UI", 9, "bold"))
            drag_lbl.pack(side="left", padx=(0, 6))

            # Clickable Mic / Stop button (never steals focus from WhatsApp or other apps!)
            action_btn = tk.Label(
                frame, text="🎙 BOL", fg="#ffffff", bg="#2563eb",
                padx=11, pady=3, cursor="hand2", font=("Segoe UI Semibold", 9),
            )
            action_btn.pack(side="left", padx=(0, 8))

            dot = tk.Label(frame, text="●", fg="#22c55e", bg="#111318", font=("Segoe UI", 10, "bold"))
            dot.pack(side="left", padx=(0, 5))

            lbl = tk.Label(frame, text="Ready", fg="#f3f1ea", bg="#111318", font=("Segoe UI Semibold", 9))
            lbl.pack(side="left", padx=(0, 8))

            close_lbl = tk.Label(
                frame, text="✕", fg="#8c92a2", bg="#111318",
                padx=5, pady=1, cursor="hand2", font=("Segoe UI", 9, "bold"),
            )
            close_lbl.pack(side="left")

            # Dragging support
            drag_pos = {"x": 0, "y": 0, "custom": False}

            def start_drag(ev):
                drag_pos["x"] = ev.x_root - root.winfo_x()
                drag_pos["y"] = ev.y_root - root.winfo_y()

            def do_drag(ev):
                drag_pos["custom"] = True
                nx = ev.x_root - drag_pos["x"]
                ny = ev.y_root - drag_pos["y"]
                root.geometry(f"+{nx}+{ny}")

            drag_lbl.bind("<ButtonPress-1>", start_drag)
            drag_lbl.bind("<B1-Motion>", do_drag)
            lbl.bind("<ButtonPress-1>", start_drag)
            lbl.bind("<B1-Motion>", do_drag)

            def on_action_click(_ev):
                if self.on_toggle_record:
                    threading.Thread(target=self.on_toggle_record, daemon=True).start()

            def on_close_click(_ev):
                self.dock_visible = False
                root.withdraw()
                if self.on_hide_dock:
                    threading.Thread(target=self.on_hide_dock, daemon=True).start()

            action_btn.bind("<Button-1>", on_action_click)
            close_lbl.bind("<Button-1>", on_close_click)

            root.update_idletasks()
            hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)

            # --- Fallback Transcript Popup Card (shown when no text box is focused) ---
            pop = tk.Toplevel(root)
            pop.overrideredirect(True)
            pop.attributes("-topmost", True)
            pop.attributes("-alpha", 0.97)
            pop.configure(bg="#14161c")
            pop.withdraw()

            pop_outer = tk.Frame(pop, bg="#14161c", highlightbackground="#383e4f", highlightthickness=1, padx=16, pady=12)
            pop_outer.pack(fill="both", expand=True)

            pop_head = tk.Frame(pop_outer, bg="#14161c")
            pop_head.pack(fill="x", pady=(0, 8))

            pop_title = tk.Label(pop_head, text="BOL · Copied to clipboard", fg="#8c92a2", bg="#14161c", font=("Segoe UI Semibold", 9))
            pop_title.pack(side="left")

            pop_close = tk.Button(
                pop_head, text="✕", command=pop.withdraw,
                bg="#14161c", fg="#8c92a2", activeforeground="#f3f1ea", activebackground="#232733",
                bd=0, padx=6, pady=0, cursor="hand2", font=("Segoe UI", 9, "bold"),
            )
            pop_close.pack(side="right")

            pop_text = tk.Text(
                pop_outer, width=48, height=4, wrap="word",
                bg="#1b1e26", fg="#f3f1ea", insertbackground="#f3f1ea",
                selectbackground="#2f6fde", bd=0, highlightthickness=1, highlightbackground="#282d3a",
                padx=10, pady=8, font=("Segoe UI", 10),
            )
            pop_text.pack(fill="both", expand=True)

            pop_foot = tk.Frame(pop_outer, bg="#14161c")
            pop_foot.pack(fill="x", pady=(10, 0))

            pop_hint = tk.Label(pop_foot, text="No text box selected — ready to paste", fg="#6b7280", bg="#14161c", font=("Segoe UI", 9))
            pop_hint.pack(side="left")

            current_pop_text = [""]

            def do_copy():
                pyperclip.copy(current_pop_text[0])
                copy_btn.config(text="Copied ✓", bg="#166534", fg="#dcfce7")
                pop.after(900, pop.withdraw)

            copy_btn = tk.Button(
                pop_foot, text="Copy", command=do_copy,
                bg="#2f6fde", fg="#ffffff", activebackground="#255cc0", activeforeground="#ffffff",
                bd=0, padx=14, pady=4, cursor="hand2", font=("Segoe UI Semibold", 9),
            )
            copy_btn.pack(side="right")

            pop.bind("<Escape>", lambda e: pop.withdraw())

            self.ok = True
            hide_after_id = [None]

            def place_pill():
                root.update_idletasks()
                if not drag_pos["custom"]:
                    w = root.winfo_reqwidth()
                    h = root.winfo_reqheight()
                    sw = root.winfo_screenwidth()
                    sh = root.winfo_screenheight()
                    root.geometry(f"{w}x{h}+{(sw - w) // 2}+{sh - h - 72}")

            def set_idle_appearance():
                action_btn.config(text="🎙 BOL", bg="#2563eb", fg="#ffffff")
                frame.config(highlightbackground="#323848")
                dot.config(fg="#22c55e")
                lbl.config(text="Ready")
                if self.dock_visible:
                    place_pill()
                    root.deiconify()
                    user32.SetWindowPos(
                        hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
                    )
                else:
                    root.withdraw()

            def place_popup():
                pop.update_idletasks()
                w = pop.winfo_reqwidth()
                h = pop.winfo_reqheight()
                sw = pop.winfo_screenwidth()
                sh = pop.winfo_screenheight()
                pop.geometry(f"{w}x{h}+{(sw - w) // 2}+{sh - h - 120}")

            # Initial visibility from config
            if self.dock_visible:
                set_idle_appearance()
            else:
                root.withdraw()

            def poll():
                try:
                    while True:
                        cmd, text, color, auto_ms, flag = self._q.get_nowait()
                        if hide_after_id[0] is not None:
                            root.after_cancel(hide_after_id[0])
                            hide_after_id[0] = None
                        if cmd == "hide":
                            set_idle_appearance()
                        elif cmd == "dock_vis":
                            self.dock_visible = bool(flag)
                            set_idle_appearance()
                        elif cmd == "hide_popup":
                            pop.withdraw()
                        elif cmd == "show":
                            if flag:
                                action_btn.config(text="■ Stop", bg="#ff4d3d", fg="#ffffff")
                                frame.config(highlightbackground="#ff4d3d")
                            else:
                                action_btn.config(text="🎙 BOL", bg="#2563eb", fg="#ffffff")
                                frame.config(highlightbackground="#323848")
                            dot.config(fg=color)
                            lbl.config(text=text)
                            place_pill()
                            root.deiconify()
                            user32.SetWindowPos(
                                hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
                            )
                            if auto_ms > 0:
                                hide_after_id[0] = root.after(auto_ms, set_idle_appearance)
                        elif cmd == "popup":
                            set_idle_appearance()
                            current_pop_text[0] = text
                            lang_tag = f" · {color}" if color else ""
                            pop_title.config(text=f"BOL{lang_tag} · Copied to clipboard")
                            copy_btn.config(text="Copy", bg="#2f6fde", fg="#ffffff")
                            lines = max(2, min(8, (len(text) // 46) + text.count("\n") + 1))
                            pop_text.config(height=lines)
                            pop_text.delete("1.0", "end")
                            pop_text.insert("1.0", text)
                            place_popup()
                            pop.deiconify()
                            pop.lift()
                except queue.Empty:
                    pass
                root.after(30, poll)

            root.after(30, poll)
            root.mainloop()
        except Exception:
            traceback.print_exc()


class AsrEngine:
    """Persistent headless Node.js TinyASR WASM worker (English + Hindi + Auto-detect)."""
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.ready = threading.Event()
        self._lock = threading.Lock()
        self._req_id = 0
        self._pending: dict[int, tuple[threading.Event, dict]] = {}

    def start(self):
        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        node_bin = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
        self.proc = subprocess.Popen(
            [node_bin, str(WORKER_JS)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            creationflags=creation_flags,
        )
        threading.Thread(target=self._reader_loop, daemon=True).start()
        threading.Thread(target=self._stderr_loop, daemon=True).start()

    def _stderr_loop(self):
        assert self.proc and self.proc.stderr
        for line in self.proc.stderr:
            if line.strip():
                print("[ASR stderr]", line.strip(), flush=True)

    def _reader_loop(self):
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except Exception:
                continue
            t = msg.get("type")
            if t == "ready":
                print(f"[TinyFlow] TinyASR engine ready in {msg.get('ms')} ms (EN + HI loaded)", flush=True)
                self.ready.set()
            elif t in ("result", "error"):
                rid = msg.get("id")
                with self._lock:
                    entry = self._pending.pop(rid, None)
                if entry:
                    ev, box = entry
                    box.update(msg)
                    ev.set()

    def transcribe(self, audio_f32: array.array, mode: str = "auto", clean: bool = True) -> dict:
        if not self.ready.wait(timeout=20.0):
            return {"error": "ASR engine still loading"}
        if not self.proc or not self.proc.stdin:
            return {"error": "ASR engine not running"}

        tmp_path = os.path.join(tempfile.gettempdir(), f"tinyflow_{os.getpid()}_{time.time_ns()}.f32")
        try:
            with open(tmp_path, "wb") as f:
                f.write(audio_f32.tobytes())
            ev = threading.Event()
            box: dict = {}
            with self._lock:
                self._req_id += 1
                rid = self._req_id
                self._pending[rid] = (ev, box)
                payload = json.dumps({"id": rid, "pcm_path": tmp_path, "mode": mode, "clean": clean}) + "\n"
                self.proc.stdin.write(payload)
                self.proc.stdin.flush()
            ev.wait(timeout=60.0)
            return box
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


MODES = [
    ("auto", "Auto (EN / HI)"),
    ("en", "English"),
    ("hi", "Hindi"),
    ("hi-Deva", "हिन्दी Pure"),
]


class TinyFlowDaemon:
    def __init__(self):
        self.mode_idx = 0
        self.clean = True
        cfg = load_config()
        self.hud = FloatingHUD(on_toggle_record=self.toggle_click_record, on_hide_dock=self._on_dock_hidden)
        self.hud.dock_visible = bool(cfg.get("show_floating_mic", True))
        self.asr = AsrEngine()
        self.mic = WinMMRecorder()

        self._caps_lock = threading.Lock()
        self._caps_state = "IDLE"
        self._caps_down = False
        self._caps_down_at = 0.0
        self._caps_timer: threading.Timer | None = None
        self._hook_proc = None
        self._hook_handle = None
        self._last_cfg_mtime = 0.0

    def _on_dock_hidden(self):
        try:
            cfg = load_config()
            cfg["show_floating_mic"] = False
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def toggle_floating_pill(self):
        cfg = load_config()
        new_vis = not bool(cfg.get("show_floating_mic", True))
        cfg["show_floating_mic"] = new_vis
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except Exception:
            pass
        self.hud.set_dock_visible(new_vis)

    def toggle_click_record(self):
        """Start or stop recording from clicking the floating BOL Mic / Stop button."""
        with self._caps_lock:
            if self._caps_state == "IDLE":
                self._sync_mode_from_config()
                self._caps_state = "HANDS_FREE"
                self.hud.hide_popup()
                self.hud.show(f"Recording ({self.mode_label})…", "#ff4d3d", recording=True)
                threading.Thread(target=self.mic.start, daemon=True).start()
            else:
                if self._caps_timer:
                    self._caps_timer.cancel()
                    self._caps_timer = None
                self._caps_state = "IDLE"
                self.hud.show("Transcribing…", "#f59e0b", recording=False)
                threading.Thread(target=self._finish_capture, args=(False,), daemon=True).start()

    def _watch_config_loop(self):
        while True:
            try:
                if CONFIG_FILE.exists():
                    mt = CONFIG_FILE.stat().st_mtime
                    if mt != self._last_cfg_mtime:
                        self._last_cfg_mtime = mt
                        cfg = load_config()
                        vis = bool(cfg.get("show_floating_mic", True))
                        if vis != self.hud.dock_visible:
                            self.hud.set_dock_visible(vis)
            except Exception:
                pass
            time.sleep(1.0)

    @property
    def mode(self) -> str:
        return MODES[self.mode_idx][0]

    @property
    def mode_label(self) -> str:
        return MODES[self.mode_idx][1]

    def cycle_language(self):
        cfg = load_config()
        cur = cfg.get("mode", self.mode)
        idx = next((i for i, (k, _) in enumerate(MODES) if k == cur), self.mode_idx)
        self.mode_idx = (idx + 1) % len(MODES)
        cfg["mode"] = self.mode
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except Exception:
            pass
        print(f"[TinyFlow] Language switched to: {self.mode_label}", flush=True)
        self.hud.show(f"Language: {self.mode_label}", "#22c55e", auto_hide_ms=1300)

    def _sync_mode_from_config(self) -> dict:
        cfg = load_config()
        m = cfg.get("mode", "auto")
        for i, (k, _) in enumerate(MODES):
            if k == m:
                self.mode_idx = i
                break
        self.clean = bool(cfg.get("clean", True))
        return cfg

    def _finish_capture(self, cancel: bool = False):
        audio = self.mic.stop()
        if cancel or len(audio) < 3200:  # < 0.2s
            self.hud.hide()
            return

        def worker():
            try:
                cfg = self._sync_mode_from_config()
                audio_sec = len(audio) / 16000.0
                # Transcribe raw first so we can count filler words accurately
                res = self.asr.transcribe(audio, mode=self.mode, clean=False)
                raw_text = (res.get("text") or "").strip()
                if not raw_text:
                    self.hud.show("No speech heard", "#8c92a2", auto_hide_ms=900)
                    return
                fillers = len(re.findall(r"\b(um+|uh+|erm+|hmm+)\b", raw_text, flags=re.IGNORECASE))
                cleaned = raw_text
                if self.clean:
                    cleaned = re.sub(r"\b(um+|uh+|erm+|hmm+)\b[,.]?\s*", "", cleaned, flags=re.IGNORECASE)
                    cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned)
                    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
                text = apply_dictionary_and_snippets(cleaned, cfg)
                if not text:
                    self.hud.show("No speech heard", "#8c92a2", auto_hide_ms=900)
                    return
                lang = res.get("lang", "").upper()
                ms = res.get("ms", 0)
                fg_title = _get_window_title(user32.GetForegroundWindow())
                auto_paste = bool(cfg.get("auto_paste", True))
                if auto_paste and is_text_input_focused():
                    paste_at_cursor(text)
                    save_history_entry(text, lang, ms, pasted=True, target=fg_title, audio_sec=audio_sec, fillers=fillers, audio_f32=audio, cfg=cfg)
                    print(f"[TinyFlow] Pasted ({lang}, {ms}ms, {audio_sec:.1f}s): {text}", flush=True)
                    self.hud.show(f"Pasted · {lang}", "#22c55e", auto_hide_ms=1000)
                else:
                    pyperclip.copy(text)
                    save_history_entry(text, lang, ms, pasted=False, target=fg_title or "No text box", audio_sec=audio_sec, fillers=fillers, audio_f32=audio, cfg=cfg)
                    print(f"[TinyFlow] Popup ({lang}, {ms}ms, {audio_sec:.1f}s): {text}", flush=True)
                    self.hud.show_popup(text, lang)
            except Exception:
                traceback.print_exc()
                self.hud.show("Transcription error", "#f59e0b", auto_hide_ms=1500)

        threading.Thread(target=worker, daemon=True).start()

    def _on_caps_timeout(self):
        with self._caps_lock:
            self._caps_timer = None
            if self._caps_state == "WAIT_SECOND_TAP":
                self._caps_state = "IDLE"
                self._finish_capture(cancel=True)

    def _handle_capslock(self, is_down: bool):
        now = time.monotonic()
        with self._caps_lock:
            if is_down:
                if self._caps_down:
                    return
                self._caps_down = True

                if self._caps_state == "IDLE":
                    self._sync_mode_from_config()
                    self._caps_state = "HOLDING"
                    self._caps_down_at = now
                    self.hud.hide_popup()
                    self.hud.show(f"Listening ({self.mode_label})…", "#ff4d3d", recording=True)
                    threading.Thread(target=self.mic.start, daemon=True).start()
                elif self._caps_state == "WAIT_SECOND_TAP":
                    if self._caps_timer:
                        self._caps_timer.cancel()
                        self._caps_timer = None
                    self._caps_state = "HANDS_FREE_ENTERING"
                    self.hud.show("Hands-Free · Tap Stop or Caps Lock", "#ff4d3d", recording=True)
                elif self._caps_state == "HANDS_FREE":
                    self._caps_state = "HANDS_FREE_STOPPING"
                    self.hud.show("Transcribing…", "#f59e0b", recording=False)
                    threading.Thread(target=self._finish_capture, args=(False,), daemon=True).start()
            else:
                if not self._caps_down:
                    return
                self._caps_down = False

                if self._caps_state == "HOLDING":
                    held_ms = (now - self._caps_down_at) * 1000.0
                    if held_ms >= 280.0:
                        self._caps_state = "IDLE"
                        self.hud.show("Transcribing…", "#f59e0b")
                        threading.Thread(target=self._finish_capture, args=(False,), daemon=True).start()
                    else:
                        self._caps_state = "WAIT_SECOND_TAP"
                        if self._caps_timer:
                            self._caps_timer.cancel()
                        self._caps_timer = threading.Timer(0.32, self._on_caps_timeout)
                        self._caps_timer.daemon = True
                        self._caps_timer.start()
                elif self._caps_state == "HANDS_FREE_ENTERING":
                    self._caps_state = "HANDS_FREE"
                elif self._caps_state == "HANDS_FREE_STOPPING":
                    self._caps_state = "IDLE"

    def run(self):
        self.hud.start()
        self.asr.start()

        def on_ready():
            if self.asr.ready.wait(timeout=25):
                self.hud.show("BOL ready · Hold Caps Lock anywhere", "#22c55e", auto_hide_ms=2500)

        threading.Thread(target=on_ready, daemon=True).start()
        threading.Thread(target=self._watch_config_loop, daemon=True).start()

        # Register Ctrl+Shift+L (cycle language) and Ctrl+Shift+B (show/hide floating BOL pill)
        user32.RegisterHotKey(None, HOTKEY_LANG_ID, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_L)
        user32.RegisterHotKey(None, HOTKEY_PILL_ID, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_B)

        def proc(nCode, wParam, lParam):
            try:
                if nCode >= 0:
                    kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if kb.vkCode == VK_CAPITAL and not (kb.flags & LLKHF_INJECTED):
                        shift_down = bool(user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
                        if not shift_down:
                            if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                                self._handle_capslock(True)
                                return 1
                            elif wParam in (WM_KEYUP, WM_SYSKEYUP):
                                self._handle_capslock(False)
                                return 1
            except Exception:
                traceback.print_exc()
            return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

        self._hook_proc = HOOKPROC(proc)
        self._hook_handle = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_proc, 0, 0)
        print("[TinyFlow] Background daemon active! Zero browser needed.", flush=True)
        print("[TinyFlow] Hold Caps Lock = Push-to-Talk | 2x Caps Lock = Hands-Free | Ctrl+Shift+L = Switch Language", flush=True)

        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_LANG_ID:
                    self.cycle_language()
                elif msg.message == WM_HOTKEY and msg.wParam == HOTKEY_PILL_ID:
                    self.toggle_floating_pill()
        finally:
            if self._hook_handle:
                user32.UnhookWindowsHookEx(self._hook_handle)
            user32.UnregisterHotKey(None, HOTKEY_LANG_ID)
            user32.UnregisterHotKey(None, HOTKEY_PILL_ID)


if __name__ == "__main__":
    # When launched via pythonw.exe (no console), redirect stdout/stderr to a log file
    if sys.stdout is None or sys.stderr is None:
        log_file = open(DAEMON_DIR / "tinyflow.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = log_file
        sys.stderr = log_file

    # Ensure only one TinyFlow daemon runs at a time
    kernel32 = ctypes.windll.kernel32
    _mutex = kernel32.CreateMutexW(None, False, "Local\\TinyFlowNativeDaemonMutex")
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        print("[TinyFlow] Already running.", flush=True)
        os._exit(0)
    TinyFlowDaemon().run()
