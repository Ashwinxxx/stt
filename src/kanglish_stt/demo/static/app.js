// Runamarga Live STT: page wiring (microphone, WebSocket, rendering). Logic lives in client.js.
import { AGENT_TARGET_MS, Downsampler, SLOT_LABELS, SLOT_ORDER, STT_TARGET_MS, Session, deviceWarning, isLoopback,
         latencyStatus, peakDbfs, pickMic, streamUrl, toPCM16, tokens, dropReason } from "./client.js";

const $ = id => document.getElementById(id);
const session = new Session();
const MIC_KEY = "runamarga.live.mic";
let ws = null, ctx = null, stream = null, node = null, analyser = null, ds = null, pending = [], ready = false;
let clockTimer = null, meterTimer = null, quietSince = null, info = {}, deviceWarn = "";
const FRAME_S = 0.02;  // 20 ms frames to the server
// "Save to benchmark" (docs/BENCHMARK.md): the audio sent this session, so one turn can be cut out by its own
// stream-time start / end. Kept for the last SENT_KEEP_S seconds only.
const SENT_KEEP_S = 600;
let sent = [], sentStart = 0, sentRate = 8000, sessionId = "";

// ---------------------------------------------------------------- header chips (live settings, re-read every 5 s)
async function loadInfo() {
  try {
    info = await (await fetch("/api/info")).json();
  } catch { $("chip-model").textContent = "Model unavailable"; return; }
  $("chip-model").innerHTML = `Model <strong>${esc(info.name)}</strong>`;
  const turnEnd = info.turn_mode === "candidate"
    ? [`candidate ${info.candidate_silence_ms} ms · end ≤ ${info.fallback_ms} ms`,
       `Usable text after ${info.candidate_silence_ms} ms of silence; the turn ends after ${info.fallback_ms} ms of silence.`]
    : [`${Math.round(info.min_silence * 1000)} ms silence`, "A turn ends after this much silence."];
  const chips = [
    ["Clean-up", info.postprocess ? "on" : "off", "Place names, amount-unit safety net and English words back to Latin script."],
    ["Back-translit", info.backtranslit === "auto" ? "auto lexicon" : info.backtranslit, "Which Kannada words are protected: learned from data, no hand-written lists."],
    ["Turn end", ...turnEnd],
  ];
  document.querySelectorAll("#chips .chip.live").forEach(c => c.remove());
  for (const [k, v, tip] of chips) {
    const s = document.createElement("span");
    s.className = "chip live"; s.dataset.tip = tip; s.innerHTML = `${k} <strong>${esc(v)}</strong>`;
    $("chips").appendChild(s);
  }
}
loadInfo();
setInterval(loadInfo, 5000);

// ---------------------------------------------------------------- microphone choice
function storedMic() { try { return localStorage.getItem(MIC_KEY) || ""; } catch { return ""; } }
function storeMic(id) { try { localStorage.setItem(MIC_KEY, id); } catch { /* private window: not remembered */ } }

