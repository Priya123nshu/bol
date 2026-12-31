// TinyFlow Mobile v2 — 4-Tab Non-Overlapping PWA (Record · History · Insights · AI Summary BYOK)
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

const WASM_BASE = "./web/";
const MODEL_BASE = "./models/";
const MODEL_MAP = {
  en: { file: "en-ru-uk.tzf", lang: "en", label: "English" },
  hi: { file: "hi-mr-ur.tzf", lang: "hi", label: "Hindi" },
  "hi-Deva": { file: "hi-mr-ur.tzf", lang: "hi-Deva", label: "हिन्दी" },
};

const LLM_PROVIDERS = {
  gemini: {
    label: "Gemini",
    defaultModel: "gemini-3.8-flash",
    models: ["gemini-4-carbon", "gemini-4-neon", "gemini-4-hydrogen", "gemini-helium", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-pro-preview", "gemini-flash-latest", "gemini-2.5-flash"],
  },
  openai: {
    label: "OpenAI",
    defaultModel: "gpt-6.2-sol",
    url: "https://api.openai.com/v1/chat/completions",
    modelsUrl: "https://api.openai.com/v1/models",
    models: ["gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol", "gpt-6.1-sol", "gpt-6-luna", "gpt-5.6-sol", "gpt-5", "gpt-5-mini", "gpt-5-nano"],
  },
  anthropic: {
    label: "Claude",
    defaultModel: "claude-sonnet-4-6",
    url: "https://api.anthropic.com/v1/messages",
    modelsUrl: "https://api.anthropic.com/v1/models",
    models: ["claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6", "claude-sonnet-4-6", "claude-sonnet-4", "claude-haiku-4-5", "claude-opus-4"],
  },
  groq: {
    label: "Groq",
    defaultModel: "llama-3.3-70b-versatile",
    url: "https://api.groq.com/openai/v1/chat/completions",
    modelsUrl: "https://api.groq.com/openai/v1/models",
    models: ["llama-3.3-70b-versatile", "meta-llama/llama-4-maverick-17b-128e-instruct", "meta-llama/llama-4-scout-17b-16e-instruct", "llama-3.1-8b-instant", "qwen-qwq-32b", "deepseek-r1-distill-llama-70b"],
  },
  openrouter: {
    label: "OpenRouter",
    defaultModel: "google/gemini-3.8-flash",
    url: "https://openrouter.ai/api/v1/chat/completions",
    modelsUrl: "https://openrouter.ai/api/v1/models",
    models: ["openai/gpt-6.3-astra", "openai/gpt-6.2-sol", "google/gemini-4-neon", "google/gemini-3.8-flash", "anthropic/claude-opus-4-6", "anthropic/claude-sonnet-4-6", "deepseek/deepseek-r1"],
  },
};

const SUMMARY_STYLES = {
  daily: {
    label: "Daily Digest",
    prompt: "You are an executive assistant analyzing a user's chronological voice dictations (English and/or Hindi/Hinglish) from morning to night. Produce a crisp Daily Digest in English with:\n1. Overview (2-3 sentences)\n2. Key Accomplishments & Work Done\n3. Meetings & Conversations\n4. Action Items & Follow-ups ([ ] checklist)\n5. Key Ideas & Insights\nStay strictly grounded in the dictations.",
  },
  meeting: {
    label: "Meeting Notes",
    prompt: "Extract structured Meeting Notes from these voice dictations: Context & Topics, Key Decisions, Action Items (with owners/timelines if mentioned), and Open Questions. Stay strictly grounded in the dictations.",
  },
  tasks: {
    label: "To-Do & Tasks",
    prompt: "Extract every task, reminder, commitment, and follow-up from these voice dictations as clean [ ] checklist items grouped by priority.",
  },
  insights: {
    label: "Key Insights",
    prompt: "Distill the most valuable insights, ideas, learnings, and patterns from these voice dictations into concise bullet points.",
  },
};

const DICTIONARY = [
  { from: "anti gravity", to: "Antigravity" },
  { from: "whisper flow", to: "Wispr Flow" },
  { from: "westerflow", to: "Wispr Flow" },
  { from: "tiny flow", to: "BOL" },
];

const LID_AT = [[1.2, 0.8], [2.5, 0.7], [5.0, 0.6]];
const threads = self.crossOriginIsolated && typeof SharedArrayBuffer === "function"
  ? Math.min(4, navigator.hardwareConcurrency || 1)
  : 1;

let mode = localStorage.getItem("tinyflow.m.mode") || "auto";
let lastAuto = localStorage.getItem("tinyflow.m.last") || "en";
let worker = null, lid = null, lidLangs = null, lidSeq = 0;
const lidWait = {}, loaded = {}, loading = {};
let ready = false, recording = null, recAudio = [], startedAt = 0, timerId = null;
let committed = [], openW = [], tail = [], pendingDone = false, activeLang = "en";

// Date helpers
function todayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function dateLabel(ds) {
  if (ds === "ALL") return "All Days";
  const t = todayStr();
  if (ds === t) return "Today";
  const y = new Date(Date.now() - 86400000);
  const ys = `${y.getFullYear()}-${String(y.getMonth() + 1).padStart(2, "0")}-${String(y.getDate()).padStart(2, "0")}`;
  if (ds === ys) return "Yesterday";
  return ds;
}
function timeSaved(words) {
  const mins = words * (1 / 40 - 1 / 150);
  return mins < 1 ? `${Math.round(mins * 60)}s` : `${mins.toFixed(1)}m`;
}

// Storage
function getHist() {
  try {
    const raw = JSON.parse(localStorage.getItem("tinyflow.m.hist") || "[]");
    const t = todayStr();
    return raw.map(it => ({
      date: it.date || t,
      hour: it.hour ?? 12,
      words: it.words ?? (it.text ? it.text.trim().split(/\s+/).filter(Boolean).length : 0),
      audio_sec: it.audio_sec ?? 0,
      wpm: it.wpm ?? 0,
      fillers: it.fillers ?? 0,
      ...it,
    }));
  } catch { return []; }
}
function saveHist(list) {
  localStorage.setItem("tinyflow.m.hist", JSON.stringify(list.slice(0, 300)));
}

// Toast
let toastT = null;
function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastT);
  toastT = setTimeout(() => el.classList.remove("show"), 2000);
}
const setStatus = s => $("status").textContent = s;

