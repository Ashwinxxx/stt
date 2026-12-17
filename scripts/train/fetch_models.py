"""Download SraVaani-1.0 (the base of every sv1 model) from Hugging Face into models/sravaani_1 (git-ignored); then
scripts/train/rebuild_sravaani1_nemo.py rebuilds models/sravaani1_nemo from it. Only needed if that copy is lost.

    .venv\\Scripts\\python.exe scripts\\train\\fetch_models.py --cards-only    # model cards + file list only
    .venv\\Scripts\\python.exe scripts\\train\\fetch_models.py                 # full snapshots

HF_TOKEN is read from .env and passed to huggingface_hub directly; it is never printed or logged.
This is the only step that needs the network; inference later runs with HF_HUB_OFFLINE=1 under the socket guard.
Prints file names, sizes and the exact revision (commit) downloaded, so runs are reproducible.
"""
import argparse
import sys
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download, snapshot_download

ROOT = Path(__file__).resolve().parents[2]
MODELS = {
    "sravaani_1": "ARTPARK-IISc/SraVaani-1.0",   # MIT; the NeMo copy (models/sravaani1_nemo) is rebuilt from it
}


def hf_token() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "HF_TOKEN" and value.strip():
            return value.strip()
    raise SystemExit("HF_TOKEN missing in .env")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards-only", action="store_true")
    ap.add_argument("--only", choices=sorted(MODELS), help="fetch just this model")
    args = ap.parse_args()
    tok = hf_token()
    api = HfApi(token=tok)
    for name, repo in MODELS.items():
        if args.only and name != args.only:
            continue
        info = api.model_info(repo, files_metadata=True)
        out = ROOT / "models" / name
        out.mkdir(parents=True, exist_ok=True)
        print(f"== {name}: {repo}  revision {info.sha}  license {getattr(info.card_data, 'license', None) if info.card_data else None}")
        for s in info.siblings:
            print(f"   {s.rfilename:<55} {(s.size or 0) / 1e6:9.1f} MB")
        if args.cards_only:
            hf_hub_download(repo, "README.md", revision=info.sha, token=tok, local_dir=out)
            print(f"   card -> {out / 'README.md'}")
        else:
            snapshot_download(repo, revision=info.sha, token=tok, local_dir=out)
            (out / "REVISION").write_text(info.sha + "\n", encoding="utf-8")
            print(f"   snapshot -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