async function listMics() {
  let devs = [];
  try { devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audioinput"); } catch { return; }
  const sel = $("device-select");
  sel.innerHTML = "";
  if (!devs.some(d => d.label)) {  // no permission yet: the browser hides the names until the first start
    sel.innerHTML = `<option value="">Default microphone (names appear after the first start)</option>`;
    return;
  }
  const want = pickMic(devs, storedMic());  // the saved choice, never an automatic loopback device
  for (const d of devs) {
    const o = document.createElement("option");
    o.value = d.deviceId; o.textContent = (d.label || "Microphone") + (isLoopback(d.label) ? "  (not a microphone)" : "");
    if (d.deviceId === want) o.selected = true;
    sel.appendChild(o);
  }
  checkDevice();
}
function checkDevice() {
  const sel = $("device-select"), label = sel.selectedOptions[0]?.textContent || "";
  deviceWarn = deviceWarning(label);
  hint(deviceWarn);
}
$("device-select").addEventListener("change", () => {
  const sel = $("device-select");  // only real microphones are remembered
  if (!isLoopback(sel.selectedOptions[0]?.textContent)) storeMic(sel.value);
  checkDevice();
  if (ws) { stop(); setStatus("Microphone changed: press the button to start again."); }
});
navigator.mediaDevices?.addEventListener?.("devicechange", listMics);
listMics();

// ---------------------------------------------------------------- start / stop
$("mic").addEventListener("click", () => (ws ? stop() : start()));

async function start() {
  session.reset();
  $("turns").innerHTML = "";
  renderAll();
  setStatus("Starting…");
  const rate = $("phone").checked ? 8000 : 16000, id = $("device-select").value;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: id ? { exact: id } : undefined, channelCount: 1,
      echoCancellation: false, noiseSuppression: false, autoGainControl: true } });
  } catch (e) {
    setStatus("Microphone not available"); hint(`The browser gave no microphone: ${e.message}`); return;
  }
  let track = stream.getAudioTracks()[0];
  if (isLoopback(track.label) && !id) {  // the system default is a loopback device: switch to a real microphone
    const devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audioinput");
    const real = pickMic(devs, storedMic());
    if (real && !isLoopback(devs.find(d => d.deviceId === real)?.label)) {
      stream.getTracks().forEach(t => t.stop());
      stream = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: { exact: real }, channelCount: 1,
        echoCancellation: false, noiseSuppression: false, autoGainControl: true } });
      track = stream.getAudioTracks()[0];
    }
  }
  await listMics();
  const sel = $("device-select");
  const settingsId = track.getSettings ? track.getSettings().deviceId : "";
  if (settingsId) {
    sel.value = settingsId;
    if (!isLoopback(track.label)) storeMic(settingsId);  // never remember a loopback device
  }
  $("device").textContent = "";
  checkDevice();
  ctx = new AudioContext();
  await ctx.audioWorklet.addModule("/static/worklet.js");
  const src = ctx.createMediaStreamSource(stream);
  node = new AudioWorkletNode(ctx, "capture");
  analyser = ctx.createAnalyser(); analyser.fftSize = 1024;
  const sink = ctx.createGain(); sink.gain.value = 0;  // keeps the graph running without playing anything back
  src.connect(node); src.connect(analyser); node.connect(sink); sink.connect(ctx.destination);
  ds = new Downsampler(ctx.sampleRate, rate);
  pending = []; ready = false;
  sent = []; sentStart = 0; sentRate = rate; sessionId = new Date().toISOString().replace(/[^0-9]/g, "").slice(0, 14);
  ws = new WebSocket(streamUrl(location.host, $("phone").checked));
  ws.binaryType = "arraybuffer";
  ws.onmessage = m => onEvent(JSON.parse(m.data));
  ws.onclose = () => { if (ws) finish("Connection closed."); };
  ws.onerror = () => hint("The STT service did not answer. Is the demo server running?");
  node.port.onmessage = e => {
    pending.push(...ds.process(e.data));
    const n = Math.round(rate * FRAME_S);
    while (ready && pending.length >= n) {
      const f = Float32Array.from(pending.splice(0, n));
      ws.send(toPCM16(f).buffer);
      keepSent(f);
    }
  };
  $("mic").classList.add("live"); $("mic").setAttribute("aria-label", "Stop live session");
  $("phone").disabled = true; $("export").disabled = true; $("save").disabled = true;
  stage({ mic: "on" });
  const t0 = Date.now();
  clockTimer = setInterval(() => { $("clock").textContent = mmss((Date.now() - t0) / 1000); }, 250);
  meterTimer = setInterval(meter, 60);
  quietSince = Date.now();
}

function stop() {
  setStatus("Finishing the last turn…");
  stopAudio();
  if (ws && ws.readyState === WebSocket.OPEN) {
    if (pending.length) ws.send(toPCM16(Float32Array.from(pending.splice(0))).buffer);
    ws.send("end");
  } else finish("Stopped.");
}

function stopAudio() {
  if (node) node.port.onmessage = null;
  if (stream) stream.getTracks().forEach(t => t.stop());
  if (ctx) ctx.close();
  clearInterval(meterTimer); clearInterval(clockTimer);
  stream = ctx = node = analyser = null;
  $("meter-bar").style.width = "0"; $("meter-db").textContent = "– dB";
}

function finish(msg) {
  const w = ws; ws = null;
  if (w && w.readyState <= 1) w.close();
  stopAudio();
  $("mic").classList.remove("live"); $("mic").setAttribute("aria-label", "Start live session");
  $("phone").disabled = false;
  $("export").disabled = $("save").disabled = session.turns.length === 0;
  stage({});
  setStatus(session.turns.length ? `${msg} ${session.turns.length} turn(s). Export or save below.` : msg);
  renderLive();
}