// Bottom Tab Navigation
let currentTab = "record";
document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    const tab = btn.dataset.tab;
    currentTab = tab;
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".page").forEach(p => p.classList.toggle("active", p.id === `page-${tab}`));
    if (tab === "history") renderHistoryTab();
    if (tab === "insights") renderInsightsTab();
    if (tab === "summary") renderSummaryTab();
  });
});

// Waveform bars
const bars = [];
for (let i = 0; i < 20; i++) {
  const s = document.createElement("span");
  $("wave").appendChild(s);
  bars.push(s);
}

// Language buttons
document.querySelectorAll(".lang-btn").forEach(b => {
  b.classList.toggle("active", b.dataset.mode === mode);
  b.addEventListener("click", () => {
    if (recording) return;
    mode = b.dataset.mode;
    localStorage.setItem("tinyflow.m.mode", mode);
    document.querySelectorAll(".lang-btn").forEach(x => x.classList.toggle("active", x === b));
    if (mode !== "auto" && ready) ensureModel(MODEL_MAP[mode].file);
  });
});

// WASM & Model helpers
const getBytes = f => fetch(f).then(r => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.arrayBuffer(); });
const pickWasm = n => getBytes(WASM_BASE + n + "-relaxed.wasm").catch(() => null).then(b => b && WebAssembly.validate(b) ? b : getBytes(WASM_BASE + n + ".wasm"));
async function fetchModel(n) {
  const r = await fetch(n + ".gz");
  if (r.ok) return r;
  const p = await fetch(n);
  if (!p.ok) throw new Error(`${n}: ${p.status}`);
  return p;
}
async function gunzip(buf) {
  const u = new Uint8Array(buf);
  if (u.length < 2 || u[0] !== 0x1f || u[1] !== 0x8b) return buf;
  const ds = new DecompressionStream("gzip");
  const w = ds.writable.getWriter();
  w.write(u); w.close();
  return new Response(ds.readable).arrayBuffer();
}
function makeWorker(id) {
  const src = URL.createObjectURL(new Blob([$("threads-src").textContent, $(id).textContent], { type: "text/javascript" }));
  const w = new Worker(src);
  const rel = () => URL.revokeObjectURL(src);
  w.addEventListener("message", rel, { once: true });
  w.addEventListener("error", rel, { once: true });
  return w;
}

function wordsToText(ws) {
  let o = "";
  for (const w of ws) {
    if (w.text === "\n" || w.text === "\n\n") { o += w.text; continue; }
    if (o && !o.endsWith("\n") && !w.join) o += " ";
    o += w.text;
  }
  return o.trim();
}

function cleanAndFix(raw) {
  let t = raw.trim();
  const fillers = (t.match(/\b(um+|uh+|erm+|hmm+)\b/gi) || []).length;
  t = t.replace(/\b(um+|uh+|erm+|hmm+)\b[,.]?\s*/gi, "").replace(/\s+([.,!?;:])/g, "$1").replace(/\s{2,}/g, " ").trim();
  for (const d of DICTIONARY) {
    t = t.replace(new RegExp("\\b" + d.from.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "gi"), d.to);
  }
  return { text: t.trim(), fillers };
}

function renderOut() {
  const c = wordsToText(committed), o = wordsToText(openW), t = wordsToText(tail);
  const el = $("out");
  if (!c && !o && !t) {
    el.innerHTML = `<span class="empty">Tap the mic below and speak. Past recordings are neatly stored in the History tab.</span>`;
  } else {
    const main = [c, o].filter(Boolean).join(" ");
    el.innerHTML = esc(main) + (t ? `<span class="tail">${main ? " " : ""}${esc(t)}</span>` : "");
    el.scrollTop = el.scrollHeight;
  }
  const has = Boolean((c + o + t).trim());
  $("btn-copy").disabled = !has;
  $("btn-share").disabled = !has;
}

