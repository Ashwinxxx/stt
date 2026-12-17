// Tests of the WebSocket client logic (client.js). Run by tests/unit/test_live_demo.py in headless Chrome, or open
// /static/tests.html. The page title becomes "TESTS PASS n" or "TESTS FAIL n".
import { Downsampler, Session, deviceWarning, dropReason, formatAmount, isLoopback, latencyOf, latencyStatus, maskPhone, peakDbfs,
         percentile, pickMic, scriptOf, slotText, stablePrefix, streamUrl, toPCM16, tokens } from "./client.js";

const results = [];
const test = (name, fn) => {
  try { fn(); results.push(["PASS", name]); } catch (e) { results.push(["FAIL", `${name}: ${e.message}`]); }
};
const eq = (a, b, m = "") => { const A = JSON.stringify(a), B = JSON.stringify(b); if (A !== B) throw new Error(`${m} ${A} != ${B}`); };
const ok = (c, m = "") => { if (!c) throw new Error(m || "not true"); };
const near = (a, b, tol, m = "") => { if (Math.abs(a - b) > tol) throw new Error(`${m} ${a} vs ${b}`); };

// ---------------------------------------------------------------- audio framing
test("downsample 48k -> 8k: length and DC level, across chunk boundaries", () => {
  const d = new Downsampler(48000, 8000);
  let n = 0;
  for (const len of [128, 128, 77, 1000, 3]) { const y = d.process(new Float32Array(len).fill(0.5)); n += y.length;
    y.forEach(v => near(v, 0.5, 1e-6)); }
  near(n, Math.floor((128 * 2 + 77 + 1000 + 3) / 6), 1, "samples");
});
test("downsample 44.1k -> 16k keeps the total duration", () => {
  const d = new Downsampler(44100, 16000);
  let n = 0;
  for (let i = 0; i < 100; i++) n += d.process(new Float32Array(441)).length;
  near(n, 16000, 2);
});
test("downsample a tone keeps its amplitude (1 kHz at 48k -> 16k)", () => {
  const d = new Downsampler(48000, 16000);
  const x = Float32Array.from({ length: 4800 }, (_, i) => 0.5 * Math.sin(2 * Math.PI * 1000 * i / 48000));
  const y = d.process(x);
  ok(Math.max(...y.map(Math.abs)) > 0.4, "amplitude");
});
test("downsample refuses up-sampling", () => { let t = false; try { new Downsampler(8000, 16000); } catch { t = true; } ok(t); });
test("PCM16: scale, clipping, little-endian bytes", () => {
  eq(Array.from(toPCM16(Float32Array.from([0, 0.5, -1, 2, -2]))), [0, 16384, -32768, 32767, -32768]);
  const b = new Uint8Array(toPCM16(Float32Array.from([0.5])).buffer); eq(Array.from(b), [0, 64]);
});
test("peak dBFS", () => { near(peakDbfs(Float32Array.from([0.5, -0.1])), -6.02, 0.01); eq(peakDbfs(new Float32Array(4)), -120); });
test("stream URL: phone quality 8 kHz with slots", () => {
  eq(streamUrl("127.0.0.1:8092", true), "ws://127.0.0.1:8092/v1/stream?sample_rate=8000&slots=1");
  eq(streamUrl("localhost:8092", false), "ws://localhost:8092/v1/stream?sample_rate=16000&slots=1");
});

// ---------------------------------------------------------------- words
test("script of a word", () => { eq(scriptOf("loan"), "en"); eq(scriptOf("ಬೇಕು"), "kn"); eq(scriptOf("loanಗೆ"), "mixed"); eq(scriptOf("12"), "other"); });
test("tokens mark low-confidence words (punctuation ignored)", () => {
  const t = tokens("ನಂಗೆ loan, ಬೇಕು", ["loan"]); eq(t.map(x => [x.script, x.low]), [["kn", false], ["en", true], ["kn", false]]);
});
test("partial words: stable prefix", () => { eq(stablePrefix(["a", "b", "c"], ["a", "b", "d", "e"]), 2); eq(stablePrefix([], ["a"]), 0); });

