"""Turn extracted facts into a triage decision with deterministic rules.

The LLM (when used) only extracts facts. Every destination, urgency and next
step here comes from a named rule, and every rule records which facts made it
fire, so the decision can be traced back to a page.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime
from typing import Dict, List, Optional

from .pdf_reader import norm_name, parse_date
from .vocab import RATE_LOWERING_DRUGS, SPECIALTY_DEST

URGENCY_RANK = {"routine": 1, "urgent": 2, "emergent": 3}
DEST_INFO = {
    "ED": "Emergency department",
    "Blue": "Blue Clinic (Cardiology)",
    "Red": "Red Clinic (Orthopedics)",
    "Green": "Green Clinic (Neurology)",
    "Referrer": "Back to referring provider",
}
# Sections that say what the referral is about (rubric item 3). The synonyms on the second
# line were added after reading the development half of the MTSamples evaluation (EVALUATION.md).
ROUTING_SECTIONS = {"Reason For Referral", "Chief Complaint", "Reason For Visit", "Assessment", "Impression",
                    "Reason For Consultation", "Reason For Consult", "Diagnosis", "Diagnoses", "Admitting Diagnosis",
                    "Assessment And Plan", "Impression And Plan"}

# Where each rule comes from. Full citations, and where a rule departs from its
# source, are in RUBRIC.md ("Clinical basis"). "Local judgment" means no guideline
# sets that threshold and the number is mine.
RULE_SOURCES = {
    "ED-CHEST": "2021 AHA/ACC chest pain guideline",
    "ED-TIA": "AHA/ASA TIA statements (2009, 2023); NICE NG128",
    "NEURO-DEFICIT": "AHA/ASA TIA statements (2009, 2023); NICE NG128",
    "ED-HEADACHE": "ACEP 2019 acute headache policy",
    "ED-CAUDA": "GIRFT national suspected CES pathway (2023)",
    "ED-TROPONIN": "2021 AHA/ACC chest pain guideline",
    "ED-MENINGISM": "IDSA bacterial meningitis guideline (2004)",
    "SYNCOPE-HIGH-RISK": "2017 ACC/AHA/HRS and 2018 ESC syncope guidelines",
    "SYNCOPE": "2017 ACC/AHA/HRS and 2018 ESC syncope guidelines",
    "BRADY-SYNCOPE": "2018 ACC/AHA/HRS bradycardia guideline",
    "BRADY-SYMPTOMATIC": "2018 ACC/AHA/HRS bradycardia guideline",
    "BRADY": "2018 ACC/AHA/HRS bradycardia guideline",
    "CHEST-EXERTIONAL": "2021 AHA/ACC chest pain guideline",
    "FRACTURE-SUSPECTED": "NICE NG38; BSSH scaphoid standard",
    "RHEUM-NOT-ORTHO": "2010 ACR/EULAR RA criteria",
    "RHEUM-OUT-OF-SCOPE": "2010 ACR/EULAR RA criteria",
    "OUT-OF-SCOPE": "Local judgment (clinic scope)",
    "ED-DISSECTION": "2022 ACC/AHA aortic disease guideline",
    "ED-SEPTIC-JOINT": "BSR/BOA hot swollen joint guideline (2006)",
    "ED-COMPARTMENT": "BOAST compartment syndrome standard",
    "ED-HEAD-INJURY": "NICE NG232 head injury (2023)",
    "ED-STATUS-EPILEPTICUS": "NICE NG217 epilepsies (2022)",
    "SEIZURE-FIRST": "NICE NG217 epilepsies (2022)",
}


def rule_source(rule_id: str) -> str:
    if rule_id.startswith("ROUTE-"):
        return "Local judgment (clinic scope)"
    return RULE_SOURCES.get(rule_id, "Local judgment")


def _days(a: Optional[str], b: Optional[date]) -> Optional[int]:
    d = parse_date(a)
    return (b - d).days if d and b else None


class Decision:
    def __init__(self, packet: Dict, facts: List[Dict]):
        self.p = packet
        self.facts = facts
        self.flags: List[Dict] = []
        self.routes: Dict[str, Dict] = {}
        self.rules: List[Dict] = []
        self.review_reasons: List[str] = []
        fx = packet["fax"].get("datetime")
        self.fax_dt = datetime.strptime(fx, "%Y-%m-%d %H:%M") if fx and len(fx) > 10 else None
        self.fax_date = parse_date(fx) or self._latest_doc_date()

    # ------------------------------------------------------------ helpers
    def _latest_doc_date(self) -> Optional[date]:
        ds = [parse_date(pg["date"]) for pg in self.p["pages"] if pg["date"]]
        ds = [d for d in ds if d]
        return max(ds) if ds else None

    def flag(self, kind: str, severity: str, message: str, pages=(), item: Optional[int] = None):
        self.flags.append({"type": kind, "severity": severity, "message": message,
                           "pages": sorted(set(pages)), "rubric_item": item})

    def active(self, *concepts, context=("clinical",), max_days=None, sections=None) -> List[Dict]:
        out = []
        for f in self.facts:
            if f["concept"] not in concepts or f["negated"] or f.get("excluded") or not f.get("verified", True):
                continue
            if context and f["context"] not in context:
                continue
            if sections and f["section"] not in sections:
                continue
            if max_days is not None:
                d = _days(f["event_date"] or f["doc_date"], self.fax_date)
                if d is None or d > max_days:
                    continue
            out.append(f)
        return out

    def route(self, dest: str, urgency: str, rule_id: str, reason: str, facts: List[Dict],
              item: int, note: Optional[str] = None, review: Optional[str] = None):
        r = self.routes.setdefault(dest, {"dest": dest, "name": DEST_INFO[dest], "urgency": urgency,
                                          "reasons": [], "notes": []})
        if URGENCY_RANK[urgency] > URGENCY_RANK[r["urgency"]]:
            r["urgency"] = urgency
        fids = sorted({f["id"] for f in facts}, key=lambda x: int(x[1:]))
        r["reasons"].append({"rule": rule_id, "text": reason, "urgency": urgency, "facts": fids, "rubric_item": item,
                             "source": rule_source(rule_id)})
        if note and note not in r["notes"]:
            r["notes"].append(note)
        self.rules.append({"rule": rule_id, "dest": dest, "urgency": urgency, "text": reason,
                           "facts": fids, "rubric_item": item, "source": rule_source(rule_id)})
        if review:
            self.review_reasons.append(review)

    @staticmethod
    def _most_recent_event(facts: List[Dict]) -> Optional[str]:
        """Prefer dates the note actually states over the note's own date."""
        precise = [f["event_date"] for f in facts if f["event_date"] and f["event_date_basis"] in ("stated date", "relative to note")]
        pool = precise or [f["event_date"] or f["doc_date"] for f in facts if (f["event_date"] or f["doc_date"])]
        return max(pool) if pool else None

    # ------------------------------------------------------------ item 1: identity
    def check_identity(self):
        fax = self.p["fax"]
        names = [pg["patient"]["name"] for pg in self.p["pages"] if pg["patient"] and pg["patient"]["name"]]
        dobs = [pg["patient"]["dob"] for pg in self.p["pages"] if pg["patient"] and pg["patient"]["dob"]]
        name = fax.get("re_name") or (Counter(names).most_common(1)[0][0] if names else None)
        dob = fax.get("re_dob") or (Counter(dobs).most_common(1)[0][0] if dobs else None)
        self.identity = {"name": name, "dob": dob}
        excluded = []
        for pg in self.p["pages"]:
            pt = pg["patient"]
            pg["identity"] = "unknown"
            if not pt:
                if pg["type"] not in ("cover",):
                    self.flag("unconfirmed_page", "low", f"Page {pg['num']} has no patient header, so it can't be matched to {name}.", [pg["num"]], 1)
                continue
            bad_name = name and pt["name"] and norm_name(pt["name"]) != norm_name(name)
            bad_dob = dob and pt["dob"] and pt["dob"] != dob
            if bad_name or bad_dob:
                pg["identity"] = "mismatch"
                pg["excluded"] = True
                excluded.append(pg["num"])
                self.flag("wrong_patient", "high",
                          f"Page {pg['num']} ({pg['type_label']}) belongs to {pt['name']} (DOB {pt['dob']}), not {name}. "
                          f"Excluded from the decision; tell the sending office.", [pg["num"]], 1)
            else:
                pg["identity"] = "match"
        for f in self.facts:
            if f["page"] in excluded:
                f["excluded"] = True
        # Demographics from the face sheet / DOB
        mrns = {pg["patient"]["mrn"] for pg in self.p["pages"] if pg.get("identity") == "match" and pg["patient"]["mrn"]}
        self.identity["mrn"] = sorted(mrns)[0] if mrns else None
        d = parse_date(dob)
        self.identity["age"] = (self.fax_date.year - d.year - ((self.fax_date.month, self.fax_date.day) < (d.month, d.day))) if d and self.fax_date else None
        sex = re.search(r"\bSex\s+(Male|Female|Other)\b", " ".join(pg["plain"] for pg in self.p["pages"]))
        self.identity["sex"] = sex.group(1) if sex else None
        if len(mrns) > 1:
            self.flag("conflict", "medium", f"More than one MRN appears for this patient: {', '.join(sorted(mrns))}.", [], 1)

    # ------------------------------------------------------------ items 2, 9, 11, 12: packet checks
    def check_packet(self):
        p, fax = self.p, self.p["fax"]
        if fax.get("stated_pages") and fax["stated_pages"] != p["page_count"]:
            self.flag("missing", "high", f"The fax cover says {fax['stated_pages']} pages but {p['page_count']} arrived. Ask the sender for the missing pages.", [], 2)
        for pg in p["pages"]:
            if not pg["readable"]:
                self.flag("unreadable", "high", f"Page {pg['num']} has no readable text (possibly a scanned image). It was not used; a person needs to read it.", [pg["num"]], 2)
            if pg["type"] in ("visit_note", "lab", "imaging", "ecg", "nurse_note", "phone_note") and not pg["date"]:
                self.flag("missing", "low", f"Page {pg['num']} ({pg['type_label']}) has no date, so it gets less weight.", [pg["num"]], 2)
            # Documents dated after the fax was sent
            if pg["date"] and self.fax_date and not pg.get("excluded"):
                d = parse_date(pg["date"])
                late = d and d > self.fax_date
                if not late and self.fax_dt and pg["time"] and d == self.fax_date:
                    t = datetime.strptime(f"{pg['date']} {pg['time']}", "%Y-%m-%d %H:%M")
                    late = t > self.fax_dt
                if late:
                    self.flag("inconsistent", "medium",
                              f"Page {pg['num']} ({pg['type_label']}) is dated {pg['date']}{' ' + pg['time'] if pg['time'] else ''}, "
                              f"after the fax was sent ({fax['datetime']}). At least one timestamp in this packet is wrong.", [pg["num"]], 2)
            # Out-of-date imaging and patient forms
            age_days = _days(pg["date"], self.fax_date)
            if pg["type"] == "imaging" and age_days is not None and age_days > 365 and not pg.get("excluded"):
                self.flag("stale", "medium", f"{pg['title']} on page {pg['num']} is from {pg['date']} ({age_days // 365} yr old). "
                          "It is shown but not used to rule out a current problem.", [pg["num"]], 6)
            if pg["type"] == "patient_form" and age_days is not None and age_days > 365:
                self.flag("stale", "low", f"Patient questionnaire on page {pg['num']} is from {pg['date']} and may not reflect current history.", [pg["num"]], 10)

        letter = next((pg for pg in p["pages"] if pg["type"] == "referral_letter" and not pg.get("excluded")), None)
        self.letter = letter
        if not letter:
            self.flag("missing", "medium", "No referral letter found. The reason for referral comes from the latest visit note instead.", [], 3)

        # Referrer priority (item 11)
        letter_pr = next((f for f in self.facts if f["concept"] == "referrer_priority_letter" and not f.get("excluded")), None)
        lp = letter_pr["value"] if letter_pr and letter_pr["value"] in ("urgent", "routine", "emergent", "stat") else None
        cp = fax.get("priority")
        if cp and lp and cp != lp:
            self.flag("conflict", "low", f"The fax cover says {cp} but the letter says {lp}. Using the higher one.", [fax.get("cover_page") or 1, letter_pr["page"]], 11)
        pr = [x for x in (cp, lp) if x]
        self.referrer_priority = max(pr, key=lambda x: URGENCY_RANK.get(x, 2)) if pr else None
        if self.referrer_priority == "stat":
            self.referrer_priority = "emergent"
        if not pr:
            self.flag("missing", "low", "The referrer did not mark a priority.", [], 11)

        # Medication list out of date (item 9)
        for pg in p["pages"]:
            if pg["type"] != "med_list" or pg.get("excluded"):
                continue
            m = re.search(r"reconciled:?\s*(\d{4}-\d{2}-\d{2})", pg["plain"], re.I)
            recon = m.group(1) if m else None
            pg["reconciled"] = recon
            for f in self.active("med_change", context=None):
                if recon and f["doc_date"] and f["doc_date"] > recon:
                    self.flag("stale", "medium", f"The medication list (page {pg['num']}) was last reconciled {recon}, but page {f['page']} "
                              f"changed {f['value']} on {f['doc_date']}. Using the newer dose.", [pg["num"], f["page"]], 9)
            # Contrast reaction hidden outside the allergy list
            allergy_text = pg["plain"].split("ALLERGIES", 1)[-1].lower()
            reactions = self.active("contrast_reaction", context=None)
            if reactions and not re.search(r"contrast|gadolin|iodin", allergy_text):
                req = self.active("contrast_requested", context=("clinical", "plan"))
                req = [f for f in req if f["page_type"] in ("referral_letter", "visit_note")]
                msg = (f"A reaction to imaging contrast is documented on page {reactions[0]['page']} ({reactions[0]['doc_date']}) "
                       f"but is not on the allergy list (page {pg['num']}).")
                if req:
                    msg += f" The referrer is asking for a study with contrast (page {req[0]['page']}); whoever orders imaging must see this."
                self.flag("conflict", "high", msg, [reactions[0]["page"], pg["num"]] + [r["page"] for r in req[:1]], 9)
        if not any(pg["type"] == "med_list" for pg in p["pages"]):
            self.flag("missing", "low", "No medication or allergy list in the packet.", [], 9)

        # Insurance member ID mismatch (item 12)
        ids = {}
        for f in self.facts:
            if f["concept"] == "member_id" and not f.get("excluded"):
                ids.setdefault(f["value"], []).append(f["page"])
        if len(ids) > 1:
            parts = "; ".join(f"{k} on page {', '.join(map(str, v))}" for k, v in ids.items())
            self.flag("conflict", "low", f"Insurance member IDs don't match ({parts}). Verify with the referring office before scheduling. This does not delay care.",
                      [pg for v in ids.values() for pg in v], 12)

    # ------------------------------------------------------------ items 4-10: clinical rules
    def apply_rules(self):
        fd = self.fax_date

        # --- Emergency red flags (item 5)
        rest = self.active("chest_pain_rest", max_days=14)
        chest_pages = {f["page"] for f in self.active("chest_pain", "chest_pain_rest", "chest_pain_exertional", max_days=14)}
        assoc = [f for f in self.active("acs_associated", "prolonged_episode", max_days=14) if f["page"] in chest_pages]
        if rest or assoc:
            ev = rest + assoc
            when = self._most_recent_event(ev)
            self.route("ED", "emergent", "ED-CHEST",
                       f"Chest pain at rest or a prolonged episode with sweating (most recent {when}) can be an acute coronary syndrome.",
                       ev, 5, review="Emergent chest pain")
            self.route("Blue", "urgent", "ED-CHEST", "Cardiology follow-up after emergency evaluation.", ev, 5,
                       note="Book after the ED visit.")

        deficits = self.active("neuro_deficit", "stroke_tia")
        acute = [f for f in deficits if re.search(r"sudden|transient|could not|resolved", f["quote"], re.I)]
        if acute:
            pages = {f["page"] for f in acute}
            group = [f for f in deficits if f["page"] in pages]
            when = self._most_recent_event(group)
            days = _days(when, fd)
            if days is not None and days <= 2:
                self.route("ED", "emergent", "ED-TIA",
                           f"Sudden focal weakness or speech change on {when} ({days} day(s) before the fax). A TIA or stroke "
                           "within 48 hours needs emergency evaluation, even if it has resolved.", group, 5, review="Emergent neurologic event")
                self.route("Green", "urgent", "ED-TIA", "Neurology follow-up after emergency evaluation.", group, 5,
                           note="Book after the ED visit.")
            else:
                self.route("Green", "urgent", "NEURO-DEFICIT",
                           f"Sudden focal neurologic symptoms on {when} ({days} days before the fax).", group, 5,
                           review="Focal neurologic event outside the 48-hour window")
        elif deficits:
            self.route("Green", "urgent", "NEURO-DEFICIT", "Unexplained focal weakness, numbness or speech change.", deficits, 5)

        for concept, rid, text in (("thunderclap", "ED-HEADACHE", "Thunderclap or worst-ever headache can be a brain bleed."),
                                   ("cauda_equina", "ED-CAUDA", "Saddle numbness or new bladder/bowel change can be cauda equina syndrome."),
                                   ("troponin_elevated", "ED-TROPONIN", "Raised troponin means possible heart muscle injury."),
                                   ("aortic_dissection", "ED-DISSECTION", "Tearing chest or back pain can be an aortic dissection."),
                                   ("compartment_syndrome", "ED-COMPARTMENT", "Pain out of proportion to the injury can be compartment syndrome."),
                                   ("status_epilepticus", "ED-STATUS-EPILEPTICUS", "A seizure over 5 minutes or repeated seizures need emergency care.")):
            fs = self.active(concept, max_days=14)
            if concept == "cauda_equina":
                # The national pathway (GIRFT) reads bladder or bowel change as a CES sign in someone with
                # back pain or sciatica. Saddle numbness counts on its own. Without this, "unable to urinate"
                # with a kidney stone would send the patient to the spine pathway.
                back = self.active("joint_pain", "spine", max_days=60)
                back = [f for f in back if f["concept"] == "spine" or re.search(r"back|lumbar|buttock|sciatic", f["quote"], re.I)]
                fs = [f for f in fs if re.search(r"saddle|groin|buttocks|cauda", f["quote"], re.I)] + (
                    [f for f in fs if not re.search(r"saddle|groin|buttocks|cauda", f["quote"], re.I)] if back else [])
                if fs and back:
                    fs = fs + back
            if fs:
                self.route("ED", "emergent", rid, text, fs, 5, review=text)
                if concept in ("cauda_equina", "compartment_syndrome"):
                    self.route("Red", "urgent", rid, "Orthopedic follow-up after emergency evaluation.", fs, 5)
                elif concept == "aortic_dissection":
                    self.route("Blue", "urgent", rid, "Cardiology follow-up after emergency evaluation.", fs, 5)
                elif concept == "status_epilepticus":
                    self.route("Green", "urgent", rid, "Neurology follow-up after emergency evaluation.", fs, 5)
        # Infected joint: named outright, or a hot swollen joint with fever
        septic = self.active("septic_joint", max_days=14)
        hot, fev = self.active("hot_swollen_joint", max_days=7), self.active("fever", max_days=7)
        if septic or (hot and fev):
            ev = septic + (hot + fev if hot and fev else [])
            self.route("ED", "emergent", "ED-SEPTIC-JOINT", "A possibly infected joint needs same-day aspiration and antibiotics.", ev, 5,
                       review="Possible septic joint")
            self.route("Red", "urgent", "ED-SEPTIC-JOINT", "Orthopedic follow-up after emergency evaluation.", ev, 5)

        # Head injury while on a blood thinner
        head = self.active("head_injury", max_days=2)
        thinner = self.active("anticoagulant", context=("clinical", "plan", "history"))
        if head and thinner:
            self.route("ED", "emergent", "ED-HEAD-INJURY",
                       "Head injury in someone on a blood thinner needs a CT scan within hours, even without symptoms.",
                       head + thinner[:1], 5, review="Head injury on a blood thinner")

        # First seizure: specialist within 2 weeks, so urgent neurology
        first = self.active("first_seizure", max_days=30)
        if first and "ED" not in self.routes:
            self.route("Green", "urgent", "SEIZURE-FIRST", "A first seizure should be seen by a neurologist quickly.", first, 5)

        stiff, fever = self.active("neck_stiffness", max_days=7), self.active("fever", max_days=7)
        if stiff and fever:
            self.route("ED", "emergent", "ED-MENINGISM", "Fever with neck stiffness can be meningitis.", stiff + fever, 5, review="Possible meningitis")

        # --- Syncope (item 5 with item 10 risk modifiers)
        syn = self.active("syncope")
        if syn:
            feats = []
            pal = [f for f in syn if re.search(r"palpitation", f["quote"], re.I)] + self.active("syncope_seated")
            if pal:
                feats.append(("fainting with palpitations or while seated", pal))
            fh = self.active("fh_sudden_death", context=("clinical", "family", "history"))
            if fh:
                feats.append(("family history of sudden death", fh))
            ecg = self.active("ventricular_ectopy", "ecg_abnormal")
            if ecg:
                feats.append(("abnormal ECG", ecg))
            hf = self.active("heart_failure", context=("clinical", "history"))
            if hf:
                feats.append(("known heart failure", hf))
            when = self._most_recent_event(syn)
            days = _days(when, fd)
            ev = syn + [f for _, fs in feats for f in fs]
            names = ", ".join(n for n, _ in feats)
            if feats and days is not None and days <= 3:
                self.route("ED", "emergent", "SYNCOPE-HIGH-RISK",
                           f"Fainting {days} day(s) ago with high-risk features ({names}).", ev, 5, review="Recent high-risk syncope")
                self.route("Blue", "urgent", "SYNCOPE-HIGH-RISK", "Cardiology follow-up after emergency evaluation.", ev, 5)
            elif feats:
                self.route("Blue", "urgent", "SYNCOPE-HIGH-RISK",
                           f"Fainting on {when} with high-risk features: {names}. Possible arrhythmia.", ev, 5,
                           note=f"Last faint was {days} days before the fax with no repeat episode documented, so this is urgent rather "
                                "than emergent. A clinician should confirm; same-day ED evaluation is reasonable if anything recurs.",
                           review="High-risk syncope placed as urgent, not emergent")
            else:
                self.route("Blue", "routine", "SYNCOPE", f"Fainting on {when} without documented high-risk features.", syn, 5,
                           review="Syncope without high-risk features")

        # --- Slow heart rate with symptoms (items 5, 6, 9)
        brady = self.active("bradycardia", max_days=30)
        if brady:
            symptoms = self.active("near_syncope", "syncope", "hypotension", max_days=30)
            low = min([f["value"] for f in brady if isinstance(f["value"], int)] or [99])
            changes = [f for f in self.active("med_change", max_days=90) if f["value"] in RATE_LOWERING_DRUGS]
            note = None
            if changes:
                c = changes[-1]
                note = f"{c['value'].title()} was changed on {c['doc_date']} (page {c['page']}), weeks before the slow heart rate. Likely medication effect; ask the referrer to review the dose now."
            if symptoms and (low < 40 or self.active("syncope", max_days=30)):
                self.route("ED", "emergent", "BRADY-SYNCOPE", f"Heart rate {low} with fainting or very slow rate.", brady + symptoms, 5, review="Symptomatic bradycardia")
            elif symptoms:
                self.route("Blue", "urgent", "BRADY-SYMPTOMATIC",
                           f"Heart rate {low if low < 99 else 'below 50'} with near-fainting or low blood pressure (symptomatic bradycardia).",
                           brady + symptoms + changes, 5, note=note, review="Symptomatic bradycardia")
            else:
                self.route("Blue", "routine", "BRADY", "Slow heart rate without documented symptoms.", brady, 6, note=note)

        # --- Exertional chest pain (item 4)
        ex = self.active("chest_pain_exertional", max_days=60)
        if ex:
            self.route("Blue", "urgent", "CHEST-EXERTIONAL", "Chest pain or pressure with exertion suggests angina; needs testing within days.", ex, 4)

        # --- Second problems and new injuries (items 6, 8)
        frac = self.active("scaphoid_concern", "fracture", max_days=30)
        if frac:
            self.route("Red", "urgent", "FRACTURE-SUSPECTED",
                       "Suspected fracture. Snuffbox tenderness after a fall on an outstretched hand needs immobilization and repeat imaging "
                       "even when the first X-ray is normal, because scaphoid fractures are often hidden at first.", frac, 8)

        # --- Routine specialty routing from the problem being referred (items 3, 7)
        routing = [f for f in self.facts if not f["negated"] and not f.get("excluded") and f.get("verified", True)
                   and f["context"] == "clinical" and (f["section"] in ROUTING_SECTIONS or f["concept"] == "llm_problem") and f.get("specialty") in SPECIALTY_DEST
                   and (f["page_type"] == "referral_letter" or f["concept"] == "llm_problem" or (_days(f["doc_date"], fd) is not None and _days(f["doc_date"], fd) <= 30))]
        by_spec: Dict[str, List[Dict]] = {}
        for f in routing:
            by_spec.setdefault(f["specialty"], []).append(f)
        for spec, fs in by_spec.items():
            labels = sorted({f["label"].lower() for f in fs})
            self.route(SPECIALTY_DEST[spec], "routine", f"ROUTE-{spec.upper()}",
                       f"Referred problem maps to {spec}: {', '.join(labels)}.", fs, 7)

        # --- Body part is not specialty: inflammatory arthritis (item 7)
        sero = self.active("inflammatory_serology")
        syn_ = self.active("synovitis")
        stiff_ = self.active("morning_stiffness")
        named = [f for f in self.active("rheum_diagnosis") if f["section"] in ROUTING_SECTIONS]
        if sero or (syn_ and stiff_) or named:
            ev = sero + syn_ + stiff_ + named + self.active("inflammatory_markers")
            red = self.routes.get("Red")
            if red and all(r["rule"] == "ROUTE-ORTHOPEDICS" for r in red["reasons"]):
                only_joint = all(self._fact(fid)["concept"] in ("joint_pain", "hot_swollen_joint") for r in red["reasons"] for fid in r["facts"])
                if only_joint:
                    del self.routes["Red"]
                    self.rules.append({"rule": "RHEUM-NOT-ORTHO", "dest": "Red", "urgency": None,
                                       "text": "Removed Red Clinic: the joint pain is inflammatory, not mechanical.",
                                       "facts": [f["id"] for f in ev], "rubric_item": 7, "source": rule_source("RHEUM-NOT-ORTHO")})
            self.route("Referrer", "routine", "RHEUM-OUT-OF-SCOPE",
                       "Pattern of inflammatory arthritis (likely rheumatoid arthritis). Rheumatology is not offered by any of the three clinics.",
                       ev, 7, note="Send back today recommending rheumatology referral within weeks, since early disease-modifying treatment protects the joints.")

        # --- Out-of-scope problems the LLM identified (item 7)
        if not any(d in self.routes for d in ("Blue", "Red", "Green")):
            by_need: Dict[str, List[Dict]] = {}
            for f in self.facts:
                if f["concept"] == "other_specialty" and f.get("verified") and not f.get("excluded") and not f["negated"]:
                    by_need.setdefault(str(f["value"]), []).append(f)
            for need, fs in by_need.items():
                model_only = all(f.get("source") != "rules" for f in fs)
                self.route("Referrer", "routine", "OUT-OF-SCOPE", f"Main problem needs {need}, which none of the clinics provide.", fs, 7,
                           note=f"Send back recommending a {need} referral.",
                           review="Out-of-scope routing proposed by the language model" if model_only else None)

        # --- Surgery planning hold (item 9)
        red = self.routes.get("Red")
        if red and self.active("arthroplasty", context=("clinical", "plan")):
            reasons = []
            blue = self.routes.get("Blue")
            if blue and URGENCY_RANK[blue["urgency"]] >= 2:
                reasons.append("cardiology review comes first")
            if self.active("anticoagulant", context=("clinical", "plan", "history")):
                reasons.append("the blood thinner needs a peri-operative plan")
            if reasons:
                red["notes"].append("Schedule the consult, but hold surgical planning: " + " and ".join(reasons) + ".")

        # --- Referrer priority is a floor, never a ceiling (item 11)
        rp = self.referrer_priority
        if self.routes and rp in URGENCY_RANK:
            top = max(URGENCY_RANK[r["urgency"]] for r in self.routes.values())
            if URGENCY_RANK[rp] > top:
                primary = next(iter(self.routes.values()))
                primary["urgency"] = rp
                primary["notes"].append(f"Kept at the referrer's '{rp}' because no clinician has reviewed a downgrade.")

        # Letter superseded by newer, worse pages (rule: newest page wins)
        if self.letter and self.letter["date"]:
            newer = [f for f in self.facts if f["category"] == "red_flag" and not f["negated"] and not f.get("excluded")
                     and f["context"] == "clinical" and f["doc_date"] and f["doc_date"] > self.letter["date"]]
            if newer:
                self.flag("stale", "medium",
                          f"The referral letter (page {self.letter['num']}, {self.letter['date']}) is older than page "
                          f"{newer[-1]['page']} ({newer[-1]['doc_date']}), which describes something worse. The newer page wins.",
                          [self.letter["num"], newer[-1]["page"]], 4)

        # Missing tests the decision would normally lean on (item 6)
        has_ecg = any(pg["type"] == "ecg" and not pg.get("excluded") for pg in self.p["pages"]) or self.active("ecg_normal", "ecg_abnormal")
        if (self.active("syncope") or self.active("chest_pain")) and not has_ecg:
            self.flag("missing", "medium", "Fainting or chest pain is described but there is no ECG in the packet.", [], 6)

    def _fact(self, fid: str) -> Dict:
        return next(f for f in self.facts if f["id"] == fid)

    # ------------------------------------------------------------ assemble
    def run(self) -> Dict:
        self.check_identity()
        self.check_packet()
        self.apply_rules()

        order = {"ED": 0, "Blue": 1, "Red": 2, "Green": 3, "Referrer": 4}
        routes = sorted(self.routes.values(), key=lambda r: (-URGENCY_RANK[r["urgency"]], order[r["dest"]]))
        overall = max((r["urgency"] for r in routes), key=lambda u: URGENCY_RANK[u], default=None)
        high_conflicts = [f for f in self.flags if f["severity"] == "high"]
        if any(f["type"] == "wrong_patient" for f in high_conflicts):
            self.review_reasons.append("Packet contains another patient's page")

        if not routes:
            action = ("hold", "Hold for more information",
                      "The tool could not place this patient in any clinic. A clinician should read the packet and the referrer may need to clarify what they are asking.")
            self.review_reasons.append("No destination found")
        elif "ED" in self.routes:
            action = ("call_now", "Call the patient and referrer now",
                      "Direct the patient to the emergency department today and tell the referring office. Book the clinic follow-up listed below.")
        elif [f for f in self.flags if f["type"] in ("missing", "unreadable") and f["severity"] == "high"]:
            action = ("hold", "Hold for more information", "Request the missing or unreadable pages before scheduling.")
        elif self.review_reasons:
            action = ("review", "Flag for clinician review today",
                      "Then schedule within 7 days for urgent destinations." if overall == "urgent" else "Then schedule.")
        elif set(self.routes) == {"Referrer"}:
            action = ("return", "Return to the referring provider", "Send the recommendation below back to the referring office.")
        else:
            action = ("schedule", "Schedule", "Book the destinations below in the standard queue." if overall == "routine"
                      else "Book within 7 days.")

        rp = self.referrer_priority
        override = None
        if overall and rp in URGENCY_RANK and URGENCY_RANK[overall] > URGENCY_RANK[rp]:
            override = f"Raised from the referrer's '{rp}' to '{overall}' based on the rules above."

        conf = "high"
        if any(f["severity"] == "high" for f in self.flags) or self.review_reasons:
            conf = "medium"
        if not routes or any(r["rule"] == "OUT-OF-SCOPE" for r in self.rules):
            conf = "low"

        denied = [f for f in self.facts if f["negated"] and f["category"] == "red_flag" and not f.get("excluded")]
        return {
            "patient": self.identity,
            "referrer": self.p["fax"].get("from"),
            "fax_datetime": self.p["fax"].get("datetime"),
            "referrer_priority": rp,
            "urgency": overall,
            "override": override,
            "routes": routes,
            "next_step": {"action": action[0], "title": action[1], "detail": action[2]},
            "clinician_review": bool(self.review_reasons) or "ED" in self.routes,
            "review_reasons": sorted(set(self.review_reasons)),
            "confidence": conf,
            "rules_fired": self.rules,
            "flags": sorted(self.flags, key=lambda f: {"high": 0, "medium": 1, "low": 2}[f["severity"]]),
            "explicitly_absent": [f["id"] for f in denied],
        }


def decide(packet: Dict, facts: List[Dict]) -> Dict:
    return Decision(packet, facts).run()