function ensureModel(file) {
  if (loaded[file]) return Promise.resolve();
  if (loading[file]) return loading[file].p;
  let done;
  const p = new Promise(r => done = r);
  loading[file] = { p, done };
  (async () => {
    const dl = $("dl"), bar = $("dl-bar"), txt = $("dl-txt");
    dl.classList.add("show");
    txt.textContent = `Downloading ${file}…`;
    bar.value = 0;
    try {
      const r = await fetchModel(MODEL_BASE + file);
      const total = +r.headers.get("content-length") || 33e6;
      const rd = r.body.getReader(), parts = [];
      let got = 0;
      for (;;) {
        const { done: d, value } = await rd.read();
        if (d) break;
        parts.push(value); got += value.length;
        bar.value = Math.min(1, got / total);
      }
      txt.textContent = `Loading ${file}…`;
      const buf = await gunzip(await new Blob(parts).arrayBuffer());
      worker.postMessage({ type: "model", file, buf }, [buf]);
    } catch (e) {
      dl.classList.remove("show");
      setStatus("Model error: " + e.message);
      delete loading[file];
    }
  })();
  return p;
}

async function bootLid() {
  const [wasm, model, mt] = await Promise.all([
    pickWasm("tinyasr"),
    fetchModel(MODEL_BASE + "tinylid.bin").then(r => r.arrayBuffer()).then(gunzip),
    threads > 1 ? pickWasm("tinyasr-mt").catch(() => null) : null,
  ]);
  lid = makeWorker("lid-src");
  lid.onmessage = ev => {
    const m = ev.data;
    if (m.type === "ready") lidLangs = m.langs;
    else if (m.type === "probs") { lidWait[m.id]?.(m.probs); delete lidWait[m.id]; }
  };
  lid.postMessage({ type: "init", wasm, model, mt, threads, helper: $("helper-src").textContent }, [wasm, model].concat(mt ? [mt] : []));
}

function speechOnly(a) {
  const hop = 480, nf = Math.floor(a.length / hop);
  if (!nf) return a.subarray(0, 0);
  const db = new Float32Array(nf);
  for (let f = 0; f < nf; f++) {
    let e = 0; for (let i = f * hop; i < (f + 1) * hop; i++) e += a[i] * a[i];
    db[f] = 10 * Math.log10(e / hop + 1e-12);
  }
  const floor = [...db].sort((u, v) => u - v)[Math.floor(nf * 0.1)];
  const thr = Math.max(floor + 12, -55), pad = Math.round(0.2 / 0.03);
  const keep = new Uint8Array(nf);
  for (let f = 0; f < nf; f++) if (db[f] > thr) for (let g = Math.max(0, f - pad); g <= Math.min(nf - 1, f + pad); g++) keep[g] = 1;
  const out = new Float32Array(keep.reduce((s, k) => s + k, 0) * hop);
  let o = 0; for (let f = 0; f < nf; f++) if (keep[f]) { out.set(a.subarray(f * hop, (f + 1) * hop), o); o += hop; }
  return out;
}

function detectEnHi(x) {
  if (!lid || !lidLangs) return Promise.resolve(null);
  const id = ++lidSeq;
  return new Promise(res => {
    lidWait[id] = probs => {
      if (!probs) return res(null);
      const en = lidLangs.indexOf("en"), hi = lidLangs.indexOf("hi"), ur = lidLangs.indexOf("ur");
      const enP = en >= 0 ? probs[en] : 0;
      const hiP = (hi >= 0 ? probs[hi] : 0) + (ur >= 0 ? probs[ur] * 0.7 : 0);
      res(hiP > enP ? { lang: "hi", p: hiP } : { lang: "en", p: enP });
    };
    lid.postMessage({ type: "predict", id, x }, [x.buffer]);
  });
}

async function openMic(onChunk) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const ctx = new AudioContext();
  const proc = `class P extends AudioWorkletProcessor{constructor(){super();this.r=sampleRate/16000;this.t=0;this.p=0;this.q=0;this.o=[]}
process(i){const c=i[0][0];if(!c)return true;const r=this.r,n=c.length,x=new Float32Array(n);
for(let j=0;j<n;j++){const a=j>0?c[j-1]:this.p,b=c[j],d=j+1<n?c[j+1]:c[j];x[j]=r>=2?(a+b+d)/3:b}
let t=this.t;while(t<n-1){const k=Math.floor(t),f=t-k,a=k<0?this.q:x[k];this.o.push(a+(x[k+1]-a)*f);t+=r}
this.t=t-n;this.p=c[n-1];this.q=x[n-1];
if(this.o.length>=640){const o=Float32Array.from(this.o);this.o=[];this.port.postMessage(o,[o.buffer])}return true}}
registerProcessor("p",P)`;
  await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([proc], { type: "text/javascript" })));
  const src = ctx.createMediaStreamSource(stream), node = new AudioWorkletNode(ctx, "p");
  node.port.onmessage = ev => onChunk(ev.data);
  src.connect(node);
  if (ctx.state === "suspended") await ctx.resume();
  return { stream, ctx };
}

