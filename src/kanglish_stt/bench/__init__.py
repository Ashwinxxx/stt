"""Benchmark: storage, metrics, audio variants, runner and dashboard (docs/BENCHMARK.md)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BENCH_DIR = ROOT / "data" / "bench"          # git-ignored (data/): saved audio, noise sources, cache
