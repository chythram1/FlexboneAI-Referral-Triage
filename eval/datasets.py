"""Download the public datasets used by eval/run_eval.py into eval/data/ (gitignored).

Nothing here is committed to the repo. The files are fetched on first run and reused after.

- NegEx / ConText annotated sentences (Chapman lab, github.com/chapmanbe/negex):
  rsAnnotations-1-120-random.txt, 2,376 sentences from de-identified clinical reports, each
  labeled for negation, temporality and experiencer. The reference NegEx Python implementation
  (negex.py + negex_triggers.txt, Peter Kang 2009) is downloaded from the same repo and used
  as the baseline.
- MTSamples (transcribed clinical notes labeled by specialty), via the Hugging Face mirror
  harishnair04/mtsamples (listed as apache-2.0).
"""
from __future__ import annotations

import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
NEGEX_RAW = "https://raw.githubusercontent.com/chapmanbe/negex/master"
FILES = {
    "rsAnnotations-1-120-random.txt": f"{NEGEX_RAW}/rsAnnotations-1-120-random.txt",
    "negex.py": f"{NEGEX_RAW}/negex.python/negex.py",
    "negex_triggers.txt": f"{NEGEX_RAW}/negex.python/negex_triggers.txt",
    "mtsamples.csv": "https://huggingface.co/datasets/harishnair04/mtsamples/resolve/main/mtsamples.csv",
}


def fetch(name: str) -> Path:
    DATA.mkdir(parents=True, exist_ok=True)
    dest = DATA / name
    if not dest.exists():
        print(f"Downloading {name} ...", flush=True)
        req = urllib.request.Request(FILES[name], headers={"User-Agent": "referral-triage-eval"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dest.write_bytes(r.read())
    return dest


def fetch_all() -> dict:
    return {name: fetch(name) for name in FILES}


if __name__ == "__main__":
    for name, path in fetch_all().items():
        print(f"{name}: {path.stat().st_size:,} bytes")
