"""Run one packet end to end: read -> extract -> decide, with a disk cache."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from . import extract_llm
from .decide import URGENCY_RANK, decide
from .extract_rules import extract as extract_rules
from .pdf_reader import read_packet

VERSION = "5"
ROOT = Path(__file__).resolve().parent.parent
PACKETS = ROOT / "packets"
CACHE = ROOT / "cache"


def process(path: Path, use_llm: Optional[bool] = None, force: bool = False) -> Dict:
    packet = read_packet(path)
    use_llm = extract_llm.available() if use_llm is None else use_llm
    mode = "rules+llm" if use_llm else "rules"
    CACHE.mkdir(exist_ok=True)
    cfile = CACHE / f"{packet['sha']}-{mode}-v{VERSION}.json"
    if cfile.exists() and not force:
        res = json.loads(cfile.read_text())
        res["id"], res["filename"] = packet["id"], packet["filename"]
        return res

    facts = extract_rules(packet)
    status = "Keyword extractor only."
    if use_llm:
        llm_facts, status = extract_llm.extract(packet, start_id=len(facts))
        have = {(f["concept"], f["page"], f["negated"]) for f in facts}
        for f in llm_facts:
            if (f["concept"], f["page"], f["negated"]) not in have:
                facts.append(f)
    decision = decide(packet, facts)
    unverified = [f for f in facts if not f.get("verified", True)]
    if unverified:
        decision["flags"].append({
            "type": "unverified", "severity": "low",
            "message": f"{len(unverified)} model-extracted fact(s) quoted text that isn't on the cited page. They are shown but not used.",
            "pages": sorted({f["page"] for f in unverified}), "rubric_item": None})

    res = {
        "id": packet["id"], "filename": packet["filename"], "sha": packet["sha"], "mode": mode,
        "extractor_status": status, "fax": packet["fax"], "page_count": packet["page_count"],
        "pages": [{k: pg.get(k) for k in ("num", "type", "type_label", "title", "date", "time", "patient", "identity",
                                           "excluded", "readable", "trust", "org", "layout")} for pg in packet["pages"]],
        "facts": facts,
        "decision": decision,
    }
    cfile.write_text(json.dumps(res, indent=1))
    return res


def summary(res: Dict) -> Dict:
    d = res["decision"]
    return {
        "id": res["id"], "filename": res["filename"], "patient": d["patient"], "urgency": d["urgency"],
        "referrer_priority": d["referrer_priority"], "override": d["override"],
        "routes": [{"dest": r["dest"], "urgency": r["urgency"]} for r in d["routes"]],
        "next_step": d["next_step"], "fax_datetime": d["fax_datetime"],
        "flag_counts": {s: sum(f["severity"] == s for f in d["flags"]) for s in ("high", "medium", "low")},
        "clinician_review": d["clinician_review"], "mode": res["mode"],
    }


def all_packets(force: bool = False) -> List[Dict]:
    out = []
    for p in sorted(PACKETS.glob("*.pdf")):
        try:
            out.append(summary(process(p, force=force)))
        except Exception as e:  # a broken PDF should not take down the queue
            out.append({"id": p.stem, "filename": p.name, "error": f"{type(e).__name__}: {e}",
                        "patient": {"name": p.name}, "urgency": None, "routes": [], "flag_counts": {}})
    out.sort(key=lambda s: (-URGENCY_RANK.get(s.get("urgency") or "", 0), s.get("fax_datetime") or ""))
    return out
