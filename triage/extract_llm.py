"""Optional LLM extractor (Groq, free tier).

The model reads the page-tagged packet text and returns facts in the SAME
concept vocabulary as the keyword extractor, each with a page number and an
exact quote. It never decides where the patient goes.

Guardrail: every quote is checked against the text of the page it cites.
A fact whose quote isn't on that page is kept for display but marked
unverified, and the rules ignore it.
"""
from __future__ import annotations

import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Dict, List, Tuple

from .extract_rules import _context, event_date
from .pdf_reader import parse_date
from .vocab import CONCEPTS

# Groq serves open models through an OpenAI-compatible API, so this needs no extra package.
# Groq retires models often, so instead of hardcoding one, the tool asks Groq which models the key
# can use and picks the first good one. GROQ_MODEL in .env overrides the choice.
GROQ_API = "https://api.groq.com/openai/v1"
PREFERRED = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
SKIP = re.compile(r"whisper|orpheus|guard|safeguard|tts|embed", re.I)
_chosen: Dict[str, str] = {}

PROMPT = """You are extracting facts from a faxed medical referral packet for an intake triage tool.
Do NOT decide where the patient should go. Only extract facts.

Use ONLY these concept names:
{concepts}

Also list the patient's current problems that the referral is about, each with the specialty that would manage it
(cardiology, orthopedics, neurology, or another specialty name such as rheumatology, dermatology, gastroenterology).

Rules:
- "quote" must be copied EXACTLY from the cited page (a full sentence or table row). No paraphrasing.
- "page" is the PDF page number shown in the === PAGE n === marker.
- Set "negated": true when the text says the finding is absent (e.g. "no chest pain at rest").
- Skip instructions and hypotheticals such as "call 911 if chest pain occurs".
- Ignore pages that belong to a different patient than {patient}.
- "event_date" is when the event happened (YYYY-MM-DD) if the text lets you work it out, else null.

Return JSON only:
{{"facts": [{{"concept": "...", "page": 1, "quote": "...", "negated": false, "event_date": null, "value": null}}],
  "problems": [{{"name": "...", "specialty": "...", "page": 1, "quote": "..."}}]}}

PACKET:
{packet}
"""


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def verify_quote(quote: str, page_text: str) -> bool:
    q = _norm(quote)
    return len(q) >= 8 and q in _norm(page_text)


def available() -> bool:
    return bool(os.getenv("GROQ_API_KEY"))


def _request(path: str, body: Dict = None) -> Dict:
    req = urllib.request.Request(GROQ_API + path, data=json.dumps(body).encode() if body else None,
                                 method="POST" if body else "GET", headers={
                                     "Authorization": f"Bearer {os.getenv('GROQ_API_KEY')}",
                                     "Content-Type": "application/json",
                                     "User-Agent": "referral-triage/1.0",
                                 })
    # 60 s timeout so a slow or stuck call falls back to the keyword extractor instead of hanging the app
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def _retry_after(e: urllib.error.HTTPError, msg: str = ""):
    """Seconds Groq asks us to wait: "try again in 16.4s" in the message, else the retry-after header."""
    m = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", msg)
    if m:
        return int(m.group(1) or 0) * 60 + float(m.group(2))
    try:
        return float(e.headers.get("retry-after"))
    except (TypeError, ValueError):
        return None


def model() -> str:
    """The model to use: GROQ_MODEL if set, else the best one this key can use right now."""
    if os.getenv("GROQ_MODEL"):
        return os.getenv("GROQ_MODEL")
    if "id" not in _chosen:
        models = [m for m in _request("/models").get("data", [])
                  if m.get("active", True) and not SKIP.search(m["id"]) and (m.get("context_window") or 0) >= 32000]
        ids = {m["id"] for m in models}
        pick = next((m for m in PREFERRED if m in ids), None)
        if not pick and models:
            pick = max(models, key=lambda m: m.get("context_window") or 0)["id"]
        if not pick:
            raise LLMError("this Groq key has no text model with a long enough context")
        _chosen["id"] = pick
    return _chosen["id"]


class LLMError(Exception):
    """A failed model call, with a message plain enough to show on screen."""


