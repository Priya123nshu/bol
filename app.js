// TinyFlow Mobile PWA — On-Device TinyASR (EN/HI) + Laptop History/Dictionary Sync
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

const WASM_BASE = "./web/";
const MODEL_BASE = "./models/";
const MODEL_MAP = {
  en: { file: "en-ru-uk.tzf", lang: "en", label: "English" },
  hi: { file: "hi-mr-ur.tzf", lang: "hi", label: "Hindi" },
  "hi-Deva": { file: "hi-mr-ur.tzf", lang: "hi-Deva", label: "हिन्दी" },
};

const LID_AT = [[1.2, 0.8], [2.5, 0.7], [5.0, 0.6]];
const threads = self.crossOriginIsolated && typeof SharedArrayBuffer === "function"
  ? Math.min(4, navigator.hardwareConcurrency || 1)
  : 1;

let mode = localStorage.getItem("tinyflow.m.mode") || "auto";
let lastAuto = localStorage.getItem("tinyflow.m.last") || "en";
let laptopCfg = {
  clean: true,
  dictionary: [
    { from: "anti gravity", to: "Antigravity" },
    { from: "whisper flow", to: "Wispr Flow" },
    { from: "tiny flow", to: "TinyFlow" },
  ],
  snippets: [],
};

let worker = null, lid = null, lidLangs = null, lidSeq = 0;
const lidWait = {}, loaded = {}, loading = {};
let ready = false, recording = null, recAudio = [], startedAt = 0, timerId = null;
let committed = [], openW = [], tail = [], pendingDone = false, activeLang = "en";

// Waveform bars
const bars = [];
for (let i = 0; i < 20; i++) {
  const s = document.createElement("span");
  $("wave").appendChild(s);
  bars.push(s);
}

let toastT = null;
function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastT);
  toastT = setTimeout(() => el.classList.remove("show"), 2000);
}
const setStatus = s => $("status").textContent = s;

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

function applyEnhancements(raw) {
  let t = raw.trim();
  let fillers = (t.match(/\b(um+|uh+|erm+|hmm+)\b/gi) || []).length;
  if (laptopCfg.clean !== false) {
    t = t.replace(/\b(um+|uh+|erm+|hmm+)\b[,.]?\s*/gi, "").replace(/\s+([.,!?;:])/g, "$1").replace(/\s{2,}/g, " ").trim();
  }
  for (const sn of (laptopCfg.snippets || [])) {
    const tr = (sn.trigger || "").trim(), ex = sn.expansion || "";
    if (!tr || !ex) continue;
    if (t.toLowerCase().replace(/[.,!? ]+$/g, "") === tr.toLowerCase()) return { text: ex, fillers };
    t = t.replace(new RegExp("\\b" + tr.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "gi"), ex);
  }
  for (const d of (laptopCfg.dictionary || [])) {
    const a = (d.from || "").trim(), b = (d.to || "").trim();
    if (!a || !b) continue;
    t = t.replace(new RegExp("\\b" + a.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "gi"), b);
  }
  return { text: t.trim(), fillers };
}

function renderOut() {
  const c = wordsToText(committed), o = wordsToText(openW), t = wordsToText(tail);
  const el = $("out");
  if (!c && !o && !t) {
    el.innerHTML = `<span class="empty">Tap the mic below and speak. Runs 100% locally on your phone.</span>`;
  } else {
    const main = [c, o].filter(Boolean).join(" ");
    el.innerHTML = esc(main) + (t ? `<span class="tail">${main ? " " : ""}${esc(t)}</span>` : "");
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
    bars[i].style.height = `${Math.max(4, Math.min(20, 4 + lvl * 18 * d * (0.6 + Math.random() * 0.6))).toFixed(1)}px`;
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

async function onFinished() {
  const raw = wordsToText([...committed, ...openW, ...tail]);
  const { text, fillers } = applyEnhancements(raw);
  if (!text) { setStatus("No speech heard."); return; }
  $("out").textContent = text;
  $("btn-copy").disabled = false; $("btn-share").disabled = false;

  // Auto-copy on phone
  navigator.clipboard?.writeText(text).then(() => toast("Copied!")).catch(() => {});
  // Save locally on phone
  const hist = JSON.parse(localStorage.getItem("tinyflow.m.hist") || "[]");
  hist.unshift({ id: Date.now(), text, lang: activeLang.toUpperCase(), time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) });
  localStorage.setItem("tinyflow.m.hist", JSON.stringify(hist.slice(0, 50)));
  renderHist();
  setStatus("Copied to clipboard ✓ · Tap Share to send anywhere");
}

$("btn-copy").addEventListener("click", () => {
  const t = $("out").textContent.trim();
  if (t) navigator.clipboard?.writeText(t).then(() => toast("Copied to clipboard"));
});
$("btn-share").addEventListener("click", () => {
  const t = $("out").textContent.trim();
  if (!t) return;
  if (navigator.share) navigator.share({ text: t }).catch(() => {});
  else navigator.clipboard?.writeText(t).then(() => toast("Copied (Share not supported)"));
});

function renderHist() {
  const list = JSON.parse(localStorage.getItem("tinyflow.m.hist") || "[]");
  if (!list.length) { $("hist").innerHTML = `<div style="color:var(--faint);font-size:13px;padding:4px">Your phone dictations will appear here and sync to your laptop.</div>`; return; }
  $("hist").innerHTML = list.map(it => `
    <div class="hist-item" data-id="${it.id}">
      <div class="hist-meta"><span>${esc(it.lang)} · ${esc(it.time)}</span></div>
      <div class="hist-text">${esc(it.text)}</div>
      <div class="hist-actions">
        <button class="mini" data-act="copy">Copy</button>
        <button class="mini" data-act="share">Share</button>
      </div>
    </div>
  `).join("");
}
$("hist").addEventListener("click", e => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const id = +btn.closest(".hist-item").dataset.id;
  const item = JSON.parse(localStorage.getItem("tinyflow.m.hist") || "[]").find(x => x.id === id);
  if (!item) return;
  if (btn.dataset.act === "copy") navigator.clipboard?.writeText(item.text).then(() => toast("Copied"));
  else if (navigator.share) navigator.share({ text: item.text }).catch(() => {});
});
renderHist();

// Register sw.js for COOP/COEP headers on GitHub Pages (enables multi-threaded WASM)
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
