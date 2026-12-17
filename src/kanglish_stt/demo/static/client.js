// Runamarga Live STT: client logic without any DOM (tested in tests.html). Audio framing for /v1/stream and the
// session state built from the service events (speech_start / partial / final / end).

export const SLOT_ORDER = ["loan_type", "amount", "want", "place", "phone"];
export const SLOT_LABELS = { loan_type: "Loan type", amount: "Amount", want: "Want / don't want", place: "Place",
                             phone: "Phone" };
export const STT_TARGET_MS = 150;     // end of speech -> usable text (p90)
export const AGENT_TARGET_MS = 600;   // end of speech -> the agent starts answering (STT + LLM + TTS)
export const LATENCY_OK_MS = STT_TARGET_MS;
const CONFLICT_FLAGS = new Set(["slot_conflict", "negation_near_amount", "corrected"]);

// ---------------------------------------------------------------- audio
// Down-sampler: average of the input samples that fall into each output sample (a box filter, enough against
// aliasing for speech at 48 kHz -> 8 / 16 kHz). Keeps the fractional position between calls (streaming).
export class Downsampler {
  constructor(inRate, outRate) {
    if (outRate > inRate) throw new Error("only down-sampling");
    this.ratio = inRate / outRate;
    this.carry = [];       // input samples not yet consumed
    this.offset = 0;       // fractional start of the next output window within carry
  }
  process(input) {
    const buf = this.carry.length ? Float32Array.from([...this.carry, ...input]) : Float32Array.from(input);
    const out = [];
    let start = this.offset;
    while (start + this.ratio <= buf.length) {
      const a = Math.floor(start), b = Math.floor(start + this.ratio);
      let sum = 0;
      for (let i = a; i < b; i++) sum += buf[i];
      out.push(sum / Math.max(1, b - a));
      start += this.ratio;
    }
    const keep = Math.floor(start);
    this.carry = Array.from(buf.subarray(keep));
    this.offset = start - keep;
    return Float32Array.from(out);
  }
}

export function toPCM16(f32) {
  const out = new Int16Array(f32.length);
  for (let i = 0; i < f32.length; i++) {
    const v = Math.max(-1, Math.min(1, f32[i]));
    out[i] = v < 0 ? Math.round(v * 32768) : Math.round(v * 32767);
  }
  return out;
}

export function peakDbfs(f32) {
  let p = 0;
  for (const v of f32) p = Math.max(p, Math.abs(v));
  return p > 0 ? 20 * Math.log10(p) : -120;
}

export function streamUrl(host, phoneQuality) {
  return `ws://${host}/v1/stream?sample_rate=${phoneQuality ? 8000 : 16000}&slots=1`;
}

// ---------------------------------------------------------------- words
export function scriptOf(word) {
  const kn = /[ಀ-೿]/.test(word), en = /[A-Za-z]/.test(word);
  return kn && en ? "mixed" : kn ? "kn" : en ? "en" : "other";
}

