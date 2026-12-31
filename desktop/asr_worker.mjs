import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import readline from "node:readline";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const MODELS_DIR = path.join(ROOT, "models");
const WEB_DIR = path.join(ROOT, "web");

function readGz(filePath) {
  const raw = fs.readFileSync(filePath);
  if (raw.length >= 2 && raw[0] === 0x1f && raw[1] === 0x8b) {
    return zlib.gunzipSync(raw);
  }
  return raw;
}

function loadWasm() {
  const relaxedPath = path.join(WEB_DIR, "tinyasr-relaxed.wasm");
  const plainPath = path.join(WEB_DIR, "tinyasr.wasm");
  let bytes = fs.existsSync(relaxedPath) ? fs.readFileSync(relaxedPath) : null;
  if (!bytes || !WebAssembly.validate(bytes)) {
    bytes = fs.readFileSync(plainPath);
  }
  const mod = new WebAssembly.Module(bytes);
  const inst = new WebAssembly.Instance(mod, {
    env: { now: () => performance.now() / 1000 },
  });
  return inst.exports;
}

const t0 = performance.now();
const x = loadWasm();
const mem = () => new Uint8Array(x.memory.buffer);
const decoder = new TextDecoder();
const encoder = new TextEncoder();

function readCStr(p) {
  if (!p) return "";
  const m = mem();
  let e = p;
  while (m[e]) e++;
  return decoder.decode(m.subarray(p, e));
}

function putBytes(buf) {
  const p = x.tinyasr_alloc(buf.length);
  mem().set(buf, p);
  return [p, buf.length];
}

function putCStr(s) {
  return putBytes(encoder.encode(s + "\0"));
}

function freeBuf([p, n]) {
  x.tinyasr_dealloc(p, n);
}

function withPcm(f32, fn) {
  const p = x.tinyasr_alloc(f32.length * 4);
  new Float32Array(x.memory.buffer, p, f32.length).set(f32);
  try {
    return fn(p);
  } finally {
    x.tinyasr_dealloc(p, f32.length * 4);
  }
}

// Load VAD, paragraph splitter, tinylid, English, and Hindi models into RAM once
const vadBuf = readGz(path.join(MODELS_DIR, "silero_vad.onnx.gz"));
const paraPath = path.join(MODELS_DIR, "tinypar.tpar.gz");
const paraBuf = fs.existsSync(paraPath) ? readGz(paraPath) : null;

function loadAsrModel(filename) {
  const buf = readGz(path.join(MODELS_DIR, filename));
  const a = putBytes(buf);
  const v = putBytes(vadBuf);
  const err = x.tinyasr_alloc(256);
  const m = x.tinyasr_load(a[0], a[1], v[0], v[1], err, 256);
  freeBuf(a);
  freeBuf(v);
  const errMsg = readCStr(err);
  x.tinyasr_dealloc(err, 256);
  if (!m) throw new Error(errMsg || `Failed to load ${filename}`);
  if (paraBuf) {
    const pb = putBytes(paraBuf);
    const pe = x.tinyasr_alloc(256);
    x.tinyasr_set_para(m, pb[0], pb[1], pe, 256);
    freeBuf(pb);
    x.tinyasr_dealloc(pe, 256);
  }
  return m;
}

// Load tinylid
let lidHandle = 0;
let lidLangs = [];
{
  const lidBuf = readGz(path.join(MODELS_DIR, "tinylid.bin.gz"));
  const p = x.tinylid_alloc(lidBuf.length);
  mem().set(lidBuf, p);
  lidHandle = x.tinylid_load(p, lidBuf.length);
  x.tinylid_dealloc(p, lidBuf.length);
  if (lidHandle) {
    const n = x.tinylid_num_languages(lidHandle);
    for (let i = 0; i < n; i++) {
      lidLangs.push(readCStr(x.tinylid_language(lidHandle, i)));
    }
  }
}

const modelEn = loadAsrModel("en-ru-uk.tzf.gz");
const modelHi = loadAsrModel("hi-mr-ur.tzf.gz");

function speechOnly(a) {
  const hop = 480;
  const nf = Math.floor(a.length / hop);
  if (!nf) return a.subarray(0, 0);
  const db = new Float32Array(nf);
  for (let f = 0; f < nf; f++) {
    let e = 0;
    for (let i = f * hop; i < (f + 1) * hop; i++) e += a[i] * a[i];
    db[f] = 10 * Math.log10(e / hop + 1e-12);
  }
  const sorted = [...db].sort((u, v) => u - v);
  const floor = sorted[Math.floor(nf * 0.1)];
  const thr = Math.max(floor + 12, -55);
  const pad = Math.round(0.2 / 0.03);
  const keep = new Uint8Array(nf);
  for (let f = 0; f < nf; f++) {
    if (db[f] > thr) {
      for (let g = Math.max(0, f - pad); g <= Math.min(nf - 1, f + pad); g++) keep[g] = 1;
    }
  }
  let count = 0;
  for (let f = 0; f < nf; f++) count += keep[f];
  const out = new Float32Array(count * hop);
  let o = 0;
  for (let f = 0; f < nf; f++) {
    if (keep[f]) {
      out.set(a.subarray(f * hop, (f + 1) * hop), o);
      o += hop;
    }
  }
  return out;
}

