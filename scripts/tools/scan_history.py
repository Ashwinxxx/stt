"""Safety scan of the FULL git history before any push. Read-only; prints findings, never secret values.

    .venv\\Scripts\\python.exe scripts\\tools\\scan_history.py

Every blob reachable from any commit is checked for:
  paths      data/, models/, logs/, .env, .venv*, tests/golden/golden.jsonl, *.jsonl
  file types audio, PDF, archives, model weights; any binary blob
  secrets    hf_ tokens, HF_TOKEN= / LABEL_STUDIO_*= assignments, password= ; and the ACTUAL values in .env (matched, not printed)
  phones     Indian mobile numbers (6-9 + 9 digits, optional +91)
  names      person names from the role-play transcripts (Latin, and Kannada spellings from our labels)
  script     role-play script lines (>= 4 words) copied into a file; golden transcripts
Exit 1 if anything is found.
"""
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

# data/, models/, logs/ are the top-level folders (anchored, as in .gitignore: src/kanglish_stt/models/ is source code)
BAD_PATH = re.compile(r"^(data|models|logs)/|(^|/)\.venv[^/]*/|(^|/)\.env$|tests/golden/golden\.jsonl$|\.jsonl$")
BAD_EXT = re.compile(r"\.(wav|m4a|mp3|ogg|opus|webm|flac|aac|amr|3gp|pdf|zip|7z|tar|gz|nemo|ts|pt|pth|ckpt|safetensors|bin|onnx)$", re.I)
SECRET_PAT = re.compile(r"hf_[A-Za-z0-9]{20,}|(HF_TOKEN|LABEL_STUDIO_PASSWORD|LABEL_STUDIO_USER_TOKEN|SECRET_KEY)\s*=\s*\S{8,}|"
                        r"password\s*[:=]\s*['\"]?[^\s'\"]{6,}", re.I)
PHONE = re.compile(r"(?<![\w.])(?:\+91[\s-]?)?[6-9]\d{9}(?![\w.])")
# Accepted baseline: numbers known to be dummies, not anyone's data (each with the owner's decision). They are listed
# under "[accepted]" instead of [FOUND], so the exception stays visible.
PHONE_ACCEPTED = {
    "9876543210": "the classic dummy 9876543210 in the slot warm-up text of commit c589c69 (2026-11-18), replaced in "
                  "931f12c; no real data; owner: accept, do not rewrite history (2026-11-18)",
}
# Ordinary words the transcript-based name list catches (capitalised in the role-play script, just under the
# word-frequency cut-off): shown under "[accepted]", not counted (owner's decision each).
NAME_ACCEPTED = {
    "Salaried": "an ordinary English word (zipf 2.95), in docs/Runamarga_Final_Requirements.md; owner OK 2026-11-19",
}
# Old findings the owner reviewed and accepted on 2026-11-29 (no history rewrite): shown under "[accepted]", not
# counted. Exact paths, words and lines only, so a new file, word or line is still a finding.
PATH_ACCEPTED = {  # regex on the path -> reason
    r"^experiments/[^/]+/history\.jsonl$": "training logs: epoch, step, loss and WER numbers only, no text or audio",
}
BINARY_ACCEPTED = {
    "src/kanglish_stt/demo/static/brand/runamarga-logo.png": "our own logo for the demo page",
    "src/kanglish_stt/demo/static/fonts/InterVariable.woff2": "Inter font (OFL), demo page; THIRD_PARTY_LICENSES.md",
    "src/kanglish_stt/demo/static/fonts/NotoSansKannada-Variable.ttf": "Noto Sans Kannada (OFL), demo page; THIRD_PARTY_LICENSES.md",
}
_PLACE = "public place name (district, town or locality), used for the place slot and its tests; not personal data"
PLACE_ACCEPTED = dict.fromkeys(
    ["Bagalkot", "Ballari", "Banashankari", "Basavanagudi", "Belagavi", "Bidar", "Chikkamagaluru", "Chitradurga",
     "Dharwad", "Hampankatta", "Haveri", "Hebbal", "Hubballi", "Kalaburagi", "Karwar", "Kolar", "Koramangala",
     "Kundapura", "Madikeri", "Malleshwaram", "Mangalore", "Raichur", "Raichuru", "Udupi", "Whitefield",
     "Indiranagar", "Jayanagar", "Kammanahalli", "Kengeri", "Mandya", "Manipal", "Marathahalli", "Peenya", "Puttur",
     "Rajajinagar", "Shivajinagar", "Sirsi", "Tumakuru", "Vijayanagar", "Vijayapura", "Yelahanka",
     "ಉಡುಪಿ", "ರಾಜಾಜಿನಗರ", "ಮಲ್ಲೇಶ್ವರಂ"], _PLACE)
