"""Unit tests never call the local LLM server: the gateway tests that load the real brain (configs/gateway.yaml
brain_src, the Runamarga-LLM repo) run it rules-only."""
import os

os.environ.setdefault("RUNAMARGA_LLM", "off")
os.environ.setdefault("RUNAMARGA_METRICS", "0")     # and it writes nothing (metrics and call log go to the brain's own folder)
os.environ.setdefault("RUNAMARGA_CALL_LOG", "0")