// ---------------------------------------------------------------- values
test("amounts in Indian units", () => {
  eq(formatAmount(5e7), "₹5 crore"); eq(formatAmount(2.5e5), "₹2.5 lakh"); eq(formatAmount(50000), "₹50,000");
  eq(formatAmount(null), null);
});
test("phone numbers are masked", () => { eq(maskPhone("1234567890"), "12••••••90"); });
test("slot texts", () => {
  eq(slotText("want", "dont"), "Doesn't want"); eq(slotText("loan_type", "home"), "Home loan");
  eq(slotText("place", ["Mysuru", "Udupi"]), "Mysuru, Udupi"); eq(slotText("place", []), null); eq(slotText("amount", null), null);
});
test("p90", () => { eq(percentile([5, 1, 3, 2, 4, 6, 7, 8, 9, 10], 0.9), 9); eq(percentile([], 0.9), null); });
test("latency parts and status (STT target 150 ms)", () => {
  const l = latencyOf({ endpoint_wait_ms: 412.3, model_ms: 48.9, post_ms: 3.1, slots_ms: 1.2 });
  eq(l.total, 466); eq(l.stt, 466); eq(l.eot, 466); eq(latencyStatus(l.stt), "slow");
  eq(latencyStatus(150), "ok"); eq(latencyStatus(151), "slow"); eq(latencyStatus(null), "unknown");
  eq(latencyStatus(590, 600), "ok"); eq(latencyOf({ model_ms: 50 }).total, 50);
  const c = latencyOf({ model_ms: 50, eot_latency_ms: 230 }, { sttMs: 112.4 });
  eq(c.stt, 112); eq(c.eot, 230); ok(c.candidate);
});
test("microphone choice: saved real mic kept; never an automatic loopback", () => {
  const D = (id, label) => ({ kind: "audioinput", deviceId: id, label });
  const devs = [D("default", "Default - Stereo Mix (Realtek(R) Audio)"), D("sm", "Stereo Mix (Realtek(R) Audio)"),
                D("bt", "Headset (OnePlus Nord Buds 2r Hands-Free)"), { kind: "audiooutput", deviceId: "o", label: "Speakers" }];
  eq(pickMic(devs, "bt"), "bt");            // the saved choice
  eq(pickMic(devs, "sm"), "bt");            // a saved loopback is not used
  eq(pickMic(devs, "gone"), "bt");          // saved device unplugged: the first real microphone
  eq(pickMic(devs, ""), "bt");              // default resolves to Stereo Mix: skipped
  eq(pickMic([D("sm", "Stereo Mix")], ""), "sm");  // only a loopback exists: it is shown (with the warning)
  ok(isLoopback("Stereo Mix (Realtek(R) Audio)")); ok(!isLoopback("Headset (OnePlus Nord Buds 2r Hands-Free)"));
});
test("session: a discarded turn (noise, no words) is not a turn", () => {
  const s = new Session();
  s.handle({ type: "speech_start", utterance: 0 });
  eq(s.handle({ type: "turn_discarded", utterance: 0, reason: "no words" }), "discarded");
  eq(s.turns.length, 0); eq(s.partial, null); eq(s.discarded, 1); eq(s.dropped[0].text, "");
});
test("session: a gate-dropped turn keeps the words that were seen, with the reason", () => {
  const s = new Session();
  s.handle({ type: "speech_start", utterance: 0 });
  s.handle({ type: "partial", utterance: 0, text: "ನಂಗೆ loan beku" });
  eq(s.handle({ type: "turn_discarded", utterance: 0, reason: "quieter than the caller", level_db: -41.2,
                caller_db: -28.0, gate_db: 10 }), "discarded");
  eq(s.turns.length, 0); eq(s.dropped.length, 1); eq(s.dropped[0].seen, "ನಂಗೆ loan beku");
  eq(s.dropped[0].text, "ನಂಗೆ loan beku");
  ok(dropReason(s.dropped[0]).includes("loudness gate") && dropReason(s.dropped[0]).includes("-13.2 dB"));
  s.handle({ type: "turn_discarded", utterance: 1, reason: "quieter than the caller", text: "the service text" });
  eq(s.dropped[1].text, "the service text");   // the service's own decode wins over what the screen showed
});
test("session: a final carries how many pauses were merged into it", () => {
  const s = new Session();
  s.handle({ type: "final", utterance: 0, text: "a b c", merged_pauses: 2 });
  eq(s.turns[0].merged, 2);
});
test("device warnings: loopback and Bluetooth headphones", () => {
  ok(deviceWarning("Stereo Mix (Realtek(R) Audio)").includes("not your voice"));
  ok(deviceWarning("Headphones (OnePlus Nord Buds 2r)").includes("Headset"));
  eq(deviceWarning("Headset (OnePlus Nord Buds 2r Hands-Free)"), "");
  eq(deviceWarning("Microphone Array (Realtek(R) Audio)"), ""); eq(deviceWarning(""), "");
});