function updateWave(chunk) {
  let s = 0; for (let i = 0; i < chunk.length; i++) s += chunk[i] * chunk[i];
  const lvl = Math.min(1, Math.sqrt(s / chunk.length) * 14);
  const mid = (bars.length - 1) / 2;
  for (let i = 0; i < bars.length; i++) {
    const d = 1 - Math.abs(i - mid) / (mid + 1);
    bars[i].style.height = `${Math.max(4, Math.min(18, 4 + lvl * 16 * d * (0.6 + Math.random() * 0.6))).toFixed(1)}px`;
  }
}

async function startRec() {
  if (!ready || recording) return;
  navigator.vibrate?.(25);
  const key = mode === "auto" ? lastAuto : mode;
  const spec = MODEL_MAP[key];
  activeLang = key;
  $("mic").disabled = true;
  try {
    await ensureModel(spec.file);
    committed = []; openW = []; tail = []; recAudio = [];
    renderOut();
    const rec = { lang: key, file: spec.file, step: 0, busy: false, confirmed: false, done: false };
    const mic = await openMic(x => {
      updateWave(x);
      recAudio.push(x.slice());
      worker.postMessage({ type: "audio", x }, [x.buffer]);
      if (mode === "auto" && !rec.busy && !rec.done && !rec.confirmed && rec.step < LID_AT.length) {
        const [sec, minP] = LID_AT[rec.step];
        const total = recAudio.reduce((a, c) => a + c.length, 0);
        if (total >= sec * 16000) {
          rec.busy = true;
          const all = new Float32Array(total); let k = 0; for (const c of recAudio) { all.set(c, k); k += c.length; }
          const sp = speechOnly(all);
          if (sp.length >= sec * 16000) {
            detectEnHi(sp.slice(0, sec * 16000)).then(async r => {
              rec.busy = false; rec.step++;
              if (!r || r.p < minP) return;
              rec.confirmed = true; lastAuto = r.lang; localStorage.setItem("tinyflow.m.last", r.lang);
              if (r.lang !== rec.lang) {
                const sp2 = MODEL_MAP[r.lang];
                await ensureModel(sp2.file);
                if (rec.done || recording?.rec !== rec) return;
                rec.lang = r.lang; rec.file = sp2.file; activeLang = r.lang;
                $("live-meta").textContent = `Listening · ${sp2.label}`;
                worker.postMessage({ type: "replay", file: sp2.file, lang: sp2.lang, chunks: recAudio.map(c => c.slice()), finish: false });
              }
            });
          } else rec.busy = false;
        }
      }
    });
    worker.postMessage({ type: "start", file: spec.file, lang: spec.lang });
    recording = { ...mic, rec };
    startedAt = Date.now();
    timerId = setInterval(() => {
      const s = Math.floor((Date.now() - startedAt) / 1000);
      $("timer").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
    }, 500);
    $("mic").disabled = false; $("mic").classList.add("rec");
    $("ic-mic").style.display = "none"; $("ic-stop").style.display = "block";
    $("dot").classList.add("rec"); $("wave").classList.add("on");
    $("live-meta").textContent = `Listening · ${spec.label}`;
    setStatus("Listening… tap the red button when done");
  } catch (e) {
    $("mic").disabled = false;
    setStatus("Mic error: " + e.message);
  }
}

function stopRec() {
  if (!recording) return;
  navigator.vibrate?.([15, 30, 15]);
  const r = recording; recording = null; r.rec.done = true;
  clearInterval(timerId);
  r.stream.getTracks().forEach(t => t.stop());
  r.ctx.close();
  $("mic").classList.remove("rec");
  $("ic-mic").style.display = "block"; $("ic-stop").style.display = "none";
  $("dot").classList.remove("rec"); $("wave").classList.remove("on");
  pendingDone = true;
  setStatus("Finalizing…");
  worker.postMessage({ type: "stop" });
}

$("mic").addEventListener("click", () => recording ? stopRec() : startRec());

let copyBtnTimer = null;
function confirmCopyBtn() {
  const b = $("btn-copy");
  b.textContent = "Copied ✓";
  b.classList.add("copied");
  clearTimeout(copyBtnTimer);
  copyBtnTimer = setTimeout(() => {
    b.textContent = "Copy";
    b.classList.remove("copied");
  }, 1600);
}

async function copyTranscriptText(t, toastMsg = "Copied to clipboard ✓") {
  if (!t) return false;
  try {
    await navigator.clipboard.writeText(t);
    confirmCopyBtn();
    toast(toastMsg);
    return true;
  } catch {
    return false;
  }
}