def _call(prompt: str) -> Dict:
    try:
        name = model()
        body = {"model": name, "messages": [{"role": "user", "content": prompt}], "temperature": 0,
                "response_format": {"type": "json_object"}}
        if name.startswith("openai/gpt-oss"):
            # Its hidden reasoning counts against the per-minute token limit; fact extraction needs little.
            body["reasoning_effort"] = "low"
        waited = 0.0
        while True:
            try:
                data = _request("/chat/completions", body)
                break
            except urllib.error.HTTPError as e:
                # The free tier allows about one packet's worth of text per minute. When Groq says how long
                # to wait, wait and try again instead of dropping to keywords, up to 75 seconds in total.
                if e.code != 429:
                    raise
                msg = e.read().decode(errors="replace")
                wait = _retry_after(e, msg)
                if wait is None or waited + wait > 75:
                    raise urllib.error.HTTPError(e.url, e.code, e.reason, e.headers, io.BytesIO(msg.encode())) from None
                time.sleep(wait + 0.5)
                waited += wait + 0.5
    except urllib.error.HTTPError as e:
        if e.code == 404:
            _chosen.clear()  # the model was retired; pick again next time
        detail = ""
        try:
            detail = json.loads(e.read()).get("error", {}).get("message", "")
        except Exception:
            pass
        reason = {401: "the Groq key was rejected", 404: "Groq no longer offers that model",
                  413: "the packet is too long for this model's limit",
                  429: "Groq's free rate limit is used up for now"}.get(e.code, f"Groq returned an error ({e.code})")
        raise LLMError(f"{reason}{': ' + detail[:160] if detail and e.code not in (401,) else ''}") from None
    except urllib.error.URLError:
        raise LLMError("couldn't reach Groq (check the internet connection)") from None
    except TimeoutError:
        raise LLMError("Groq took longer than 60 seconds") from None
    return json.loads(data["choices"][0]["message"]["content"])


def extract(packet: Dict, start_id: int) -> Tuple[List[Dict], str]:
    """Returns (facts, status message)."""
    if not available():
        return [], "No GROQ_API_KEY set: keyword extractor only."
    concepts = "\n".join(f"- {k}: {v['label']}" for k, v in CONCEPTS.items()
                         if k not in ("member_id", "assessment", "imaging_impression", "lab_abnormal"))
    text = "\n\n".join(f"=== PAGE {pg['num']} ===\n{pg['body']}" for pg in packet["pages"])
    who = f"{packet['fax'].get('re_name') or 'the referred patient'} (DOB {packet['fax'].get('re_dob') or 'unknown'})"
    try:
        data = _call(PROMPT.format(concepts=concepts, patient=who, packet=text))
    except LLMError as e:
        return [], f"Model call failed ({e}), so this packet used keyword matching only."
    except Exception as e:  # bad JSON or an unexpected reply
        return [], f"Model call failed ({type(e).__name__}), so this packet used keyword matching only."

    pages = {pg["num"]: pg for pg in packet["pages"]}
    out: List[Dict] = []
    n = start_id

    def make(concept, pnum, quote, negated=False, ev=None, value=None, specialty=None, label=None):
        nonlocal n
        pg = pages.get(pnum)
        ok = bool(pg) and verify_quote(quote, pg["plain"])
        heading = ""
        if pg:
            for sec in pg["sections"]:
                if _norm(quote)[:40] in _norm(sec["text"]):
                    heading = sec["heading"]
                    break
        spec = CONCEPTS.get(concept, {})
        doc = parse_date(pg["date"]) if pg else None
        ev_ok = ev if (isinstance(ev, str) and parse_date(ev)) else None
        ev_rule, basis = event_date(quote, doc)
        n += 1
        return {
            "id": f"f{n}", "concept": concept, "label": label or spec.get("label", concept),
            "category": spec.get("category", "finding"), "specialty": specialty or spec.get("specialty"),
            "page": pnum, "page_type": pg["type"] if pg else "unknown",
            "section": heading.title() if heading else "", "context": _context(pg, heading, quote) if pg else "clinical",
            "quote": quote, "doc_date": pg["date"] if pg else None,
            "event_date": ev_ok or ev_rule, "event_date_basis": "model" if ev_ok else basis,
            "negated": bool(negated), "value": value, "source": "llm", "verified": ok,
        }

    for f in data.get("facts", []):
        c = f.get("concept")
        if c not in CONCEPTS or not isinstance(f.get("page"), int) or not f.get("quote"):
            continue
        out.append(make(c, f["page"], f["quote"], f.get("negated"), f.get("event_date"), f.get("value")))
    for pr in data.get("problems", []):
        spec = (pr.get("specialty") or "").lower().strip()
        if not isinstance(pr.get("page"), int) or not pr.get("quote") or not spec:
            continue
        if spec in ("cardiology", "orthopedics", "orthopaedics", "neurology"):
            spec = "orthopedics" if spec.startswith("orthop") else spec
            out.append(make("llm_problem", pr["page"], pr["quote"], specialty=spec,
                            label=f"Problem (model): {pr.get('name', '')}"))
        else:
            out.append(make("other_specialty", pr["page"], pr["quote"], value=spec,
                            label=f"Needs {spec} (model): {pr.get('name', '')}"))
    return out, f"Groq ({model()}) extracted {len(out)} facts; {sum(not f['verified'] for f in out)} failed quote check."