NAME_IN_FILE_ACCEPTED = {  # (path, word) -> reason: the word stays a finding in every other file
    ("docs/BENCHMARK_LICENCES.md", "Murthy"): "surname of a dataset author in the IIT Madras Indic TTS credit (public)",
    ("configs/place_names.yaml", "Hegde"): "part of the locality name 'Hegde Nagar' (Bengaluru); a surname anywhere else",
}
_GENERIC = "generic agent sentence of the brain's dialogue script; reviewed in Runamarga-LLM, not caller speech"
NGRAM_ACCEPTED = dict.fromkeys(
    ["configs/brain/dialog.yaml:196", "configs/brain/dialog.yaml:203",
     "tests_brain/synthetic/turns_v1.yaml:645", "tests_brain/synthetic/turns_v1.yaml:647"], _GENERIC)
NGRAM = 5
LOCAL_PATH = re.compile(r"[A-Za-z]:[\\/]+SHARATH", re.I)
# cities/states in the role-play script: public geography, not personal data (person names and localities still count)
PUBLIC_PLACES = {"Bengaluru", "Bangalore", "Mysuru", "Mysore", "Mangaluru", "Shivamogga", "Davanagere", "Karnataka",
                 "ಬೆಂಗಳೂರು", "ಮೈಸೂರು", "ಮಂಗಳೂರು", "ಶಿವಮೊಗ್ಗ", "ದಾವಣಗೆರೆ", "ಕರ್ನಾಟಕ"}


def git(*args, inp=None):
    return subprocess.run(["git", *args], cwd=ROOT, input=inp, capture_output=True, check=True).stdout