function onFinished() {
  const raw = wordsToText([...committed, ...openW, ...tail]);
  const { text, fillers } = cleanAndFix(raw);
  if (!text) { setStatus("No speech heard."); return; }
  $("out").textContent = text;
  $("btn-copy").disabled = false; $("btn-share").disabled = false;

  const audioSec = recAudio.reduce((a, c) => a + c.length, 0) / 16000;
  const words = text.split(/\s+/).filter(Boolean).length;
  const wpm = audioSec >= 0.4 ? Math.min(320, Math.round(words / (audioSec / 60))) : 0;
  const now = new Date();

  const list = getHist();
  list.unshift({
    id: Date.now(),
    date: todayStr(),
    time: now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    hour: now.getHours(),
    lang: activeLang.toUpperCase(),
    words,
    audio_sec: Number(audioSec.toFixed(2)),
    wpm,
    fillers,
    text,
  });
  saveHist(list);

  copyTranscriptText(text, `Copied · ${wpm ? wpm + " wpm" : words + "w"}`).then(ok => {
    setStatus(ok
      ? `Copied ✓ · Ready to paste into any app (${words} words)`
      : `Done (${words} words) — tap Copy below to copy`);
  });
}

$("btn-copy").addEventListener("click", () => {
  const t = $("out").textContent.trim();
  copyTranscriptText(t, "Copied to clipboard ✓");
});
$("btn-share").addEventListener("click", () => {
  const t = $("out").textContent.trim();
  if (!t) return;
  if (navigator.share) navigator.share({ text: t }).catch(() => {});
  else navigator.clipboard?.writeText(t).then(() => toast("Copied"));
});

// ================= TAB 2: HISTORY =================
let histDate = todayStr();
function renderHistoryTab() {
  const all = getHist();
  const dates = [...new Set([todayStr(), ...all.map(x => x.date)])].sort().reverse().slice(0, 7);
  dates.push("ALL");
  $("hist-dates").innerHTML = dates.map(d =>
    `<button class="pill ${d === histDate ? "active" : ""}" data-d="${d}">${esc(dateLabel(d))}</button>`
  ).join("");

  const q = $("hist-search").value.trim().toLowerCase();
  let items = histDate === "ALL" ? all : all.filter(x => x.date === histDate);
  if (q) items = items.filter(x => x.text.toLowerCase().includes(q));
  const totW = items.reduce((a, x) => a + (x.words || 0), 0);
  $("hist-stats").textContent = `${items.length} recording${items.length === 1 ? "" : "s"} · ${totW.toLocaleString()} words · ${timeSaved(totW)} saved`;

  if (!items.length) {
    $("hist-list").innerHTML = `<div class="card" style="text-align:center;color:var(--muted);padding:28px 16px">No recordings for this day yet.</div>`;
    return;
  }
  $("hist-list").innerHTML = items.map((it, idx) => {
    const isHi = (it.lang || "").startsWith("HI");
    return `
      <div class="hist-item" data-idx="${idx}">
        <div class="hist-meta">
          <span>${histDate === "ALL" ? esc(it.date) + " · " : ""}${esc(it.time)}</span>
          <span class="tag ${isHi ? "hi" : "en"}">${esc(it.lang || "EN")}</span>
          ${it.wpm ? `<span class="tag wpm">${it.wpm} wpm</span>` : ""}
        </div>
        <div class="hist-text">${esc(it.text)}</div>
        <div class="hist-actions">
          <button class="mini" data-act="copy">Copy</button>
          <button class="mini" data-act="share">Share</button>
          <button class="mini" data-act="del" style="margin-left:auto;color:var(--muted)">Delete</button>
        </div>
      </div>`;
  }).join("");
  window._renderedHist = items;
}

$("hist-dates").addEventListener("click", e => {
  const b = e.target.closest("button[data-d]");
  if (b) { histDate = b.dataset.d; renderHistoryTab(); }
});
$("hist-search").addEventListener("input", renderHistoryTab);
$("btn-copy-day").addEventListener("click", () => {
  const all = getHist();
  const items = (histDate === "ALL" ? all : all.filter(x => x.date === histDate)).slice().reverse();
  if (!items.length) return;
  const txt = items.map(it => `[${it.time}] ${it.text}`).join("\n\n");
  navigator.clipboard?.writeText(txt).then(() => toast("Copied all day!"));
});
$("hist-list").addEventListener("click", e => {
  const b = e.target.closest("button[data-act]");
  if (!b) return;
  const idx = +b.closest(".hist-item").dataset.idx;
  const it = (window._renderedHist || [])[idx];
  if (!it) return;
  if (b.dataset.act === "copy") navigator.clipboard?.writeText(it.text).then(() => toast("Copied"));
  else if (b.dataset.act === "share") navigator.share ? navigator.share({ text: it.text }).catch(() => {}) : navigator.clipboard?.writeText(it.text).then(() => toast("Copied"));
  else if (b.dataset.act === "del") {
    const all = getHist();
    let removed = false;
    const next = all.filter(x => {
      if (!removed && ((it.id && x.id === it.id) || (!it.id && x.text === it.text && x.time === it.time))) {
        removed = true;
        return false;
      }
      return true;
    });
    saveHist(next);
    toast("Deleted");
    renderHistoryTab();
  }
});