// ---------------------------------------------------------------- session (a realistic event sequence)
const fin = (u, text, slots, flags = [], conf = 0.93, extra = {}) => ({ type: "final", utterance: u, start: u * 3, end: u * 3 + 2,
  text, raw: text, confidence: conf, low_confidence_words: [], slots, flags, model_ms: 50, post_ms: 2, slots_ms: 1,
  endpoint_wait_ms: 420, forced_cut: false, ...extra });
const SL = (o = {}) => ({ amount: null, loan_type: null, loan_purpose: null, yes_no: null, want: null, place: null, phone: null, ...o });

test("session: ready, speech, word-by-word partials, final", () => {
  const s = new Session();
  eq(s.handle({ type: "ready", model: "sv1_D 4813b92da686-fp32", sample_rate: 8000 }), "ready");
  eq(s.handle({ type: "speech_start", utterance: 0, start: 0.4 }), "speech"); ok(s.speaking);
  s.handle({ type: "partial", utterance: 0, text: "ನಂಗೆ home" }); eq(s.partial.newFrom, 0);
  s.handle({ type: "partial", utterance: 0, text: "ನಂಗೆ home loan ಬೇಕು" }); eq(s.partial.newFrom, 2); eq(s.partial.words.length, 4);
  eq(s.handle(fin(0, "ನಂಗೆ home loan ಬೇಕು", SL({ loan_type: "home", want: "want" }))), "final");
  eq(s.partial, null); ok(!s.speaking); eq(s.turns.length, 1);
  eq(s.slots.loan_type.text, "Home loan"); eq(s.slots.want.text, "Wants"); ok(!s.slots.loan_type.changed);
});
test("session: joined finals are not double-counted; unknown events ignored", () => {
  const s = new Session();
  s.handle(fin(0, "a", SL())); s.handle(fin(1, "b", SL()));
  eq(s.handle({ type: "final", joined: true, utterances: [0, 1], text: "a b" }), null);
  eq(s.handle({ type: "something" }), null); eq(s.handle(null), null);
  eq(s.turns.length, 2);
});
test("session: amount change and negation mark a conflict ('ಐದು ಕೋಟಿ ... ಇಲ್ಲ')", () => {
  const s = new Session();
  s.handle(fin(0, "ಐದು ಕೋಟಿ loan ಬೇಕು", SL({ amount: 5e7, want: "want" })));
  eq(s.slots.amount.text, "₹5 crore"); ok(!s.slots.amount.conflict);
  s.handle(fin(1, "ಇಲ್ಲ ಐದು ಲಕ್ಷ", SL({ amount: 5e5 }), ["corrected", "negation_near_amount", "slot_conflict"]));
  eq(s.slots.amount.text, "₹5 lakh"); ok(s.slots.amount.changed); ok(s.slots.amount.conflict);
  eq(s.slots.amount.history.map(h => h.text), ["₹5 crore", "₹5 lakh"]);
  ok(!s.slots.want.changed, "unchanged slot stays");
});
test("session: negation without a new amount flags the old amount", () => {
  const s = new Session();
  s.handle(fin(0, "ಐದು ಕೋಟಿ", SL({ amount: 5e7 })));
  s.handle(fin(1, "ಅಲ್ಲ", SL(), ["negation_near_amount"]));
  ok(s.slots.amount.conflict); eq(s.slots.amount.text, "₹5 crore");
});
test("session: candidate -> end of turn -> final (fast turn end)", () => {
  const s = new Session();
  s.handle({ type: "speech_start", utterance: 0 });
  s.handle({ type: "partial", utterance: 0, text: "ನಂಗೆ home" });
  eq(s.handle({ type: "final_candidate", utterance: 0, text: "ನಂಗೆ home loan ಬೇಕು", stt_latency_ms: 104, silence_ms: 100,
                decode_ms: 52, reused: false }), "candidate");
  eq(s.candidate.sttMs, 104); eq(s.partial, null);
  eq(s.handle({ type: "end_of_turn", utterance: 0, reason: "detector", eot_latency_ms: 180, p_end: 0.93 }), "eot");
  s.handle(fin(0, "ನಂಗೆ home loan ಬೇಕು", SL({ loan_type: "home" }), [], 0.95, { eot_latency_ms: 180 }));
  eq(s.candidate, null); eq(s.turns[0].latency.stt, 104); eq(s.turns[0].latency.eot, 180);
  eq(s.turns[0].eot.reason, "detector"); ok(s.turns[0].latency.candidate);
  eq(s.summary().p90_latency_ms, 104); eq(s.summary().end_of_turn_p90_ms, 180); eq(s.summary().within_target, 1);
});
test("session: cancelled candidate merges into the next final", () => {
  const s = new Session();
  s.handle({ type: "final_candidate", utterance: 0, text: "ನಂಗೆ home", stt_latency_ms: 100 });
  eq(s.handle({ type: "candidate_cancelled", utterance: 0 }), "cancelled");
  eq(s.candidate, null); eq(s.partial.words, ["ನಂಗೆ", "home"]); eq(s.cancelled, 1);
  s.handle({ type: "partial", utterance: 0, text: "ನಂಗೆ home loan ಬೇಕು" }); eq(s.partial.newFrom, 2);
  s.handle({ type: "final_candidate", utterance: 0, text: "ನಂಗೆ home loan ಬೇಕು", stt_latency_ms: 98 });
  s.handle(fin(0, "ನಂಗೆ home loan ಬೇಕು", SL()));
  eq(s.turns.length, 1); eq(s.turns[0].latency.stt, 98); eq(s.summary().cancelled_candidates, 1);
});
test("session: summary and export", () => {
  const s = new Session();
  s.handle({ type: "ready", model: "m" });
  s.handle(fin(0, "a", SL({ loan_type: "home" })));
  s.handle(fin(1, "b", SL({ amount: 1e5 }), ["low_confidence"], 0.5, { endpoint_wait_ms: 600 }));
  const sum = s.summary();
  eq(sum.turns, 2); eq(sum.avg_latency_ms, Math.round((473 + 653) / 2)); eq(sum.p90_latency_ms, 473);
  eq(sum.within_target, 0); eq(sum.slots_captured, 2); eq(sum.flagged_turns, 1);
  const j = s.toJSON({ phone_quality: true });
  eq(j.model, "m"); eq(j.turns.length, 2); eq(j.turns[1].latency_ms.total, 653); eq(j.settings.phone_quality, true);
  eq(s.handle({ type: "end", utterances: 2 }), "end"); ok(s.ended);
  s.reset(); eq(s.turns.length, 0); eq(s.summary().avg_latency_ms, null);
});

// ---------------------------------------------------------------- report
const fails = results.filter(r => r[0] === "FAIL");
document.getElementById("results").textContent = results.map(r => r.join("  ")).join("\n") +
  `\n\n${results.length - fails.length} passed, ${fails.length} failed`;
document.title = fails.length ? `TESTS FAIL ${fails.length}` : `TESTS PASS ${results.length}`;