// ---------------------------------------------------------------- events
function onEvent(ev) {
  const what = session.handle(ev);
  if (what === "ready") { ready = true; setStatus("Listening… speak in Kannada, English or both."); }
  else if (what === "speech") { stage({ mic: "on", vad: "active" }); renderLive(); }
  else if (what === "partial" || what === "cancelled") { stage({ mic: "on", vad: "active", stt: "active" }); renderLive(); }
  else if (what === "candidate") {
    stage({ mic: "on", stt: "on", cleanup: "active" }); renderLive(); lastLatency(session.candidate.sttMs);
  } else if (what === "eot") stage({ mic: "on", slots: "active" });
  else if (what === "final") {
    const t = session.turns[session.turns.length - 1];
    if (!ev.joined) t.rawEvent = ev;   // the service's own final event, saved with the turn on "Save to benchmark"
    setTimeout(() => ws && stage({ mic: "on" }), 400);
    renderLive(); renderTurn(t); renderSlots(); renderSummary(); lastLatency(t.latency.stt);
  } else if (what === "discarded") { renderLive(); renderDropped(session.dropped[session.dropped.length - 1]); stage({ mic: "on" }); }
  else if (what === "end") finish("Session ended.");
  else if (what === "error") hint(ev.message || "error from the STT service");
}

// ---------------------------------------------------------------- pipeline strip
function stage(states) {
  document.querySelectorAll("#pipeline li").forEach(li => {
    const s = states[li.dataset.stage];
    li.classList.toggle("on", !!s); li.classList.toggle("active", s === "active");
  });
}

// ---------------------------------------------------------------- rendering
function renderAll() { renderSlots(); renderSummary(); renderLive(); lastLatency(null); }

function words(toks, newFrom = 1e9) {
  return toks.map((k, i) => `<span class="w ${k.script}${k.low ? " low" : ""}${i >= newFrom ? " new" : ""}"${k.low ? ' data-tip="The model was not sure of this word."' : ""}>${esc(k.w)}</span>`).join(" ");
}

function renderLive() {  // the bubble of the turn in progress: live partial words, or the candidate text
  let live = $("live-bubble");
  const p = session.partial, c = session.candidate;
  if (!p && !c) { if (live) live.remove(); return; }
  if (!live) {
    live = document.createElement("div");
    live.id = "live-bubble";
    live.innerHTML = `<div class="meta"></div><div class="text"></div>`;
    $("turns").appendChild(live);
  }
  if (c) {
    live.className = "bubble candidate";
    const st = latencyStatus(c.sttMs);
    live.querySelector(".meta").innerHTML = `<span class="state">usable text</span><span>·</span><span>waiting for the end of the turn</span>
      <span class="pill ${st}" data-tip="End of your speech to this text">${ms(c.sttMs)}</span>`;
    live.querySelector(".text").innerHTML = words(c.tokens);
  } else {
    live.className = "bubble live";
    live.querySelector(".meta").textContent = "speaking…";
    live.querySelector(".text").innerHTML = p.words.length
      ? words(p.words.map(w => tokens(w)[0]), p.newFrom) : `<span class="typing"><i></i><i></i><i></i></span>`;
  }
  scrollDown();
}