// ================= TAB 3: INSIGHTS =================
function computeStreak(datesSet) {
  let s = 0, d = new Date();
  const fmt = dt => `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
  if (!datesSet.has(fmt(d))) d = new Date(d.getTime() - 86400000);
  while (datesSet.has(fmt(d))) { s++; d = new Date(d.getTime() - 86400000); }
  return s;
}

function renderInsightsTab() {
  const all = getHist();
  const totW = all.reduce((a, x) => a + (x.words || 0), 0);
  const totSec = all.reduce((a, x) => a + (x.audio_sec || 0), 0);
  const totFill = all.reduce((a, x) => a + (x.fillers || 0), 0);
  const wpms = all.map(x => x.wpm || 0).filter(v => v > 0);
  const avgWpm = wpms.length ? Math.round(wpms.reduce((a, b) => a + b, 0) / wpms.length) : 0;
  const maxWpm = wpms.length ? Math.max(...wpms) : 0;
  const streak = computeStreak(new Set(all.map(x => x.date)));
  const clarity = totW ? ((100 * totW) / (totW + totFill)).toFixed(1) : "100.0";
  const enW = all.filter(x => !(x.lang || "EN").startsWith("HI")).reduce((a, x) => a + (x.words || 0), 0);
  const hiW = all.filter(x => (x.lang || "").startsWith("HI")).reduce((a, x) => a + (x.words || 0), 0);
  const enPct = (enW + hiW) ? Math.round((100 * enW) / (enW + hiW)) : 0;
  const hiPct = (enW + hiW) ? 100 - enPct : 0;

  const buckets = { Morning: 0, Afternoon: 0, Evening: 0, Night: 0 };
  for (const e of all) {
    const h = e.hour ?? 12;
    if (h >= 5 && h < 12) buckets.Morning += e.words || 0;
    else if (h >= 12 && h < 17) buckets.Afternoon += e.words || 0;
    else if (h >= 17 && h < 21) buckets.Evening += e.words || 0;
    else buckets.Night += e.words || 0;
  }
  const maxB = Math.max(1, ...Object.values(buckets));

  $("insights-body").innerHTML = `
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-t">AVG SPEED</div><div class="kpi-v" style="color:var(--accent)">${avgWpm ? avgWpm + " wpm" : "—"}</div><div class="kpi-s">${avgWpm ? (avgWpm / 40).toFixed(1) + "× vs typing" : "Speak to measure"}</div></div>
      <div class="kpi"><div class="kpi-t">TOTAL WORDS</div><div class="kpi-v">${totW.toLocaleString()}</div><div class="kpi-s">${all.length} recordings</div></div>
      <div class="kpi"><div class="kpi-t">TIME SAVED</div><div class="kpi-v" style="color:var(--green)">${timeSaved(totW)}</div><div class="kpi-s">vs 40 wpm typing</div></div>
      <div class="kpi"><div class="kpi-t">STREAK</div><div class="kpi-v" style="color:var(--amber)">${streak} day${streak === 1 ? "" : "s"}</div><div class="kpi-s">active days</div></div>
    </div>

    <div class="card">
      <div class="card-label">Pace &amp; Clarity Feedback</div>
      <div class="metric-row"><span style="color:var(--muted)">Fastest Burst</span><strong>${maxWpm ? maxWpm + " wpm" : "—"}</strong></div>
      <div class="metric-row"><span style="color:var(--muted)">Speaking Clarity</span><strong>${clarity}% (${totFill} fillers cleaned)</strong></div>
      <div class="metric-row"><span style="color:var(--muted)">Total Audio Spoken</span><strong>${totSec >= 60 ? (totSec / 60).toFixed(1) + " min" : Math.round(totSec) + " sec"}</strong></div>
      <div class="metric-row"><span style="color:var(--muted)">Avg Words / Clip</span><strong>${all.length ? (totW / all.length).toFixed(1) : 0} words</strong></div>
    </div>

    <div class="card">
      <div class="card-label">Language Split (EN vs HI)</div>
      <div class="bar-track" style="margin-bottom:8px">
        <div style="width:${enPct}%;background:var(--accent)"></div>
        <div style="width:${hiPct}%;background:var(--amber)"></div>
      </div>
      <div class="row" style="justify-content:space-between;font-size:14px;font-weight:700">
        <span style="color:var(--accent)">● English ${enPct}% (${enW}w)</span>
        <span style="color:var(--amber)">● Hindi ${hiPct}% (${hiW}w)</span>
      </div>
    </div>

    <div class="card">
      <div class="card-label">Time of Day</div>
      ${Object.entries(buckets).map(([k, v]) => `
        <div class="row" style="margin:8px 0;font-size:14px;font-weight:600">
          <span style="width:86px;color:var(--muted)">${k}</span>
          <div class="bar-track" style="flex:1;height:10px"><div style="width:${v ? Math.max(4, Math.round(100 * v / maxB)) : 0}%;background:var(--green)"></div></div>
          <span style="width:52px;text-align:right;color:var(--soft)">${v}w</span>
        </div>`).join("")}
    </div>
  `;
}

// ================= TAB 4: AI SUMMARY (BYOK) =================
let sumProvider = localStorage.getItem("tinyflow.m.prov") || "gemini";
if (!LLM_PROVIDERS[sumProvider]) sumProvider = "gemini";
let sumDate = todayStr();
let sumStyle = "daily";
const liveModelsCache = {};

function renderSummaryTab() {
  $("sum-providers").innerHTML = Object.entries(LLM_PROVIDERS).map(([k, v]) =>
    `<button class="pill ${k === sumProvider ? "active" : ""}" data-p="${k}">${esc(v.label)}</button>`
  ).join("");

  $("sum-key").value = localStorage.getItem(`tinyflow.m.key.${sumProvider}`) || "";
  const models = liveModelsCache[sumProvider] || LLM_PROVIDERS[sumProvider].models;
  const savedM = localStorage.getItem(`tinyflow.m.model.${sumProvider}`) || LLM_PROVIDERS[sumProvider].defaultModel;
  $("sum-model-sel").innerHTML = models.map(m => `<option value="${esc(m)}" ${m === savedM ? "selected" : ""}>${esc(m)}</option>`).join("");
  $("sum-model-custom").value = models.includes(savedM) ? "" : savedM;

  const all = getHist();
  const dates = [...new Set([todayStr(), ...all.map(x => x.date)])].sort().reverse().slice(0, 5);
  dates.push("ALL");
  $("sum-dates").innerHTML = dates.map(d =>
    `<button class="pill ${d === sumDate ? "active" : ""}" data-d="${d}">${esc(dateLabel(d))}</button>`
  ).join("");

  $("sum-styles").innerHTML = Object.entries(SUMMARY_STYLES).map(([k, v]) =>
    `<button class="pill ${k === sumStyle ? "green" : ""}" data-s="${k}">${esc(v.label)}</button>`
  ).join("");

  const savedSum = localStorage.getItem(`tinyflow.m.sum.${sumDate}.${sumStyle}`);
  if (savedSum) $("sum-out").textContent = savedSum;
}

$("sum-providers").addEventListener("click", e => {
  const b = e.target.closest("button[data-p]");
  if (!b) return;
  sumProvider = b.dataset.p;
  localStorage.setItem("tinyflow.m.prov", sumProvider);
  renderSummaryTab();
});
$("sum-dates").addEventListener("click", e => {
  const b = e.target.closest("button[data-d]");
  if (b) { sumDate = b.dataset.d; renderSummaryTab(); }
});
$("sum-styles").addEventListener("click", e => {
  const b = e.target.closest("button[data-s]");
  if (b) { sumStyle = b.dataset.s; renderSummaryTab(); }
});
$("sum-show-key").addEventListener("click", () => {
  const inp = $("sum-key");
  const show = inp.type === "password";
  inp.type = show ? "text" : "password";
  $("sum-show-key").textContent = show ? "Hide" : "Show";
});
$("sum-key").addEventListener("input", () => localStorage.setItem(`tinyflow.m.key.${sumProvider}`, $("sum-key").value.trim()));
$("sum-model-sel").addEventListener("change", () => localStorage.setItem(`tinyflow.m.model.${sumProvider}`, $("sum-model-sel").value));

$("sum-fetch").addEventListener("click", async () => {
  const key = $("sum-key").value.trim();
  if (!key && sumProvider !== "openrouter") { toast("Paste your API key first"); return; }
  $("sum-fetch").disabled = true; $("sum-fetch").textContent = "…";
  try {
    let list = [];
    if (sumProvider === "gemini") {
      const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models?key=${encodeURIComponent(key)}&pageSize=100`);
      const d = await r.json();
      list = (d.models || []).filter(m => (m.supportedGenerationMethods || []).includes("generateContent")).map(m => m.name.replace("models/", "")).sort().reverse();
    } else if (sumProvider === "anthropic") {
      const r = await fetch("https://api.anthropic.com/v1/models", { headers: { "x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true" } });
      const d = await r.json();
      list = (d.data || []).map(m => m.id);
    } else {
      const headers = key ? { Authorization: `Bearer ${key}` } : {};
      const r = await fetch(LLM_PROVIDERS[sumProvider].modelsUrl, { headers });
      const d = await r.json();
      const skip = ["whisper", "tts", "dall-e", "embedding", "moderation", "babbage", "davinci", "audio", "realtime", "sora", "image"];
      list = (d.data || []).map(m => m.id).filter(id => !skip.some(s => id.toLowerCase().includes(s))).sort().reverse();
    }
    if (list.length) {
      liveModelsCache[sumProvider] = list;
      renderSummaryTab();
      toast(`Loaded ${list.length} live models`);
    } else toast("No models returned");
  } catch (err) {
    toast("Fetch failed: " + err.message);
  } finally {
    $("sum-fetch").disabled = false; $("sum-fetch").textContent = "↻ Live";
  }
});