const strip = w => w.replace(/^[.,?!;:"'()]+|[.,?!;:"'()]+$/g, "");

// words of a turn with their script and whether the model was unsure of them
export function tokens(text, lowWords = []) {
  const low = new Set((lowWords || []).map(w => strip(w).toLowerCase()));
  return (text || "").split(/\s+/).filter(Boolean).map(w => ({
    w, script: scriptOf(w), low: low.has(strip(w).toLowerCase()) }));
}

// how many leading words of the new partial are unchanged (the rest fade in as new)
export function stablePrefix(prev, next) {
  let i = 0;
  while (i < prev.length && i < next.length && prev[i] === next[i]) i++;
  return i;
}

// ---------------------------------------------------------------- values
export function formatAmount(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return null;
  const trim = x => (Math.round(x * 100) / 100).toString();
  if (n >= 1e7) return `₹${trim(n / 1e7)} crore`;
  if (n >= 1e5) return `₹${trim(n / 1e5)} lakh`;
  return "₹" + Math.round(n).toLocaleString("en-IN");
}

export function maskPhone(p) {
  const d = String(p || "").replace(/\D/g, "");
  return d.length <= 4 ? d : d.slice(0, 2) + "•".repeat(d.length - 4) + d.slice(-2);
}

export function slotText(name, v) {
  if (v === null || v === undefined || (Array.isArray(v) && !v.length)) return null;
  if (name === "amount") return formatAmount(v);
  if (name === "want") return v === "dont" ? "Doesn't want" : v === "want" ? "Wants" : String(v);
  if (name === "phone") return maskPhone(v);
  if (name === "loan_type") return String(v).replace(/^\w/, c => c.toUpperCase()) + " loan";
  if (Array.isArray(v)) return v.join(", ");
  return String(v);
}

export function percentile(xs, f) {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  return s[Math.min(s.length - 1, Math.floor(f * (s.length - 1)))];
}

// ---------------------------------------------------------------- session
export class Session {
  constructor() { this.reset(); }

  reset() {
    this.turns = [];            // finished turns (finals that are not "joined")
    this.dropped = [];          // turns the service dropped: kept visible (greyed) with the reason, never silently removed
    this.partial = null;        // {utterance, words: [...], newFrom}
    this.candidate = null;      // {utterance, text, sttMs, ...}: usable text before the end of the turn is confirmed
    this.cancelled = 0;
    this.speaking = false;
    this.slots = {};            // name -> {value, text, confidence, turn, changed, conflict, history: [...]}
    this.model = null;
    this.ended = false;
    this.startedAt = null;
  }

  // returns what changed, for the UI: "speech" | "partial" | "final" | "end" | "ready" | "error" | null
  handle(ev, now = Date.now()) {
    if (!ev || typeof ev !== "object") return null;
    switch (ev.type) {
      case "ready":
        this.model = ev.model; this.startedAt = now; return "ready";
      case "speech_start":
        this.speaking = true; this.partial = { utterance: ev.utterance, words: [], newFrom: 0 }; return "speech";
      case "partial": {
        const words = (ev.text || "").split(/\s+/).filter(Boolean);
        const prev = this.partial && this.partial.utterance === ev.utterance ? this.partial.words : [];
        this.partial = { utterance: ev.utterance, words, newFrom: stablePrefix(prev, words) };
        return "partial";
      }
      case "final_candidate":
        this.candidate = { utterance: ev.utterance, text: ev.text || "", tokens: tokens(ev.text, ev.low_confidence_words),
                           sttMs: num(ev.stt_latency_ms), silenceMs: num(ev.silence_ms), decodeMs: num(ev.decode_ms),
                           reused: !!ev.reused, at: now };
        this.partial = null;
        return "candidate";
      case "candidate_cancelled":
        if (this.candidate) {  // the speaker went on: the words stay on screen as the start of the same turn
          this.partial = { utterance: ev.utterance, words: this.candidate.text.split(/\s+/).filter(Boolean), newFrom: 1e9 };
        }
        this.candidate = null; this.cancelled += 1;
        return "cancelled";
      case "turn_discarded": {  // the service dropped this turn: keep what was seen, with the reason
        const seen = this.candidate && this.candidate.utterance === ev.utterance ? this.candidate.text
          : this.partial && this.partial.utterance === ev.utterance ? this.partial.words.join(" ") : "";
        this.dropped.push({ utterance: ev.utterance, reason: ev.reason || "", text: ev.text || seen, seen,
                            levelDb: num(ev.level_db), callerDb: num(ev.caller_db), gateDb: num(ev.gate_db),
                            start: ev.start, end: ev.end, receivedAt: now });
        this.speaking = false; this.partial = null; this.candidate = null; this.discarded = (this.discarded || 0) + 1;
        return "discarded";
      }
      case "end_of_turn":
        this.lastEot = { utterance: ev.utterance, reason: ev.reason, eotMs: num(ev.eot_latency_ms), p: num(ev.p_end) };
        return "eot";
      case "final": {
        if (ev.joined) return null;   // the separate turns are shown; the joined text is for whole-turn consumers
        this.speaking = false; this.partial = null;
        const cand = this.candidate && this.candidate.utterance === ev.utterance ? this.candidate : null;
        this.candidate = null;
        const turn = {
          index: this.turns.length, utterance: ev.utterance, text: ev.text || "", raw: ev.raw || "",
          start: ev.start, end: ev.end, confidence: ev.confidence, lowWords: ev.low_confidence_words || [],
          tokens: tokens(ev.text, ev.low_confidence_words), flags: ev.flags || [], slots: ev.slots || {},
          latency: latencyOf(ev, cand), receivedAt: now, forcedCut: !!ev.forced_cut, merged: ev.merged_pauses || 0,
          eot: ev.end_of_turn || (this.lastEot && this.lastEot.utterance === ev.utterance ? this.lastEot : null),
        };
        this.turns.push(turn);
        this._updateSlots(turn);
        return "final";
      }
      case "end":
        this.ended = true; this.speaking = false; this.partial = null; return "end";
      case "error":
        return "error";
      default:
        return null;
    }
  }

  _updateSlots(turn) {
    const conflictTurn = turn.flags.some(f => CONFLICT_FLAGS.has(f));
    for (const s of Object.values(this.slots)) s.changed = false;
    for (const name of SLOT_ORDER) {
      const v = turn.slots[name];
      const text = slotText(name, v);
      if (text === null) {
        if (conflictTurn && name === "amount" && this.slots.amount) this.slots.amount.conflict = true;
        continue;
      }
      const old = this.slots[name];
      const changed = !!old && old.text !== text;
      this.slots[name] = {
        value: v, text, confidence: turn.confidence, turn: turn.index, changed,
        conflict: changed || (conflictTurn && (name === "amount" || name === "want")),
        history: [...(old ? old.history : []), { turn: turn.index, text }],
      };
    }
  }

  summary() {
    const stt = this.turns.map(t => t.latency.stt).filter(x => x !== null);
    const eot = this.turns.map(t => t.latency.eot).filter(x => x !== null);
    const avg = xs => (xs.length ? Math.round(xs.reduce((a, b) => a + b, 0) / xs.length) : null);
    return {
      turns: this.turns.length,
      avg_latency_ms: avg(stt),
      p90_latency_ms: stt.length ? Math.round(percentile(stt, 0.9)) : null,
      end_of_turn_avg_ms: avg(eot),
      end_of_turn_p90_ms: eot.length ? Math.round(percentile(eot, 0.9)) : null,
      within_target: stt.filter(x => x <= STT_TARGET_MS).length,
      cancelled_candidates: this.cancelled,
      slots_captured: SLOT_ORDER.filter(n => this.slots[n]).length,
      slots: Object.fromEntries(SLOT_ORDER.filter(n => this.slots[n]).map(n => [n, this.slots[n].text])),
      flagged_turns: this.turns.filter(t => t.flags.length).length,
    };
  }

  toJSON(settings = {}) {
    return {
      app: "Runamarga Live STT", model: this.model, settings, summary: this.summary(),
      turns: this.turns.map(t => ({ index: t.index, start: t.start, end: t.end, text: t.text, raw: t.raw,
                                    confidence: t.confidence, low_confidence_words: t.lowWords, flags: t.flags,
                                    slots: t.slots, latency_ms: t.latency, end_of_turn: t.eot, forced_cut: t.forcedCut })),
    };
  }
}

const num = x => (typeof x === "number" && isFinite(x) ? x : null);

// per-turn latency (ms). stt = end of speech -> usable text: the candidate's latency when the stream sends
// candidates, else the whole wait + model + clean-up + slots. eot = end of speech -> end of turn confirmed.
export function latencyOf(ev, cand = null) {
  const parts = { wait: num(ev.endpoint_wait_ms), model: num(ev.model_ms), cleanup: num(ev.post_ms), slots: num(ev.slots_ms) };
  const known = Object.values(parts).filter(x => x !== null);
  const total = known.length ? Math.round(known.reduce((a, b) => a + b, 0)) : null;
  const stt = cand && cand.sttMs !== null ? Math.round(cand.sttMs) : num(ev.stt_latency_ms) ?? total;
  const eot = num(ev.eot_latency_ms) !== null ? Math.round(ev.eot_latency_ms) : total;
  return { ...parts, total, stt, eot, candidate: !!cand };
}

export function latencyStatus(ms, target = STT_TARGET_MS) {
  return ms === null || ms === undefined ? "unknown" : ms <= target ? "ok" : "slow";
}

// microphone choice: loopback devices record the speakers, Bluetooth "Headphones" carry no microphone
export function isLoopback(label) {
  return /stereo mix|what u hear|loopback|wave out|cable output|monitor of/.test((label || "").toLowerCase());
}

// the microphone to use: the saved one if it is still there and not a loopback, else the first real microphone;
// never a loopback device unless it is the only input there is
export function pickMic(devices, savedId) {
  const mics = (devices || []).filter(d => d.kind === "audioinput");
  const saved = mics.find(d => d.deviceId === savedId && !isLoopback(d.label));
  if (saved) return saved.deviceId;
  const real = mics.find(d => d.deviceId !== "default" && d.deviceId !== "communications" && !isLoopback(d.label))
            || mics.find(d => !isLoopback(d.label));
  return real ? real.deviceId : (mics[0] ? mics[0].deviceId : "");
}

export function deviceWarning(label) {
  const l = (label || "").toLowerCase();
  if (/stereo mix|what u hear|loopback|wave out|cable output|monitor of/.test(l))
    return "This input records what the computer plays, not your voice. Choose a microphone.";
  if (/headphones|earbuds|buds|airpods/.test(l) && !/headset|hands-free|handsfree|microphone|mic/.test(l))
    return "Bluetooth earbuds: choose their \"Headset\" / \"Hands-Free\" input; this one may carry no microphone.";
  return "";
}

// why a turn was dropped, in words for the transcript (turn_discarded reasons from the service)
export function dropReason(d) {
  if (d.reason === "quieter than the caller") {
    const diff = d.levelDb !== null && d.callerDb !== null ? ` (${(d.levelDb - d.callerDb).toFixed(1)} dB vs your enrolled level, limit −${d.gateDb ?? "?"} dB)` : "";
    return `dropped by the loudness gate${diff}`;
  }
  if (d.reason === "not the caller's voice") return "dropped by the voice lock";
  if (d.reason === "no words") return "dropped: no words recognised";
  if (d.reason === "too short") return "dropped: too short to be a turn";
  return `dropped: ${d.reason || "unknown reason"}`;
}
