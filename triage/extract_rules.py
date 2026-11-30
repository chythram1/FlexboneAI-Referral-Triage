"""Deterministic fact extractor.

Reads every page sentence by sentence and turns clinical phrases into facts
from a fixed vocabulary of concepts (the same vocabulary the LLM extractor
uses). Every fact keeps the page number and the exact sentence it came from.

Three things keep it honest:
  * negation   - "no chest pain at rest" is recorded as explicitly absent,
                 never as present (rubric: missing is not negative, but an
                 explicit "no" is a real negative)
  * conditions - "call 911 if chest pressure occurs at rest" is an
                 instruction, not a symptom, so it is skipped
  * context    - a phrase in a problem list or family history is history,
                 not a current complaint
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from .decide import ROUTING_SECTIONS
from .pdf_reader import parse_date
from .vocab import CONCEPTS, OUT_OF_SCOPE, RATE_LOWERING_DRUGS

NEG_WORDS = {"no", "not", "denies", "denied", "without", "negative", "none", "never", "nor", "absent"}
CLAUSE_BREAK = re.compile(r"\b(?:but|however|although|though|except|now|then)\b|;")
# A new "HEADING:" inside a run of text starts a new field, so "COMPLICATIONS: None." can't
# negate a finding in the next field (found reading the NegEx corpus errors, EVALUATION.md).
HEADING_BREAK = re.compile(r"\b[A-Z][A-Z/ ]{3,}:")
# A negation that opens a list ("denies fever, chills, chest pain, or dyspnea") covers the whole
# list, which can run past the 7-word window. These words end the list and the negation with it.
LIST_END = re.compile(r"\b(?:and|but) (?:has|had|is|was|reports?|reported|complains?|notes?|describes?|states?)\b|"
                      r"\b(?:reports?|complains? of|endorses|positive for|admits to)\b", re.I)
# ConText-style past history: "history of stroke", "status post hip fracture", "prior fracture".
HISTORICAL = re.compile(r"\b(?:history of|hx of|h/o|prior|previous(?:ly)?|status post|s/p|remote)\b", re.I)
HISTORICAL_AFTER = re.compile(r"^[^.;]{0,60}?\b(?:\d+|one|two|three|four|five|several|many) years ago\b", re.I)
CONDITIONAL = re.compile(
    r"\bif\b|call 911|\bcall\b.{0,40}\bsooner\b|precautions|counsel(?:l)?ed to|asked to call|return if|seek care",
    re.I,
)
HISTORY_HEADINGS = {
    "PROBLEM LIST", "SURGICAL HISTORY", "FAMILY HISTORY", "SOCIAL HISTORY", "PAST MEDICAL HISTORY",
    "MEDICAL HISTORY (PATIENT REPORTED)", "LIFESTYLE", "ACKNOWLEDGMENTS", "CURRENT MEDICATIONS",
    "ALLERGIES AND INTOLERANCES", "IMMUNIZATION RECORD",
}
PLAN_HEADINGS = {"PLAN", "INSTRUCTIONS GIVEN", "ACTION", "RECOMMENDATIONS"}
HISTORY_PAGE_TYPES = {"history", "med_list", "patient_form", "immunization", "face_sheet", "cover"}
FAMILY_RE = re.compile(r"\b(?:father|mother|brother|sister|grandfather|grandmother|family history|uncle|aunt|sibling)\b", re.I)

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "a": 1}

HEADER_ROW = re.compile(r"^(?:Date of service|Date of study|Date and time|Date completed|Collected|Date:)", re.I)
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(])")


def sentences(text: str) -> List[str]:
    return [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]


def is_negated(sentence: str, start: int) -> bool:
    """NegEx-style check: a negation word in the few words before the match,
    inside the same clause, or a ': No' answer right after it."""
    clause = _clause_before(sentence, start)
    words = re.findall(r"[a-z]+", clause.lower())
    if any(w in NEG_WORDS for w in words[-7:]):
        return True
    # A negation opening a comma list reaches every item in it.
    for m in re.finditer(r"\b(?:" + "|".join(NEG_WORDS) + r")\b", clause, re.I):
        rest = clause[m.end():]
        if rest.count(",") >= 2 and not LIST_END.search(rest):
            return True
    # "Chest pain: No" (a form answer right after the finding, in the same field)
    after = sentence[start:start + 80]
    return bool(re.match(r"[^.;:]{0,40}:\s*(?:no|none|negative)\b", after, re.I))


def _clause_before(sentence: str, start: int) -> str:
    before = sentence[:start]
    parts = HEADING_BREAK.split(before)
    before = parts[-1] if parts else before
    parts = CLAUSE_BREAK.split(before)
    return parts[-1] if parts else before


def is_historical(sentence: str, start: int) -> bool:
    """Past history rather than a current problem: a trigger shortly before the match in the
    same clause, or "N years ago" shortly after it."""
    clause = _clause_before(sentence, start)
    tail = " ".join(clause.split()[-8:])
    return bool(HISTORICAL.search(tail) or HISTORICAL_AFTER.match(sentence[start:]))


def event_date(sentence: str, doc: Optional[date]) -> Tuple[Optional[str], str]:
    """When did the thing in this sentence happen? Falls back to the note date."""
    if not doc:
        return None, "undated"
    s = sentence.lower()
    m = re.search(r"\b(\d{1,2})/(\d{1,2})\b", s)
    if m:
        try:
            d = date(doc.year, int(m.group(1)), int(m.group(2)))
            if d > doc:
                d = date(doc.year - 1, d.month, d.day)
            return d.isoformat(), "stated date"
        except ValueError:
            pass
    m = re.search(r"\b(\d+|one|two|three|four|five|six|seven|a) days? ago\b", s)
    if m:
        g = m.group(1)
        n = int(g) if g.isdigit() else NUM_WORDS.get(g, 1)
        return (doc - timedelta(days=n)).isoformat(), "relative to note"
    if re.search(r"\byesterday\b|\blast night\b|\bthe day after\b|\bthe night before\b", s):
        return (doc - timedelta(days=1)).isoformat(), "relative to note"
    m = re.search(r"\b(?:last|on|this past)\s+(" + "|".join(WEEKDAYS) + r")\b", s)
    if m:
        target = WEEKDAYS.index(m.group(1))
        back = (doc.weekday() - target) % 7 or 7
        return (doc - timedelta(days=back)).isoformat(), "relative to note"
    if re.search(r"\b(?:today|this morning|tonight|this afternoon)\b", s):
        return doc.isoformat(), "relative to note"
    return doc.isoformat(), "note date"


def _context(page: Dict, heading: str, sentence: str, start: Optional[int] = None) -> str:
    if page["type"] in HISTORY_PAGE_TYPES or heading in HISTORY_HEADINGS:
        return "family" if heading == "FAMILY HISTORY" else "history"
    if FAMILY_RE.search(sentence) and re.search(r"\b(?:died|history of|had a|with)\b", sentence, re.I):
        return "family"
    if start is not None and is_historical(sentence, start):
        return "history"
    if heading in PLAN_HEADINGS:
        return "plan"
    return "clinical"


def _units(page: Dict) -> List[Tuple[str, str]]:
    """(section heading, sentence) pairs for a page. Tables become one row per unit."""
    out: List[Tuple[str, str]] = []
    for sec in page["sections"]:
        if page["type"] in ("lab", "ecg", "med_list", "face_sheet", "immunization", "history", "patient_form", "cover"):
            for line in sec["lines"]:
                out.append((sec["heading"], re.sub(r"\s+", " ", line).strip()))
        else:
            for s in sentences(sec["text"]):
                out.append((sec["heading"], s))
    return out


def extract(packet: Dict) -> List[Dict]:
    facts: List[Dict] = []
    seen = set()

    def add(concept: str, page: Dict, heading: str, sent: str, negated: bool = False,
            value=None, label: Optional[str] = None, ctx: Optional[str] = None, start: Optional[int] = None):
        spec = CONCEPTS.get(concept, {})
        key = (concept, page["num"], sent, negated)
        if key in seen:
            return
        seen.add(key)
        doc = parse_date(page["date"])
        ev, basis = event_date(sent, doc)
        facts.append({
            "id": f"f{len(facts) + 1}",
            "concept": concept,
            "label": label or spec.get("label", concept),
            "category": spec.get("category", "finding"),
            "specialty": spec.get("specialty"),
            "page": page["num"],
            "page_type": page["type"],
            "section": heading.title() if heading else "",
            "context": ctx or _context(page, heading, sent, start),
            "quote": sent,
            "doc_date": page["date"],
            "event_date": ev,
            "event_date_basis": basis,
            "negated": negated,
            "value": value,
            "source": "rules",
            "verified": True,
        })

    med_names = _med_names(packet)
    for page in packet["pages"]:
        if not page["readable"]:
            continue
        for heading, sent in _units(page):
            if HEADER_ROW.match(sent):
                continue
            conditional = bool(CONDITIONAL.search(sent))
            low = sent.lower()
            for concept, spec in CONCEPTS.items():
                if spec.get("custom"):
                    continue
                m = None
                for pat in spec["patterns"]:
                    m = re.search(pat, sent, re.I)
                    if m:
                        break
                if not m:
                    continue
                if any(not re.search(r, sent, re.I) for r in spec.get("require", [])):
                    continue
                if spec.get("exclude_prefix") and re.search(spec["exclude_prefix"] + r"\W{0,2}$", low[:m.start()]):
                    continue
                if conditional and spec.get("category") in ("red_flag", "symptom"):
                    continue
                neg = is_negated(sent, m.start())
                if neg and not spec.get("record_negated", spec.get("category") == "red_flag"):
                    continue
                add(concept, page, heading, sent, negated=neg, start=m.start())

            # Problems none of the clinics treat, only where the note says what the visit is about
            if heading.title() in ROUTING_SECTIONS and not conditional:
                for spec_name, pat in OUT_OF_SCOPE.items():
                    om = re.search(pat, sent, re.I)
                    if om and not is_negated(sent, om.start()) and not is_historical(sent, om.start()):
                        add("other_specialty", page, heading, sent, value=spec_name,
                            label=f"Needs {spec_name}", ctx="clinical")

            # Vitals with numbers (rubric item 6)
            if not conditional:
                for hm in re.finditer(r"\b(?:HR|heart rate|pulse)\s*(?:of\s*|was\s*|is\s*)?(\d{2,3})\b|bradycardia at (\d{2,3})", sent, re.I):
                    hr = int(hm.group(1) or hm.group(2))
                    if hr < 50:
                        add("bradycardia", page, heading, sent, value=hr, label=f"Heart rate {hr}")
                    elif hr > 120:
                        add("tachycardia", page, heading, sent, value=hr, label=f"Heart rate {hr}")
                for bm in re.finditer(r"\bBP\s*(\d{2,3})/(\d{2,3})", sent):
                    sbp = int(bm.group(1))
                    if sbp < 90:
                        add("hypotension", page, heading, sent, value=sbp, label=f"Blood pressure {bm.group(1)}/{bm.group(2)}")
                    elif sbp >= 180:
                        add("severe_hypertension", page, heading, sent, value=sbp, label=f"Blood pressure {bm.group(1)}/{bm.group(2)}")
                mm = re.search(r"morning stiffness[^.]{0,30}?(\d{2,3})\s*minutes", sent, re.I)
                if mm and int(mm.group(1)) >= 60:
                    add("morning_stiffness", page, heading, sent, value=int(mm.group(1)),
                        label=f"Morning stiffness about {mm.group(1)} minutes")
                pm = re.search(r"\blast(?:ed|ing)?\s+(?:about|around|over|more than|for)?\s*(\d{2,3})\s*minutes", sent, re.I)
                if pm and int(pm.group(1)) >= 15:
                    add("prolonged_episode", page, heading, sent, value=int(pm.group(1)),
                        label=f"Episode lasting about {pm.group(1)} minutes")

            # Medication changes in notes (rubric item 9)
            if page["type"] in ("visit_note", "nurse_note", "phone_note", "referral_letter"):
                verbs = r"(?:increase[ds]?|decrease[ds]?|start(?:ed)?|stop(?:ped)?|discontinue[ds]?|add(?:ed)?|reduce[ds]?)"
                if re.search(verbs, sent, re.I):
                    for med in med_names | RATE_LOWERING_DRUGS:
                        m_ = re.escape(med)
                        if re.search(verbs + r"\s+(?:the\s+)?(?:dose of\s+)?" + m_ + r"\b", sent, re.I) or \
                           re.search(r"\b" + m_ + r"\b[^.]{0,40}\b(?:was|is|be)\s+" + verbs, sent, re.I):
                            add("med_change", page, heading, sent, value=med.lower(),
                                label=f"{med.title()} dose change", ctx="clinical")

        # Section-level facts
        for sec in page["sections"]:
            h = sec["heading"]
            if h == "REASON FOR REFERRAL" and sec["text"]:
                first = sentences(sec["text"])[:2]
                add("referral_reason", page, h, " ".join(first), ctx="clinical")
            elif h == "PRIORITY REQUESTED BY REFERRER" and sec["text"]:
                add("referrer_priority_letter", page, h, sec["text"].split(" Sincerely")[0].strip(), ctx="clinical",
                    value=sec["text"].split()[0].lower())
            elif h in ("CHIEF COMPLAINT", "REASON FOR VISIT", "REASON FOR CONSULTATION", "REASON FOR CONSULT") and sec["text"]:
                add("chief_complaint", page, h, sentences(sec["text"])[0], ctx="clinical")
            elif h == "ASSESSMENT" and sec["text"]:
                add("assessment", page, h, sec["text"], ctx="clinical")
            elif h == "IMPRESSION" and sec["text"]:
                add("imaging_impression", page, h, sec["text"], ctx="clinical")
            elif h == "INTERPRETATION" and sec["text"] and page["type"] == "ecg":
                txt = sec["text"].split(" Interpretation reviewed")[0]
                abnormal = not re.match(r"normal (?:ecg|sinus rhythm)\b", txt, re.I)
                add("ecg_abnormal" if abnormal else "ecg_normal", page, h, txt, ctx="clinical")

        # Lab rows with an abnormal flag (rubric item 6)
        if page["type"] == "lab":
            for line in page["layout"].splitlines():
                lm = re.match(r"^\s*([A-Za-z][A-Za-z0-9 ,()\-/]+?)\s{2,}(\S+)\s{2,}.*?\s{2,}(H|L|HH|LL|A|Abnormal)\s*$", line)
                if not lm:
                    continue
                name, result, flag = lm.group(1).strip(), lm.group(2), lm.group(3)
                row = re.sub(r"\s+", " ", line).strip()
                concept = "lab_abnormal"
                if re.search(r"rheumatoid factor|anti-?ccp|citrullinated", name, re.I) and flag.startswith("H"):
                    concept = "inflammatory_serology"
                elif re.search(r"\bESR\b|sed(?:imentation)? rate|C-reactive|\bCRP\b", name, re.I) and flag.startswith("H"):
                    concept = "inflammatory_markers"
                elif re.search(r"troponin", name, re.I) and flag.startswith("H"):
                    concept = "troponin_elevated"
                add(concept, page, "LAB", row, value=f"{result} ({flag})", label=f"{name} {result} ({flag})", ctx="clinical")

        # Admin identifiers (rubric item 12)
        for im in re.finditer(r"member ID:?\s+([A-Z]{2,5}-?\d{3,})", page["body"], re.I):
            add("member_id", page, "", f"Member ID {im.group(1)}", value=im.group(1), ctx="admin")

    return facts


def _med_names(packet: Dict) -> set:
    names = set()
    for p in packet["pages"]:
        if p["type"] != "med_list":
            continue
        in_meds = False
        for line in p["layout"].splitlines():
            s = line.strip()
            if s.startswith("CURRENT MEDICATIONS"):
                in_meds = True
                continue
            if s.startswith("ALLERG"):
                in_meds = False
            if in_meds and s and not s.startswith("Medication"):
                first = re.split(r"\s{2,}", s)[0]
                word = re.match(r"[A-Za-z][A-Za-z\-]+", first)
                if word and len(word.group(0)) > 3:
                    names.add(word.group(0).lower())
    return names