$("btn-summarize").addEventListener("click", async () => {
  const key = $("sum-key").value.trim();
  const model = ($("sum-model-custom").value.trim() || $("sum-model-sel").value).trim();
  localStorage.setItem(`tinyflow.m.key.${sumProvider}`, key);
  localStorage.setItem(`tinyflow.m.model.${sumProvider}`, model);

  if (!key) { $("sum-status").textContent = "Please paste your API key first."; return; }
  const all = getHist();
  const items = (sumDate === "ALL" ? all : all.filter(x => x.date === sumDate)).slice().reverse();
  if (!items.length) { $("sum-status").textContent = "No recordings found for this day."; return; }

  $("btn-summarize").disabled = true;
  $("sum-status").textContent = `Sending ${items.length} recordings to ${model}…`;

  const blob = items.map(e => `[${e.date} ${e.time}] (${e.lang}): ${e.text}`).join("\n");
  const sys = SUMMARY_STYLES[sumStyle].prompt;
  const usr = `Here are my chronological voice recordings for ${dateLabel(sumDate)}:\n\n${blob}`;

  try {
    let out = "";
    if (sumProvider === "gemini") {
      const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(key)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ system_instruction: { parts: [{ text: sys }] }, contents: [{ role: "user", parts: [{ text: usr }] }] }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error?.message || JSON.stringify(d));
      out = (d.candidates?.[0]?.content?.parts || []).map(p => p.text || "").join("").trim();
    } else if (sumProvider === "anthropic") {
      const r = await fetch("https://api.anthropic.com/v1/messages", {
        method: "POST",
        headers: { "Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true" },
        body: JSON.stringify({ model, max_tokens: 2048, system: sys, messages: [{ role: "user", content: usr }] }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error?.message || JSON.stringify(d));
      out = (d.content || []).filter(b => b.type === "text").map(b => b.text).join("").trim();
    } else {
      const r = await fetch(LLM_PROVIDERS[sumProvider].url, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
        body: JSON.stringify({ model, messages: [{ role: "system", content: sys }, { role: "user", content: usr }] }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error?.message || JSON.stringify(d));
      out = (d.choices?.[0]?.message?.content || "").trim();
    }
    $("sum-out").textContent = out || "(Empty response)";
    localStorage.setItem(`tinyflow.m.sum.${sumDate}.${sumStyle}`, out);
    $("sum-status").textContent = "Summary ready ✓";
  } catch (err) {
    $("sum-out").textContent = "Error: " + err.message;
    $("sum-status").textContent = "Request failed";
  } finally {
    $("btn-summarize").disabled = false;
  }
});

$("sum-copy").addEventListener("click", () => navigator.clipboard?.writeText($("sum-out").textContent).then(() => toast("Summary copied")));
$("sum-share").addEventListener("click", () => {
  const t = $("sum-out").textContent;
  if (navigator.share) navigator.share({ text: t }).catch(() => {});
  else navigator.clipboard?.writeText(t).then(() => toast("Summary copied"));
});

// Register sw.js for COOP/COEP headers on GitHub Pages
if (!self.crossOriginIsolated && window.isSecureContext && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("./sw.js").then(() => navigator.serviceWorker.ready).then(() => {
    let tried = false;
    try { tried = sessionStorage.getItem("tinyflow.coi") === "1"; sessionStorage.setItem("tinyflow.coi", "1"); } catch {}
    if (!tried) location.reload();
  }).catch(() => {});
}

async function boot() {
  bootLid().catch(() => {});
  const [wasm, vad, para, mt] = await Promise.all([
    pickWasm("tinyasr"),
    fetchModel(MODEL_BASE + "silero_vad.onnx").then(r => r.arrayBuffer()).then(gunzip),
    fetchModel(MODEL_BASE + "tinypar.tpar").then(r => r.arrayBuffer()).then(gunzip).catch(() => null),
    threads > 1 ? pickWasm("tinyasr-mt").catch(() => null) : null,
  ]);
  worker = makeWorker("worker-src");
  worker.onmessage = ev => {
    const m = ev.data;
    if (m.type === "ready") {
      ready = true;
      $("dot").classList.add("ready");
      $("state").textContent = `${m.threads}T · Local`;
      $("mic").disabled = false;
      setStatus("Ready · Tap mic to dictate (EN / HI)");
    } else if (m.type === "loaded") {
      loaded[m.file] = true; $("dl").classList.remove("show"); loading[m.file]?.done();
    } else if (m.type === "events") {
      if (m.reset) { committed = []; openW = []; tail = []; }
      for (const e of m.ev) {
        if (e.type === "commit") { committed.push(...e.words); openW = []; tail = []; }
        else if (e.type === "replace") { committed = [...e.words]; openW = []; tail = []; }
        else if (e.type === "partial") { openW = e.open; tail = e.tail; }
      }
      renderOut();
    } else if (m.type === "stopped" && pendingDone) {
      pendingDone = false;
      onFinished();
    } else if (m.type === "error") {
      setStatus("Error: " + m.text);
    }
  };
  worker.postMessage({ type: "init", wasm, vad, para, mt, threads, helper: $("helper-src").textContent }, [wasm, vad].concat(para ? [para] : []).concat(mt ? [mt] : []));
}
boot().catch(e => setStatus("Boot error: " + e.message));
