"""Evaluate the triage tool against public clinical references.

Run:  .venv/bin/python eval/run_eval.py

1. NegEx / ConText annotated sentences: how well the keyword extractor's negation, family
   history and hypothetical ("call 911 if...") checks agree with human annotation, next to the
   reference NegEx algorithm on the same sentences.
2. MTSamples: whether consult-type notes labeled Cardiology, Orthopedic and Neurology route to
   Blue, Red and Green, and whether notes from specialties none of the clinics offer stay out.
3. The 8 packets in tests/expected.json, end to end.

Writes eval/results.json. Every number in EVALUATION.md comes from that file.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from datasets import DATA, fetch_all  # noqa: E402
from triage.decide import decide  # noqa: E402
from triage.extract_rules import CONDITIONAL, FAMILY_RE, extract, is_negated  # noqa: E402
from triage.pdf_reader import packet_from_text  # noqa: E402
from triage.pipeline import process  # noqa: E402

csv.field_size_limit(10 ** 8)


def prf(tp, fp, fn, tn=None):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    out = {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3), "tp": tp, "fp": fp, "fn": fn}
    if tn is not None:
        out["tn"] = tn
        out["specificity"] = round(tn / (tn + fp), 3) if tn + fp else 0.0
        out["accuracy"] = round((tp + tn) / (tp + fp + fn + tn), 3)
    return out


# ------------------------------------------------------------------ 1. NegEx corpus
def eval_negex() -> dict:
    sys.path.insert(0, str(DATA))
    import negex  # reference implementation, downloaded by datasets.py

    rules = negex.sortRules(open(DATA / "negex_triggers.txt").readlines())
    rows = list(csv.reader(open(DATA / "rsAnnotations-1-120-random.txt", encoding="utf-8", errors="replace"), delimiter="\t"))[1:]

    counts = {"ours": Counter(), "negex": Counter()}
    possible = {"ours": Counter(), "negex": Counter()}
    fam, hyp = Counter(), Counter()
    skipped, used = 0, 0
    misses = []
    for row in rows:
        if len(row) < 6:
            skipped += 1
            continue
        _, cond, sent, neg, temp, exp = (c.strip() for c in row[:6])
        m = re.search(r"\W+".join(map(re.escape, cond.split())), sent, re.I) if cond.split() else None
        if not m:
            skipped += 1
            continue
        used += 1
        ours = is_negated(sent, m.start())
        ref = negex.negTagger(sentence=sent, phrases=[cond], rules=rules, negP=False).getNegationFlag() == "negated"
        gold = neg.lower()
        if gold in ("negated", "affirmed"):
            g = gold == "negated"
            for name, pred in (("ours", ours), ("negex", ref)):
                counts[name][("tp" if pred else "fn") if g else ("fp" if pred else "tn")] += 1
            if ours != g and len(misses) < 400:
                misses.append({"condition": cond, "sentence": sent[:300], "gold": gold, "ours": "negated" if ours else "affirmed"})
        else:
            possible["ours"]["negated" if ours else "affirmed"] += 1
            possible["negex"]["negated" if ref else "affirmed"] += 1

        # Experiencer: our family-history check (used to set context="family")
        pred_other = bool(FAMILY_RE.search(sent) and re.search(r"\b(?:died|history of|had a|with)\b", sent, re.I))
        g_other = exp.lower() in ("other", "family member")
        fam[("tp" if pred_other else "fn") if g_other else ("fp" if pred_other else "tn")] += 1
        # Temporality: this corpus has no "Hypothetical" label (only Recent, Historical,
        # Not particular), so our conditional skip can't be scored here. Count how often it fires.
        hyp["fires"] += bool(CONDITIONAL.search(sent))
        hyp[temp] += 1

    labels = Counter(r[3].strip() for r in rows if len(r) >= 6)
    return {
        "dataset": "chapmanbe/negex rsAnnotations-1-120-random.txt",
        "rows": len(rows), "used": used, "skipped_condition_not_found": skipped,
        "label_counts": dict(labels),
        "negation_ours": prf(**{k: counts["ours"][k] for k in ("tp", "fp", "fn", "tn")}),
        "negation_negex_reference": prf(**{k: counts["negex"][k] for k in ("tp", "fp", "fn", "tn")}),
        "possible_rows": {"ours": dict(possible["ours"]), "negex": dict(possible["negex"])},
        "experiencer_other_ours": prf(**{k: fam[k] for k in ("tp", "fp", "fn", "tn")}),
        "temporality_labels_and_conditional_fires": dict(hyp),
        "experiencer_counts": dict(Counter(r[5].strip() for r in rows if len(r) >= 6)),
        "negation_errors_sample": misses[:40],
    }


# ------------------------------------------------------------------ 2. MTSamples routing
IN_SCOPE = {"Cardiovascular / Pulmonary": "Blue", "Orthopedic": "Red", "Neurology": "Green"}
OUT_OF_SCOPE = {"Dermatology", "Gastroenterology", "Urology", "Ophthalmology", "ENT - Otolaryngology", "Nephrology",
                "Endocrinology", "Rheumatology", "Obstetrics / Gynecology", "Hematology - Oncology",
                "Psychiatry / Psychology", "Allergy / Immunology"}
CONSULT_HEADINGS = re.compile(r"\b(?:CHIEF COMPLAINT|REASON FOR (?:CONSULTATION|CONSULT|REFERRAL|VISIT)|HISTORY OF PRESENT ILLNESS|SUBJECTIVE)\s*:", re.I)
OPERATIVE = re.compile(r"\b(?:PREOPERATIVE DIAGNOSIS|POSTOPERATIVE DIAGNOSIS|PROCEDURE PERFORMED|OPERATIVE PROCEDURE|PROCEDURES?:|"
                       r"DESCRIPTION OF (?:THE )?PROCEDURE|FINDINGS:\s*,?\s*The (?:patient|study))", re.I)
NOTE_DATE, FAX_DT = "2026-11-01", "2026-11-02 09:00"


def load_mtsamples():
    rows = list(csv.DictReader(open(DATA / "mtsamples.csv", encoding="utf-8", errors="replace")))
    labels = defaultdict(set)
    for r in rows:
        t = (r.get("transcription") or "").strip()
        if t:
            labels[t].add(r["medical_specialty"].strip())
    notes, dropped = [], Counter()
    for text, specs in labels.items():
        dests = {IN_SCOPE[s] for s in specs if s in IN_SCOPE}
        out = bool(specs & OUT_OF_SCOPE)
        if not dests and not out:
            continue
        if len(dests) > 1 or (dests and out):
            dropped["labels point to different destinations"] += 1
            continue
        if not CONSULT_HEADINGS.search(text):
            dropped["no chief complaint / reason / HPI section"] += 1
            continue
        if OPERATIVE.search(text):
            dropped["operative or procedure note"] += 1
            continue
        expected = dests.pop() if dests else None
        spec = next(s for s in sorted(specs) if s in IN_SCOPE or s in OUT_OF_SCOPE)
        split = "dev" if int(hashlib.sha256(text.encode()).hexdigest(), 16) % 2 == 0 else "test"
        notes.append({"text": text, "specialty": spec, "expected": expected, "split": split})
    return notes, dict(dropped)


def eval_mtsamples() -> dict:
    notes, dropped = load_mtsamples()
    by_spec = defaultdict(Counter)
    by_split = defaultdict(Counter)
    confusion = defaultdict(Counter)
    errors = []
    ed = Counter()
    for i, n in enumerate(notes):
        pk = packet_from_text(n["text"], dates=[NOTE_DATE], page_types=["visit_note"], fax_datetime=FAX_DT, packet_id=f"mt{i}")
        d = decide(pk, extract(pk))
        got = {r["dest"] for r in d["routes"]}
        clinics = got & {"Blue", "Red", "Green"}
        if "ED" in got:
            ed[n["specialty"]] += 1
        key = ",".join(sorted(clinics)) or "none"
        confusion[n["specialty"]][key] += 1
        if n["expected"]:
            if n["expected"] in clinics:
                outcome = "correct_only" if clinics == {n["expected"]} else "correct_plus_other"
            else:
                outcome = "missed" if not clinics else "wrong_clinic"
        else:
            outcome = "correct_none" if not clinics else "wrong_clinic"
        by_spec[n["specialty"]][outcome] += 1
        by_split[n["split"]][(n["expected"] or "out_of_scope") + ":" + outcome] += 1
        if not outcome.startswith("correct"):
            errors.append({"specialty": n["specialty"], "expected": n["expected"] or "no clinic", "got": sorted(got) or ["none"],
                           "split": n["split"], "start": re.sub(r"\s+", " ", n["text"])[:260]})

    def summarize(counter_by_group, groups):
        tot = Counter()
        for g in groups:
            tot.update(counter_by_group[g])
        n = sum(tot.values())
        hit = tot["correct_only"] + tot["correct_plus_other"] + tot["correct_none"]
        return {"n": n, "correct": hit, "accuracy": round(hit / n, 3) if n else None, "detail": dict(tot)}

    per_spec = {s: summarize(by_spec, [s]) for s in sorted(by_spec)}
    in_scope = summarize(by_spec, [s for s in by_spec if s in IN_SCOPE])
    out_scope = summarize(by_spec, [s for s in by_spec if s in OUT_OF_SCOPE])
    return {
        "dataset": "MTSamples via huggingface.co/datasets/harishnair04/mtsamples",
        "notes_used": len(notes), "dropped": dropped,
        "in_scope": in_scope, "out_of_scope": out_scope, "per_specialty": per_spec,
        "confusion": {s: dict(c) for s, c in confusion.items()},
        "ed_routes_by_specialty": dict(ed),
        "split_counts": {k: dict(v) for k, v in by_split.items()},
        "errors_sample": [e for e in errors if e["split"] == "dev"][:60],
        "error_count": len(errors),
    }


# ------------------------------------------------------------------ 3. the 8 packets
def eval_packets() -> dict:
    exp = json.loads((ROOT / "tests/expected.json").read_text())
    out = {}
    for rel, want in exp.items():
        if rel.startswith("_"):
            continue
        d = process(ROOT / rel, use_llm=False, force=True)["decision"]
        got = {r["dest"]: r["urgency"] for r in d["routes"]}
        out[rel] = {"routes_match": got == want["routes"], "urgency_match": d["urgency"] == want["urgency"],
                    "next_step_match": d["next_step"]["action"] == want["next_step"]}
    return {"packets": len(out), "all_match": sum(all(v.values()) for v in out.values()), "detail": out}


def main():
    fetch_all()
    results = {"negex": eval_negex(), "mtsamples": eval_mtsamples(), "packets": eval_packets()}
    (ROOT / "eval" / "results.json").write_text(json.dumps(results, indent=2))

    n = results["negex"]
    print("\nNEGATION (NegEx annotated sentences, Negated vs Affirmed)")
    for name in ("negation_ours", "negation_negex_reference"):
        m = n[name]
        print(f"  {name:28s} precision {m['precision']:.3f}  recall {m['recall']:.3f}  F1 {m['f1']:.3f}  specificity {m['specificity']:.3f}")
    m = n["experiencer_other_ours"]
    print(f"  family/other experiencer     {m['tp']} of {m['tp'] + m['fn']} found, {m['fp']} false alarms "
          f"(only {m['tp'] + m['fn']} such sentences in the corpus)")
    print(f"  temporality labels           {n['temporality_labels_and_conditional_fires']} (no Hypothetical label to score against)")
    print(f"  sentences used {n['used']} of {n['rows']}")

    m = results["mtsamples"]
    print(f"\nROUTING (MTSamples, {m['notes_used']} consult-type notes)")
    print(f"  in scope:     {m['in_scope']['correct']}/{m['in_scope']['n']} = {m['in_scope']['accuracy']}")
    print(f"  out of scope: {m['out_of_scope']['correct']}/{m['out_of_scope']['n']} = {m['out_of_scope']['accuracy']}")
    for s, v in m["per_specialty"].items():
        print(f"  {s:30s} {v['correct']:4d}/{v['n']:<4d} {v['accuracy']}  {v['detail']}")

    p = results["packets"]
    print(f"\nPACKETS: {p['all_match']}/{p['packets']} match the hand-reviewed answer exactly")
    print("\nWrote eval/results.json")


if __name__ == "__main__":
    main()