function renderDropped(d) {  // a dropped turn stays in the transcript, greyed, with the reason (never silently removed)
  if (!d) return;
  if (!d.text) return;   // breath / click / too short, with no words seen: nothing to show
  $("empty")?.remove();
  const el = document.createElement("div");
  el.className = "bubble dropped";
  const time = new Date(d.receivedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  el.innerHTML = `<div class="meta"><span>${time}</span><span>·</span><span class="reason">${esc(dropReason(d))}</span></div>
    <div class="text">${d.text ? esc(d.text) : `<span class="muted">(no words)</span>`}</div>`;
  $("turns").appendChild(el);
  scrollDown();
}

function renderTurn(t) {
  $("empty")?.remove();
  const el = document.createElement("div");
  el.className = "bubble";
  const time = new Date(t.receivedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const flags = t.flags.map(f => `<span class="flag" data-tip="${esc(FLAG_TIPS[f] || f)}">${esc(f.replace(/_/g, " "))}</span>`).join(" ");
  const L = t.latency, eot = t.eot || {};
  const reason = eot.reason === "detector" ? "turn detector" : eot.reason === "silence" ? "silence limit" : eot.reason || "";
  const parts = L.candidate
    ? `model ${ms(L.model)} · clean-up ${ms(L.cleanup)} · slots ${ms(L.slots)}`
    : `silence ${ms(L.wait)} · model ${ms(L.model)} · clean-up ${ms(L.cleanup)} · slots ${ms(L.slots)}`;
  el.innerHTML = `
    <div class="meta"><span>${time}</span><span>·</span><span>turn ${t.index + 1}</span>
      ${t.confidence !== null && t.confidence !== undefined ? `<span>·</span><span data-tip="Average word confidence of the model for this turn">${Math.round(t.confidence * 100)}% sure</span>` : ""}
      ${reason ? `<span class="eot" data-tip="What ended the turn">${esc(reason)}</span>` : ""}
      ${t.merged ? `<span class="eot" data-tip="You paused and went on: the text before the pause is merged into this turn">merged ${t.merged} pause${t.merged > 1 ? "s" : ""}</span>` : ""} ${flags}</div>
    <div class="text">${t.tokens.length ? words(t.tokens) : `<span class="muted">(nothing recognised)</span>`}</div>
    <div class="lat2">
      <span data-tip="End of your speech to usable text. Target ≤ ${STT_TARGET_MS} ms (p90).">STT <span class="pill ${latencyStatus(L.stt)}">${ms(L.stt)}</span></span>
      <span data-tip="End of your speech to the end of the turn being confirmed (when the agent may answer). Full agent target ≤ ${AGENT_TARGET_MS} ms including LLM and TTS.">End of turn <span class="pill ${latencyStatus(L.eot, AGENT_TARGET_MS)}">${ms(L.eot)}</span></span>
      <span class="parts">${parts}</span>
    </div>`;
  if (t.rawEvent) {
    const b = document.createElement("button");
    b.className = "bench-save";
    b.textContent = "Save to benchmark";
    b.setAttribute("data-tip", "Save this turn (audio + result) as a benchmark response. Your own test speech only.");
    b.addEventListener("click", () => saveTurnToBench(t, b));
    el.querySelector(".lat2").appendChild(b);
  }
  $("turns").appendChild(el);
  scrollDown();
}

// ---------------------------------------------------------------- save one turn to the benchmark
function keepSent(f) {
  sent.push(f);
  let n = sent.reduce((a, x) => a + x.length, 0);
  while (n - sent[0].length > SENT_KEEP_S * sentRate) { n -= sent[0].length; sentStart += sent[0].length; sent.shift(); }
}
function sliceSent(a, b) {   // samples [a, b) of the session's sent audio (absolute sample positions)
  const out = new Float32Array(Math.max(0, b - a));
  let pos = sentStart;
  for (const f of sent) {
    const lo = Math.max(a, pos), hi = Math.min(b, pos + f.length);
    if (hi > lo) out.set(f.subarray(lo - pos, hi - pos), lo - a);
    pos += f.length;
  }
  return out;
}
async function saveTurnToBench(t, btn) {
  const ev = t.rawEvent;
  const a = Math.max(0, Math.floor(ev.start * sentRate)), b = Math.ceil(ev.end * sentRate);
  if (a < sentStart) { toast("This turn's audio is no longer kept (older than 10 minutes).", "err"); return; }
  const ref = window.prompt("Reference text for this turn (optional, for WER / CER / slots). Your own test speech only.", "");
  if (ref === null) return;
  btn.disabled = true;
  try {
    const r = await fetch("/api/bench/live", { method: "POST", body: toPCM16(sliceSent(a, b)).buffer,
      headers: { "X-Event": encodeURIComponent(JSON.stringify(ev)), "X-Sample-Rate": String(sentRate),
                 "X-Session": sessionId, "X-Reference": encodeURIComponent(ref) } });
    if (!r.ok) throw new Error(await r.text());
    const j = await r.json();
    btn.textContent = `Saved #${j.response_id}`;
    toast(`Saved to the benchmark (response #${j.response_id}, run #${j.run_id}).`, "ok");
  } catch (e) {
    btn.disabled = false;
    toast(`Not saved: ${e.message}`, "err");
  }
}

function renderSlots() {
  const box = $("slots");
  if (!box.children.length) {
    box.innerHTML = SLOT_ORDER.map(n => `
      <div class="slot empty" id="slot-${n}">
        <div class="name"><span>${SLOT_LABELS[n]}</span><span class="tags"></span></div>
        <div class="value">Not heard yet</div><div class="was"></div>
        <div class="conf" data-tip="Model confidence for the turn this came from"><div></div></div>
      </div>`).join("");
  }
  for (const n of SLOT_ORDER) {
    const s = session.slots[n], el = $(`slot-${n}`);
    if (!s) {
      el.className = "slot empty"; el.querySelector(".value").textContent = "Not heard yet";
      el.querySelector(".tags").innerHTML = ""; el.querySelector(".was").textContent = "";
      el.querySelector(".conf > div").style.width = "0"; continue;
    }
    const wasFilled = !el.classList.contains("empty");
    el.className = `slot${wasFilled ? "" : " filled"}${s.conflict ? " conflict" : s.changed ? " changed" : ""}`;
    el.querySelector(".value").textContent = s.text;
    const prev = s.history.length > 1 ? s.history[s.history.length - 2].text : null;
    el.querySelector(".was").textContent = prev && prev !== s.text ? `was ${prev}` : "";
    el.querySelector(".tags").innerHTML = s.conflict
      ? `<span class="tag conflict" data-tip="Said differently or negated (e.g. 'ಐದು ಕೋಟಿ … ಇಲ್ಲ'): confirm with the customer.">check</span>`
      : s.changed ? `<span class="tag changed" data-tip="Changed in the last turn">changed</span>` : "";
    el.querySelector(".conf > div").style.width = `${Math.round((s.confidence ?? 0) * 100)}%`;
  }
}

function renderSummary() {
  const s = session.summary();
  $("s-turns").textContent = s.turns;
  $("s-avg").textContent = ms(s.avg_latency_ms);
  $("s-p90").textContent = ms(s.p90_latency_ms);
  $("s-eot").textContent = ms(s.end_of_turn_p90_ms);
  $("s-slots").textContent = `${s.slots_captured} / ${SLOT_ORDER.length}`;
  $("s-cancel").textContent = s.cancelled_candidates;
  $("s-within").textContent = s.turns ? `${s.within_target} of ${s.turns} turns within` : "–";
}

function lastLatency(v) {
  const el = $("last-lat");
  el.textContent = v === null || v === undefined ? "–" : `${Math.round(v)} ms`;
  el.className = `last-num mono ${v === null || v === undefined ? "" : latencyStatus(v)}`;
}

// ---------------------------------------------------------------- meter
function meter() {
  if (!analyser) return;
  const buf = new Float32Array(analyser.fftSize);
  analyser.getFloatTimeDomainData(buf);
  const db = peakDbfs(buf);
  $("meter-bar").style.width = `${Math.max(0, Math.min(100, ((db + 60) / 60) * 100))}%`;
  $("meter-db").textContent = db <= -119 ? "−∞ dB" : `${db.toFixed(0)} dB`;
  if (db > -50) { quietSince = Date.now(); hint(deviceWarn); }
  else if (Date.now() - quietSince > 4000) hint(deviceWarn || "No sound from this microphone. Choose another input above, or check Chrome site settings → Microphone / Windows Sound → Input.");
}

// ---------------------------------------------------------------- export / save
$("export").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(payload(), null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `runamarga-live-stt-${new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19)}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});

$("save").addEventListener("click", async () => {
  $("save").disabled = true;
  try {
    const r = await fetch("/api/sessions", { method: "POST", headers: { "Content-Type": "application/json" },
                                             body: JSON.stringify(payload()) });
    const j = await r.json();
    if (!r.ok) throw new Error(j.detail || r.statusText);
    toast(`Saved to the local database (session #${j.id}).`, "ok");
  } catch (e) {
    toast(`Not saved: ${e.message}`, "err");
    $("save").disabled = false;
  }
});

function payload() {
  return { ...session.toJSON({ phone_quality: $("phone").checked, ...info }), title: $("title").value.trim(),
           saved_by: "demo" };
}

// ---------------------------------------------------------------- helpers
const FLAG_TIPS = {
  low_confidence: "The model was unsure of some words.", empty_text: "Speech was heard but no words came out.",
  slot_conflict: "An amount or loan type differs from what was said before.", repeated: "Nearly the same as the previous turn.",
  corrected: "Starts with a negation right after an amount: a correction?", negation_near_amount: "A negation close to an amount.",
  forced_cut: "Cut at the 8-second limit: a word may be split.",
  ambiguous_amount: "Two amounts said back to back (e.g. fifty thousand sixty thousand): which one is meant? Ask again.",
};
function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function ms(v) { return v === null || v === undefined ? "–" : `${Math.round(v)} ms`; }
function mmss(s) { return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`; }
function setStatus(t) { $("status").textContent = t; }
function hint(t) { const h = $("hint"); h.textContent = t; h.hidden = !t; }
function toast(t, kind) { const el = $("toast"); el.textContent = t; el.className = `toast ${kind}`; el.hidden = false; }
function scrollDown() { const b = $("turns"); b.scrollTop = b.scrollHeight; }
renderAll();