function detectEnOrHi(f32, fallback = "en") {
  if (!lidHandle || !lidLangs.length) return fallback;
  const sp = speechOnly(f32);
  if (sp.length < 4800) return fallback; // < 0.3s of speech
  const clip = sp.length > 30 * 16000 ? sp.subarray(0, 30 * 16000) : sp;
  const n = lidLangs.length;
  const a = x.tinylid_alloc(clip.length * 4);
  const o = x.tinylid_alloc(n * 4);
  new Float32Array(x.memory.buffer, a, clip.length).set(clip);
  const rc = x.tinylid_predict(lidHandle, a, clip.length, 16000, 0, o);
  const probs = new Float32Array(x.memory.buffer, o, n).slice();
  x.tinylid_dealloc(a, clip.length * 4);
  x.tinylid_dealloc(o, n * 4);
  if (rc !== 0) return fallback;

  const enIdx = lidLangs.indexOf("en");
  const hiIdx = lidLangs.indexOf("hi");
  const urIdx = lidLangs.indexOf("ur");
  const enP = enIdx >= 0 ? probs[enIdx] : 0;
  const hiP = (hiIdx >= 0 ? probs[hiIdx] : 0) + (urIdx >= 0 ? probs[urIdx] * 0.7 : 0);
  if (Math.max(enP, hiP) < 0.25) return fallback;
  return hiP > enP ? "hi" : "en";
}

function wordsToText(ws) {
  let out = "";
  for (const w of ws) {
    if (w.text === "\n" || w.text === "\n\n") {
      out += w.text;
      continue;
    }
    if (out && !out.endsWith("\n") && !w.join) out += " ";
    out += w.text;
  }
  return out.trim();
}

function cleanText(text, clean) {
  if (!clean) return text.trim();
  return text
    .replace(/\b(um+|uh+|erm+|hmm+)\b[,.]?\s*/gi, "")
    .replace(/\s+([.,!?;:])/g, "$1")
    .replace(/\s{2,}/g, " ")
    .trim();
}

let lastLang = "en";

function transcribePcm(f32, mode = "auto", clean = true) {
  const start = performance.now();
  let lang = mode;
  if (mode === "auto") {
    lang = detectEnOrHi(f32, lastLang);
    lastLang = lang;
  }
  const modelHandle = lang.startsWith("hi") ? modelHi : modelEn;
  const l = putCStr(lang);
  const err = x.tinyasr_alloc(512);
  mem()[err] = 0;
  // BEAM = 1 (greedy full-context second pass — ultra-fast & crisp)
  const f = x.tinyasr_file_new(modelHandle, l[0], 1, err, 512);
  const errMsg = readCStr(err);
  freeBuf(l);
  x.tinyasr_dealloc(err, 512);
  if (!f) throw new Error(errMsg || "tinyasr_file_new failed");

  const words = [];
  const drain = () => {
    for (let r; (r = x.tinyasr_file_next(f)); ) {
      words.push(...JSON.parse(readCStr(r)));
    }
  };

  for (let off = 0; off < f32.length; off += 80000) {
    const ch = f32.subarray(off, Math.min(off + 80000, f32.length));
    withPcm(ch, p => x.tinyasr_file_push(f, p, ch.length));
    drain();
  }
  x.tinyasr_file_finish(f);
  drain();
  x.tinyasr_file_free(f);

  const text = cleanText(wordsToText(words), clean);
  return { text, lang, ms: Math.round(performance.now() - start) };
}

process.stdout.write(JSON.stringify({ type: "ready", ms: Math.round(performance.now() - t0) }) + "\n");

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", line => {
  if (!line.trim()) return;
  let req;
  try {
    req = JSON.parse(line);
  } catch {
    return;
  }
  try {
    const raw = fs.readFileSync(req.pcm_path);
    const f32 = new Float32Array(raw.buffer, raw.byteOffset, Math.floor(raw.byteLength / 4));
    const res = transcribePcm(f32, req.mode || "auto", req.clean !== false);
    process.stdout.write(JSON.stringify({ type: "result", id: req.id, ...res }) + "\n");
  } catch (err) {
    process.stdout.write(JSON.stringify({ type: "error", id: req.id, error: String(err) }) + "\n");
  }
});
