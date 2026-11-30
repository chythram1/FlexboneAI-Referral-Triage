"""Read a faxed referral packet into pages with structure.

Everything here is deterministic (regex over the PDF text layer). It covers
rubric items 1 (patient identity per page) and 2 (dates / timeline), plus page
type, section headings and the fax cover sheet fields.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional

from pypdf import PdfReader

# Page types, with how much we trust each kind of source (1 = most trusted).
# Rubric "rules that apply to every item": report / clinician note > nurse or
# phone note > referral letter > anything the patient filled out.
PAGE_TYPES = [
    # (type, label, trust rank, title keywords)
    ("cover", "Fax cover sheet", 3, ["FACSIMILE", "FAX COVER"]),
    ("face_sheet", "Registration / insurance", 3, ["REGISTRATION", "FACE SHEET", "INSURANCE"]),
    ("history", "Problem list / history", 2, ["PROBLEM LIST", "HISTORY"]),
    ("med_list", "Medication / allergy list", 2, ["MEDICATION", "ALLERG"]),
    ("phone_note", "Telephone note", 2, ["TELEPHONE", "PHONE ENCOUNTER", "PHONE NOTE"]),
    ("nurse_note", "Nurse note", 2, ["NURSE", "NURSING"]),
    ("lab", "Lab report", 1, ["LABORATORY", "LAB REPORT", "PATHOLOGY"]),
    ("ecg", "ECG report", 1, ["ECG", "EKG", "ELECTROCARDIOGRAM", "HOLTER", "ECHOCARDIOGRAM"]),
    ("imaging", "Imaging report", 1, ["X-RAY", "XRAY", "MRI", "CT ", "CT SCAN", "ULTRASOUND", "RADIOGRAPH", "IMAGING"]),
    ("visit_note", "Visit note", 1, ["VISIT", "CONSULTATION", "CONSULT", "PROGRESS NOTE", "OFFICE NOTE",
                                     "POSTOPERATIVE", "DISCHARGE", "EMERGENCY DEPARTMENT", "URGENT CARE"]),
    ("patient_form", "Patient questionnaire", 4, ["QUESTIONNAIRE", "INTAKE FORM", "PATIENT REPORTED"]),
    ("immunization", "Immunization record", 3, ["IMMUNIZATION", "VACCINE"]),
]
TYPE_LABEL = {t: lbl for t, lbl, _, _ in PAGE_TYPES}
TYPE_LABEL.update({"referral_letter": "Referral letter", "other": "Other page"})
TYPE_RANK = {t: r for t, _, r, _ in PAGE_TYPES}
TYPE_RANK.update({"referral_letter": 3, "other": 3})

HEADING_RE = re.compile(r"^[A-Z0-9][A-Z0-9 ,&/()'\-]{3,}$")


def is_heading(line: str) -> bool:
    """ALL-CAPS line with more letters than digits and no table spacing."""
    if not HEADING_RE.match(line) or "   " in line or ":" in line:
        return False
    letters = sum(c.isalpha() for c in line)
    digits = sum(c.isdigit() for c in line)
    return letters >= 4 and letters > digits and len(line.split()) <= 8
DATE_FIELD_RE = re.compile(
    r"(?:Date of service|Date of study|Date and time|Date completed|Collected|Date of visit|Visit date|DATE|Date)\s*:?\s+"
    r"(\d{4}-\d{2}-\d{2})(?:\s+(\d{1,2}:\d{2}))?"
)
PATIENT_RE = re.compile(r"PATIENT:\s*([A-Za-z][A-Za-z .'\-]+?)\s*$", re.M)
DOB_MRN_RE = re.compile(r"DOB:\s*(\d{4}-\d{2}-\d{2})(?:\s+MRN:\s*([A-Z0-9\-]+))?")
FAX_FOOTER_RE = re.compile(r"(\d{4}-\d{2}-\d{2} \d{1,2}:\d{2})\s+FROM:.*?P\.\s*(\d+)\s+OF\s+(\d+)")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


ACRONYMS = {"Mri": "MRI", "Ct": "CT", "Ecg": "ECG", "Ekg": "EKG", "X-ray": "X-ray", "Ii": "II"}


def nice_title(s: str) -> str:
    """'MRI BRAIN WITH CONTRAST' -> 'MRI brain with contrast'."""
    words = s.lower().split()
    out = []
    for i, w in enumerate(words):
        cap = w.capitalize()
        if cap in ACRONYMS:
            out.append(ACRONYMS[cap])
        elif "-" in w and w.split("-")[1] in ("lead", "ray"):
            out.append(w if w.endswith("lead") else "X-ray")
        else:
            out.append(cap if i == 0 else w)
    return " ".join(out)


def norm_name(s: str) -> str:
    return re.sub(r"[^a-z]", "", (s or "").lower())


def parse_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _sections(lines: List[str]) -> List[Dict]:
    """Split a page into (heading, text) blocks using ALL-CAPS heading lines."""
    out: List[Dict] = []
    cur = {"heading": "", "lines": []}
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        # Table header rows and label:value rows are not headings.
        if is_heading(line):
            if cur["lines"] or cur["heading"]:
                out.append(cur)
            cur = {"heading": line, "lines": []}
        else:
            cur["lines"].append(line)
    out.append(cur)
    for s in out:
        s["text"] = _norm(" ".join(s["lines"]))
    return [s for s in out if s["text"] or s["heading"]]


def _classify(title: str, text: str) -> str:
    up = (title or "").upper()
    if "REASON FOR REFERRAL" in text.upper() and ("Dear" in text or "Sincerely" in text):
        return "referral_letter"
    for t, _, _, keys in PAGE_TYPES:
        if any(k in up for k in keys):
            return t
    up_text = text.upper()
    for t, _, _, keys in PAGE_TYPES:
        if any(k in up_text[:400] for k in keys):
            return t
    return "other"


def _strip_fax_footer(lines: List[str]) -> List[str]:
    return [l for l in lines if not FAX_FOOTER_RE.search(l)]


# PDFs often store "fi", "fl" and similar letter pairs as one ligature character, so
# "Sofia" on one page and "So\ufb01a" on another would look like two different patients.
LIGATURES = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi",
                           "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"})


def parse_page(num: int, layout: str) -> Dict:
    """Structure one page of text. PDFs and plain-text notes both go through here."""
    layout = layout.translate(LIGATURES)
    raw_lines = layout.splitlines()
    footer = None
    for l in raw_lines:
        m = FAX_FOOTER_RE.search(l)
        if m:
            footer = {"sent": m.group(1), "page": int(m.group(2)), "of": int(m.group(3))}
    lines = _strip_fax_footer(raw_lines)
    body = "\n".join(lines)

    pm = PATIENT_RE.search(body)
    dm = DOB_MRN_RE.search(body)
    patient = None
    if pm or dm:
        patient = {
            "name": pm.group(1).strip() if pm else None,
            "dob": dm.group(1) if dm else None,
            "mrn": dm.group(2) if dm and dm.group(2) else None,
        }

    # Title = first ALL-CAPS line that isn't the header block.
    title = ""
    for l in lines:
        s = l.strip()
        if not s or s.startswith(("PATIENT:", "DOB:")):
            continue
        s = re.split(r"\s{3,}PATIENT:", s)[0].strip()
        if is_heading(s) and len(s) > 5:
            title = s
            break

    ptype = _classify(title, body)
    secs = _sections([re.split(r"\s{3,}(?:PATIENT:|DOB:)", l)[0] for l in lines])

    # Document date: first labelled date field on the page.
    doc_date, doc_time = None, None
    dmatch = DATE_FIELD_RE.search(body)
    if dmatch:
        doc_date, doc_time = dmatch.group(1), dmatch.group(2)
    plain = _norm(body)
    return {
        "num": num,
        "layout": layout,
        "body": body,
        "plain": plain,
        "lines": [_norm(l) for l in lines if l.strip()],
        "sections": secs,
        "title": nice_title(title) if title and ptype != "referral_letter" else TYPE_LABEL.get(ptype, "Page"),
        "type": ptype,
        "type_label": TYPE_LABEL.get(ptype, "Page"),
        "trust": TYPE_RANK.get(ptype, 3),
        "patient": patient,
        "org": _norm(lines[0]).split("  ")[0] if lines else "",
        "date": doc_date,
        "time": doc_time,
        "footer": footer,
        "readable": len(plain) >= 40,
    }


def read_packet(path: str | Path) -> Dict:
    path = Path(path)
    data = path.read_bytes()
    reader = PdfReader(str(path))
    pages: List[Dict] = []
    for i, pg in enumerate(reader.pages, start=1):
        try:
            layout = pg.extract_text(extraction_mode="layout") or ""
        except Exception:  # pragma: no cover - fall back to plain mode
            layout = pg.extract_text() or ""
        pages.append(parse_page(i, layout))

    fax = _parse_cover(pages)
    return {
        "id": path.stem,
        "filename": path.name,
        "sha": hashlib.sha256(data).hexdigest()[:16],
        "page_count": len(pages),
        "pages": pages,
        "fax": fax,
    }


# "CHIEF COMPLAINT: Headache." or MTSamples-style "CHIEF COMPLAINT:, Headache.,"
INLINE_HEADING_RE = re.compile(r"(?<![A-Za-z])([A-Z][A-Z /&()'\-]{3,}?):\s*,?\s*")


# Common note headings written in mixed case ("Chief Complaint:"), upper-cased so they are found.
KNOWN_HEADINGS = ["chief complaint", "reason for consultation", "reason for consult", "reason for referral",
                  "reason for visit", "history of present illness", "past medical history", "family history",
                  "social history", "assessment and plan", "impression and plan", "assessment", "impression",
                  "diagnosis", "plan", "medications", "allergies", "physical examination", "review of systems"]
KNOWN_HEADING_RE = re.compile(r"\b(" + "|".join(KNOWN_HEADINGS) + r")\s*:", re.I)


def split_inline_headings(text: str) -> str:
    """Put inline headings on their own line so _sections can find them."""
    text = re.sub(r"\.,\s*", ".\n", text)  # MTSamples joins sentences with ".,"
    text = KNOWN_HEADING_RE.sub(lambda m: m.group(1).upper() + ":", text)
    out = []
    for line in text.splitlines():
        parts = INLINE_HEADING_RE.split(line)
        # parts = [before, HEADING, after, HEADING, after, ...]
        if parts[0].strip():
            out.append(parts[0].strip())
        for i in range(1, len(parts), 2):
            head = parts[i].strip()
            out.append(head if is_heading(head) else head + ":")
            if parts[i + 1].strip():
                out.append(parts[i + 1].strip())
    return "\n".join(out)


def packet_from_text(pages: List[str] | str, dates: Optional[List[Optional[str]]] = None,
                     page_types: Optional[List[Optional[str]]] = None, fax_datetime: Optional[str] = None,
                     packet_id: str = "text") -> Dict:
    """Build the same packet structure as read_packet() from plain text pages.

    Used by the guideline vignette tests and the public-dataset evaluation. A page
    without a "Date of service:" line gets its date from `dates`; `page_types`
    overrides the page classifier when the caller already knows the document type.
    """
    if isinstance(pages, str):
        pages = [pages]
    out = []
    for i, text in enumerate(pages, start=1):
        pg = parse_page(i, split_inline_headings(text))
        if dates and i <= len(dates) and dates[i - 1] and not pg["date"]:
            pg["date"] = dates[i - 1]
        if page_types and i <= len(page_types) and page_types[i - 1]:
            pg["type"] = page_types[i - 1]
            pg["type_label"] = TYPE_LABEL.get(pg["type"], "Page")
            pg["trust"] = TYPE_RANK.get(pg["type"], 3)
        out.append(pg)
    fax = _parse_cover(out)
    if fax_datetime:
        fax["datetime"] = fax_datetime
    return {"id": packet_id, "filename": f"{packet_id}.txt", "sha": packet_id, "page_count": len(out), "pages": out, "fax": fax}


def _parse_cover(pages: List[Dict]) -> Dict:
    fax: Dict = {"datetime": None, "from": None, "priority": None, "re_name": None,
                 "re_dob": None, "stated_pages": None, "message": None, "cover_page": None}
    cover = next((p for p in pages if p["type"] == "cover"), None)
    if cover:
        t = cover["body"]
        fax["cover_page"] = cover["num"]
        if m := re.search(r"DATE:\s*(\d{4}-\d{2}-\d{2}(?: \d{1,2}:\d{2})?)", t):
            fax["datetime"] = m.group(1)
        if m := re.search(r"FROM:\s*(.+?)\s*$", t, re.M):
            fax["from"] = _norm(m.group(1))
        if m := re.search(r"RE:\s*(?:Referral:\s*)?(.+?),\s*DOB\s*(\d{4}-\d{2}-\d{2})", t):
            fax["re_name"], fax["re_dob"] = _norm(m.group(1)), m.group(2)
        if m := re.search(r"PAGES:\s*(\d+)", t):
            fax["stated_pages"] = int(m.group(1))
        if m := re.search(r"\[\s*(X?)\s*\]\s*Urgent\s*\[\s*(X?)\s*\]\s*Routine", t, re.I):
            fax["priority"] = "urgent" if m.group(1) else ("routine" if m.group(2) else None)
        msg = next((s["text"] for s in cover["sections"] if s["heading"] == "MESSAGE"), None)
        fax["message"] = msg
    # Fall back to the fax footer stamped on every page.
    if not fax["datetime"]:
        f = next((p["footer"] for p in pages if p["footer"]), None)
        if f:
            fax["datetime"] = f["sent"]
            fax["stated_pages"] = fax["stated_pages"] or f["of"]
    return fax