def main() -> int:
    objs = {}
    for line in git("rev-list", "--all", "--objects").decode("utf-8", "replace").splitlines():
        sha, _, path = line.partition(" ")
        if path:
            objs.setdefault(sha, set()).add(path)
    sizes = {}
    for line in git("cat-file", "--batch-check", inp="\n".join(objs).encode()).decode().splitlines():
        sha, typ, size = line.split()[:3]
        sizes[sha] = (typ, int(size))
    blobs = {s: p for s, p in objs.items() if sizes.get(s, ("", 0))[0] == "blob"}
    commits = git("rev-list", "--all").decode().split()
    print(f"history: {len(commits)} commits, {len(blobs)} distinct file versions, "
          f"{len({p for ps in blobs.values() for p in ps})} distinct paths")

    secrets = []
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and len(v.strip()) >= 8:
                secrets.append((k.strip(), v.strip()))
    ls_env = ROOT / "data/labelstudio/.env"
    if ls_env.exists():
        for line in ls_env.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and len(v.strip()) >= 8:
                secrets.append(("labelstudio " + k.strip(), v.strip()))

    from kanglish_stt.scoring import is_name
    lines = [json.loads(l) for l in open(ROOT / "data/work/transcripts/lines.jsonl", encoding="utf-8")]
    from wordfreq import zipf_frequency
    # capitalised script words that are NOT common English (Details, Loan, Personal are; Ravi, Shivamogga are not)
    names = {w.strip(".,?!;:") for l in lines for w in l["text"].split() if is_name(w)}
    names = {n for n in names if zipf_frequency(n.lower(), "en") < 3.0} - PUBLIC_PLACES
    labels = [json.loads(l) for l in open(ROOT / "data/work/labels/script_labels.jsonl", encoding="utf-8")]
    kn_names = set()
    for r in labels:
        if r.get("names_from_ic"):
            for a, b in zip(r["text_script"].split(), r["text"].split()):
                if a != b and is_name(a):
                    kn_names.add(b.strip(".,?!;:"))
    kn_names -= PUBLIC_PLACES
    script_lines = {l["text"].strip() for l in lines if len(l["text"].split()) >= 4}
    # model output on real clips (drafts, evaluation hypotheses) and the owner's own voice tests (data/my_tests)
    model_text = set()
    for p in list((ROOT / "data/work/drafts").rglob("*.jsonl")) + list((ROOT / "data/work/eval").rglob("*.hyps.jsonl")):
        for l in open(p, encoding="utf-8"):
            r = json.loads(l)
            t = (r.get("text") or r.get("hyp") or "").strip()
            if len(t.split()) >= 4:
                model_text.add(t)
    for p in (ROOT / "data/my_tests").glob("*_result.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        for v in r.values():
            if isinstance(v, dict) and v.get("raw"):
                for t in (v["raw"], (v.get("cleaned") or {}).get("text") or ""):
                    if len(t.split()) >= 4:
                        model_text.add(t.strip())
    # the owner read docs/RECORDING_SHEET.md aloud: the model writing a sheet line back is the sheet, not a leak
    sheet = (ROOT / "docs/RECORDING_SHEET.md").read_text(encoding="utf-8")
    model_text = {t for t in model_text if t not in sheet}
    golden = []
    gpath = ROOT / "tests/golden/golden.jsonl"
    if gpath.exists():
        golden = [json.loads(l).get("text") or json.loads(l).get("text_original") for l in open(gpath, encoding="utf-8")]
        golden = [g for g in golden if g]

    # any 5-word run from a real text (catches partial quotes); words normalised (punctuation off, lowercase)
    def words_of(t):
        return [w for w in (re.sub(r"[^\wಀ-೿]", "", x).lower() for x in t.split()) if w]
    real_texts = list(script_lines) + list(model_text) + golden
    grams = set()
    for t in real_texts:
        ws = words_of(t)
        grams.update(tuple(ws[i:i + NGRAM]) for i in range(len(ws) - NGRAM + 1))

    found = defaultdict(list)
    accepted = []   # matches on an accepted baseline (PHONE_ACCEPTED): shown, not counted
    batch = git("cat-file", "--batch", inp="\n".join(blobs).encode())
    pos = 0
    contents = {}
    while pos < len(batch):
        header_end = batch.index(b"\n", pos)
        sha, _, size = batch[pos:header_end].decode().split()
        start = header_end + 1
        contents[sha] = batch[start:start + int(size)]
        pos = start + int(size) + 1
    for sha, paths in blobs.items():
        data = contents[sha]
        for p in paths:
            if BAD_PATH.search(p):
                ok = next((r for r in PATH_ACCEPTED if re.search(r, p)), None)
                if ok:
                    accepted.append(f"{p} (path, PATH_ACCEPTED)")
                else:
                    found["path"].append(p)
            if BAD_EXT.search(p):
                found["file type"].append(p)
        if b"\x00" in data[:8000]:
            b = sorted(paths)[0]
            if b in BINARY_ACCEPTED:
                accepted.append(f"{b} (binary, BINARY_ACCEPTED)")
            else:
                found["binary"].append(b)
            continue
        text = data.decode("utf-8", "replace")
        where = sorted(paths)[0]
        for m in SECRET_PAT.finditer(text):
            found["secret pattern"].append(f"{where}: {m.group(0)[:12]}...")
        for k, v in secrets:
            if v in text:
                found["actual secret value"].append(f"{where}: value of {k}")
        if LOCAL_PATH.search(text):
            found["local path with a name"].append(where)
        for m in PHONE.finditer(text):
            if re.sub(r"\D", "", m.group(0))[-10:] in PHONE_ACCEPTED:
                accepted.append(f"{where}: {m.group(0)[:3]}******* (known dummy, PHONE_ACCEPTED)")
                continue
            found["phone number"].append(f"{where}: {m.group(0)[:3]}*******")
        tokens = set(re.findall(r"[A-Za-z]+", text))
        hit = sorted(tokens & names)
        for w in [h for h in hit if h in NAME_ACCEPTED]:
            accepted.append(f"{where}: {w} (ordinary word, NAME_ACCEPTED)")
        hit = [h for h in hit if h not in NAME_ACCEPTED]
        own = where == "scripts/tools/scan_history.py"   # this file names the words it accepts elsewhere
        ok = [h for h in hit if h in PLACE_ACCEPTED or (where, h) in NAME_IN_FILE_ACCEPTED
              or (own and any(h == w for _, w in NAME_IN_FILE_ACCEPTED))]
        if ok:
            accepted.append(f"{where}: {len(ok)} place names / accepted words (PLACE_ACCEPTED, NAME_IN_FILE_ACCEPTED)")
        hit = [h for h in hit if h not in ok]
        if hit:
            found["Latin name"].append(f"{where}: {hit[:12]}{' ...' if len(hit) > 12 else ''}")
        hit_kn = sorted(n for n in kn_names if n in text)
        if [n for n in hit_kn if n in PLACE_ACCEPTED]:
            accepted.append(f"{where}: Kannada place names (PLACE_ACCEPTED)")
        hit_kn = [n for n in hit_kn if n not in PLACE_ACCEPTED]
        if hit_kn:
            found["Kannada name"].append(f"{where}: {len(hit_kn)} e.g. {hit_kn[:6]}")
        for s in script_lines:
            if s in text:
                found["script line"].append(f"{where}: {s[:50]}")
        for g in golden:
            if g in text:
                found["golden transcript"].append(f"{where}: {g[:40]}")
        for t in model_text:
            if t in text:
                found["model output text"].append(f"{where}: {t[:45]}")
        for n, line in enumerate(text.splitlines(), 1):
            ws = words_of(line)
            if any(tuple(ws[i:i + NGRAM]) in grams for i in range(len(ws) - NGRAM + 1)):
                if f"{where}:{n}" in NGRAM_ACCEPTED:
                    accepted.append(f"{where}:{n} (reviewed generic line, NGRAM_ACCEPTED)")
                else:
                    found[f"{NGRAM}-word run from real text"].append(f"{where}:{n}")

    print(f"names checked: {len(names)} Latin, {len(kn_names)} Kannada spellings; model-output texts: {len(model_text)}; "
          f"script lines checked: {len(script_lines)}; "
          f"golden transcripts: {len(golden)}; secret values checked: {len(secrets)}")
    for cat in ("path", "file type", "binary", "secret pattern", "actual secret value", "local path with a name", "phone number", "Latin name",
                "Kannada name", "script line", "golden transcript", "model output text", f"{NGRAM}-word run from real text"):
        items = sorted(set(found.get(cat, [])))
        print(f"\n[{'FOUND' if items else 'clean'}] {cat}: {len(items)}")
        for it in items[:25]:
            print(f"   {it}")
        if len(items) > 25:
            print(f"   ... {len(items) - 25} more")
    if accepted:
        print(f"\n[accepted] reviewed exceptions (not findings; reasons in the *_ACCEPTED tables): {len(set(accepted))}")
        for it in sorted(set(accepted)):
            print(f"   {it}")
    return 1 if found else 0


if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]):   # answer --help without doing any work (tests/unit/test_script_help_safety.py)
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
