"""Model adapters. Each exposes name, version and transcribe_text(samples_16k) -> str.

The full transcribe(audio) -> {text, words[...]} interface (word timings, confidence, lang) is built in Phase 6;
Phase 5 drafts only need text.
"""
