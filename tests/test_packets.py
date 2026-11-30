"""End-to-end checks: every packet's destinations, urgency, next step and key flags.

Runs the keyword extractor only (no network), so it is deterministic.
"""
import json
from pathlib import Path

import pytest

from triage.extract_llm import verify_quote
from triage.extract_rules import event_date, is_negated
from triage.pdf_reader import parse_date
from triage.pipeline import process

ROOT = Path(__file__).resolve().parent.parent
EXPECTED = {k: v for k, v in json.loads((Path(__file__).parent / "expected.json").read_text()).items() if not k.startswith("_")}


@pytest.mark.parametrize("rel", sorted(EXPECTED))
def test_packet(rel):
    exp = EXPECTED[rel]
    d = process(ROOT / rel, use_llm=False, force=True)["decision"]
    assert {r["dest"]: r["urgency"] for r in d["routes"]} == exp["routes"]
    assert d["urgency"] == exp["urgency"]
    assert d["next_step"]["action"] == exp["next_step"]
    kinds = {f["type"] for f in d["flags"]}
    for k in exp["flags"]:
        assert k in kinds, f"expected a {k} flag, got {kinds}"


def test_every_used_fact_cites_a_real_page_and_quote():
    for rel in EXPECTED:
        res = process(ROOT / rel, use_llm=False)
        pages = {p["num"]: p["layout"] for p in res["pages"]}
        used = {fid for r in res["decision"]["rules_fired"] for fid in r["facts"]}
        for f in res["facts"]:
            if f["id"] in used:
                assert f["page"] in pages
                assert verify_quote(f["quote"], pages[f["page"]]), (rel, f["page"], f["quote"])


def test_wrong_patient_page_never_drives_a_decision():
    res = process(ROOT / "packets/packet_03.pdf", use_llm=False)
    excluded = {p["num"] for p in res["pages"] if p.get("excluded")}
    assert excluded == {11}
    used = {fid for r in res["decision"]["rules_fired"] for fid in r["facts"]}
    assert not [f for f in res["facts"] if f["id"] in used and f["page"] in excluded]


def test_negation_and_instructions():
    s = "No chest pain at rest, no shortness of breath."
    assert is_negated(s, s.index("chest"))
    s = "Patient reports that his chest pressure now occurs at rest."
    assert not is_negated(s, s.index("at rest"))
    s = "Stroke or transient ischemic attack: No"
    assert is_negated(s, 0)


def test_event_dates():
    d = parse_date("2026-11-05")
    assert event_date("Right arm weakness yesterday.", d)[0] == "2026-11-04"
    assert event_date("On Friday 10/30, he fainted.", parse_date("2026-11-04"))[0] == "2026-10-30"
    assert event_date("One episode last Friday was followed by fainting.", parse_date("2026-11-04"))[0] == "2026-10-30"


def test_quote_check_rejects_paraphrase():
    page = "Patient reports that his chest pressure now occurs at rest."
    assert verify_quote("chest pressure now occurs at rest", page)
    assert not verify_quote("he has chest pain when resting", page)
