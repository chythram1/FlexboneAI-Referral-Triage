"""Guideline vignettes: short clinical scenarios built from the criteria in published
guidelines, run through the same parser, extractor and rules as a faxed packet.

Each case names the guideline criterion it checks. Cases where the tool knowingly
departs from a guideline are marked xfail(strict=True) with the reason, so the
departure is documented and the test starts failing loudly if the rule changes.
Full citations are in RUBRIC.md under "Clinical basis".
"""
from __future__ import annotations

import pytest

from triage.decide import decide
from triage.extract_rules import extract
from triage.pdf_reader import packet_from_text

FAX = "2026-11-09 10:00"
# Lab rows are column-aligned, like the lab pages in the sample packets.
LAB_HEADER = "LABORATORY REPORT\nRESULTS\nTest    Result    Units    Reference range    Flag\n"


def triage(*pages, priority=None):
    """pages: (page_type, date, text). Returns the decision dict."""
    packet = packet_from_text([t for _, _, t in pages], dates=[d for _, d, _ in pages],
                              page_types=[ty for ty, _, _ in pages], fax_datetime=FAX)
    packet["fax"]["priority"] = priority
    return decide(packet, extract(packet))


def routes(d):
    return {r["dest"]: r["urgency"] for r in d["routes"]}


def visit(date, reason, hpi="", assessment=""):
    text = f"OFFICE VISIT NOTE\nREASON FOR VISIT\n{reason}\n"
    if hpi:
        text += f"HISTORY OF PRESENT ILLNESS\n{hpi}\n"
    if assessment:
        text += f"ASSESSMENT\n{assessment}\n"
    return ("visit_note", date, text)


# ---------------------------------------------------------------- chest pain
# 2021 AHA/ACC chest pain guideline: acute chest pain, especially at rest, goes to the ED by EMS.

def test_rest_chest_pain_goes_to_ed():
    d = triage(("phone_note", "2026-11-08", "TELEPHONE ENCOUNTER\nREASON FOR CALL\nPatient reports chest pressure at rest "
                "lasting 30 minutes last night with sweating and nausea."))
    assert routes(d).get("ED") == "emergent"
    assert d["next_step"]["action"] == "call_now"


def test_exertional_chest_pain_is_urgent_cardiology_not_ed():
    d = triage(visit("2026-11-05", "Chest pressure when climbing stairs for three weeks.",
                     "Pressure resolves within two minutes of rest. Denies chest pain at rest."))
    assert "ED" not in routes(d)
    assert routes(d).get("Blue") == "urgent"


def test_denied_rest_pain_is_recorded_as_absent():
    d = triage(visit("2026-11-05", "Palpitations.", "She denies chest pain at rest and denies fainting."))
    assert "ED" not in routes(d)
    assert d["explicitly_absent"], "denied red flags should be listed as explicitly absent"


def test_advice_is_not_a_symptom():
    d = triage(visit("2026-11-05", "Knee osteoarthritis.", "", "Call 911 if chest pain at rest occurs."))
    assert "ED" not in routes(d)


def test_newest_page_wins_over_the_letter():
    letter = ("referral_letter", "2026-11-01", "REFERRAL LETTER\nDear Dr. Lee,\nREASON FOR REFERRAL\n"
              "Stable exertional chest pressure for evaluation.\nSincerely, Dr. Park")
    phone = ("phone_note", "2026-11-08", "TELEPHONE ENCOUNTER\nREASON FOR CALL\nChest pressure at rest for 30 minutes with sweating.")
    d = triage(letter, phone, priority="routine")
    assert routes(d).get("ED") == "emergent"
    assert d["override"], "the tool should say it raised the referrer's priority"
    assert any(f["type"] == "stale" and f["rubric_item"] == 4 for f in d["flags"])


# ---------------------------------------------------------------- TIA / stroke
# AHA/ASA 2023 ED statement: TIA symptoms need emergency evaluation even when resolved.
# NICE NG128: specialist assessment within 24 hours of a suspected TIA.

def test_tia_yesterday_goes_to_ed():
    d = triage(visit("2026-11-08", "Arm weakness.", "Sudden left arm weakness and slurred speech yesterday, resolved after 15 minutes."))
    assert routes(d).get("ED") == "emergent"
    assert routes(d).get("Green") == "urgent"


def test_tia_nine_days_ago_is_urgent_neurology():
    d = triage(visit("2026-11-08", "Arm weakness.", "Sudden left arm weakness on 10/31 that resolved after 10 minutes."))
    assert "ED" not in routes(d)
    assert routes(d).get("Green") == "urgent"


@pytest.mark.xfail(strict=True, reason="Known departure: ED-TIA uses a 48-hour window. AHA/ASA 2009 calls admission "
                                       "reasonable within 72 hours and NICE NG128 wants specialist review within 24 hours "
                                       "of any suspected TIA, so a TIA 3 days ago arguably still belongs in the ED.")
def test_tia_three_days_ago_goes_to_ed_per_guideline():
    d = triage(visit("2026-11-08", "Speech change.", "Sudden slurred speech 3 days ago that resolved after 20 minutes."))
    assert routes(d).get("ED") == "emergent"


def test_family_history_of_stroke_is_not_a_neuro_referral():
    d = triage(visit("2026-11-05", "Knee osteoarthritis.", "Her father had a stroke at 70."))
    assert "Green" not in routes(d)


# ---------------------------------------------------------------- syncope
# 2018 ESC and 2017 ACC/AHA/HRS: syncope during exertion or lying down, or preceded by
# palpitations, abnormal ECG, structural heart disease and family history of sudden death are high risk.

def test_syncope_with_palpitations_two_days_ago_goes_to_ed():
    d = triage(visit("2026-11-08", "Fainting.", "He fainted two days ago while seated, preceded by palpitations."))
    assert routes(d).get("ED") == "emergent"


def test_exertional_syncope_is_high_risk():
    d = triage(visit("2026-11-08", "Fainting.", "She fainted yesterday during exertion while jogging."))
    assert routes(d).get("ED") == "emergent"


def test_old_high_risk_syncope_is_urgent_with_review():
    d = triage(visit("2026-11-08", "Fainting.", "He fainted on 10/20 while seated, preceded by palpitations. No episodes since."))
    assert routes(d).get("Blue") == "urgent"
    assert d["next_step"]["action"] == "review"


def test_mechanical_fall_is_not_syncope():
    d = triage(visit("2026-11-08", "Wrist pain after a fall.", "He tripped over a curb and fell. No loss of consciousness, no dizziness."))
    assert "Blue" not in routes(d) and "ED" not in routes(d)


# ---------------------------------------------------------------- bradycardia
# 2018 ACC/AHA/HRS bradycardia guideline: symptomatic bradycardia needs prompt evaluation
# and a search for reversible causes such as rate-lowering drugs.

def test_symptomatic_bradycardia_after_dose_change_is_urgent():
    med = ("visit_note", "2026-10-16", "OFFICE VISIT NOTE\nPLAN\nIncrease metoprolol succinate from 50 mg to 100 mg once daily.")
    nurse = ("nurse_note", "2026-11-06", "NURSE VISIT NOTE\nREASON FOR VISIT\nNear-fainting episodes this week.\n"
             "VITALS\nHR 46, sinus bradycardia. BP 100/60.")
    d = triage(med, nurse)
    assert routes(d).get("Blue") == "urgent"
    assert any("Metoprolol" in n for r in d["routes"] for n in r["notes"]), "should point at the recent dose change"


def test_bradycardia_with_syncope_goes_to_ed():
    d = triage(visit("2026-11-08", "Fainting.", "He passed out yesterday. Heart rate 36, sinus bradycardia on ECG."))
    assert routes(d).get("ED") == "emergent"


# ---------------------------------------------------------------- headache
# ACEP 2019 acute headache policy: thunderclap (instantly peaking) headache needs ED workup for SAH.

def test_thunderclap_headache_goes_to_ed():
    d = triage(visit("2026-11-08", "Headache.", "Sudden severe headache yesterday, the worst headache of her life, peaking within a minute."))
    assert routes(d).get("ED") == "emergent"


def test_typical_migraine_is_routine_neurology():
    d = triage(visit("2026-11-05", "Migraine with aura, more frequent over six months.", "No thunderclap onset. No weakness."))
    assert routes(d) == {"Green": "routine"}


def test_fever_and_stiff_neck_goes_to_ed():
    # IDSA bacterial meningitis guideline
    d = triage(visit("2026-11-08", "Headache.", "Fever of 39 C since yesterday with neck stiffness."))
    assert routes(d).get("ED") == "emergent"


# ---------------------------------------------------------------- spine and bone
# GIRFT 2023 suspected cauda equina pathway: emergency MRI within 4 hours.

def test_saddle_numbness_goes_to_ed_and_spine():
    d = triage(visit("2026-11-08", "Low back pain.", "New saddle numbness since yesterday and unable to urinate this morning."))
    assert routes(d).get("ED") == "emergent"
    assert "Red" in routes(d)


def test_mechanical_back_pain_is_routine_ortho():
    d = triage(visit("2026-11-05", "Low back pain for 6 weeks after lifting.", "No numbness, no bladder or bowel change."))
    assert routes(d) == {"Red": "routine"}


def test_suspected_scaphoid_fracture_is_urgent_ortho():
    # NICE NG38 and the BSSH scaphoid standard: suspected scaphoid fracture with normal X-ray needs a definitive plan.
    d = triage(visit("2026-11-07", "Wrist pain after a fall on an outstretched hand.",
                     "Tenderness in the anatomical snuffbox. Wrist X-ray shows no fracture.", "Wrist sprain."))
    assert routes(d).get("Red") == "urgent"


# ---------------------------------------------------------------- inflammatory arthritis
# 2010 ACR/EULAR RA criteria: synovitis plus serology, acute phase reactants and duration.

def test_seropositive_synovitis_goes_back_to_referrer_not_ortho():
    d = triage(visit("2026-11-05", "Joint pain and swelling in both hands.",
                     "Symmetric synovitis of the MCP joints. Morning stiffness lasting 90 minutes."),
               ("lab", "2026-11-03", LAB_HEADER + "Rheumatoid factor    88     IU/mL    < 14    H\nAnti-CCP antibody    210    U/mL    < 20    H"))
    assert "Red" not in routes(d)
    assert "Referrer" in routes(d)


def test_osteoarthritis_stays_with_ortho():
    d = triage(visit("2026-11-05", "Right knee osteoarthritis, failed conservative treatment.", "", "Osteoarthritis of the knee."))
    assert routes(d) == {"Red": "routine"}


@pytest.mark.xfail(strict=True, reason="Known departure: RHEUM rules fire on positive serology alone. ACR/EULAR 2010 "
                                       "classification needs synovitis first, so an incidental positive RF in a mechanical "
                                       "knee injury should not move the patient away from Red Clinic.")
def test_incidental_rf_with_mechanical_injury_stays_ortho():
    d = triage(visit("2026-11-05", "Knee pain after a twisting injury playing soccer.", "Swelling of the right knee after the injury."),
               ("lab", "2026-11-03", LAB_HEADER + "Rheumatoid factor    30     IU/mL    < 14    H"))
    assert "Red" in routes(d) and "Referrer" not in routes(d)


# ---------------------------------------------------------------- safety and scope

def test_contrast_reaction_outside_allergy_list_is_flagged():
    # ACR Manual on Contrast Media: a prior allergic-like reaction to the same contrast class is the strongest risk factor.
    meds = ("med_list", "2026-11-01", "MEDICATION LIST\nMEDICATIONS\nSumatriptan 50 mg as needed\nALLERGIES\nPenicillin (rash)")
    note = ("imaging", "2019-03-02", "MRI BRAIN WITH CONTRAST\nTECHNOLOGIST NOTE\nPatient developed hives after gadolinium injection.")
    letter = ("referral_letter", "2026-11-05", "REFERRAL LETTER\nDear Dr. Lee,\nREASON FOR REFERRAL\nWorsening migraine. "
              "Please obtain MRI brain with contrast.\nSincerely, Dr. Park")
    d = triage(meds, note, letter)
    assert any(f["type"] == "conflict" and f["severity"] == "high" for f in d["flags"])


def test_out_of_scope_problem_goes_back_to_the_referrer():
    d = triage(visit("2026-11-05", "Itchy rash on both forearms for a month.", "", "Contact dermatitis."))
    assert not {"Blue", "Red", "Green", "ED"} & set(routes(d))
    assert "Referrer" in routes(d)
    assert d["next_step"]["action"] == "return"


def test_unrecognized_problem_is_held_for_a_person():
    d = triage(visit("2026-11-05", "Feeling tired for a few months.", "", "Fatigue, cause unclear."))
    assert not routes(d)
    assert d["next_step"]["action"] == "hold"


def test_referrer_urgent_is_a_floor():
    d = triage(visit("2026-11-05", "Knee osteoarthritis.", "", "Osteoarthritis of the knee."), priority="urgent")
    assert routes(d).get("Red") == "urgent"


# ---------------------------------------------------------------- added for unseen packets
# Vocabulary gaps found in the MTSamples development half (EVALUATION.md) and common wording
# the six samples never used. Each new red flag cites the guideline in decide.RULE_SOURCES.

@pytest.mark.parametrize("reason,dest", [
    ("Coronary artery disease, here for follow-up after stent.", "Blue"),
    ("New heart murmur on exam.", "Blue"),
    ("Cardiomyopathy with ejection fraction of 30%.", "Blue"),
    ("Supraventricular tachycardia episodes.", "Blue"),
    ("Numbness and tingling in the right hand, likely carpal tunnel syndrome.", "Green"),
    ("Normal pressure hydrocephalus with gait disturbance.", "Green"),
    ("Chronic low back pain with right sciatica.", "Red"),
    ("Lumbar spinal stenosis.", "Red"),
    ("Right rotator cuff tear.", "Red"),
])
def test_new_vocabulary_routes_to_the_right_clinic(reason, dest):
    d = triage(visit("2026-11-05", reason))
    assert dest in routes(d), reason


def test_long_denial_list_negates_every_item():
    d = triage(visit("2026-11-05", "Diabetes follow-up.", "She denies fever, chills, nausea, vomiting, abdominal pain, "
                     "chest pain, shortness of breath, or dyspnea on exertion."))
    assert not {"Blue", "ED"} & set(routes(d))


def test_denial_list_stops_at_a_new_positive():
    d = triage(visit("2026-11-05", "Follow-up.", "He denies fever, chills, or cough, but reports chest pressure at rest last night."))
    assert routes(d).get("ED") == "emergent"


def test_heading_with_none_does_not_negate_the_next_field():
    d = triage(visit("2026-11-05", "Follow-up.", "COMPLICATIONS: None. ASSESSMENT: Chest pressure at rest with sweating."))
    assert routes(d).get("ED") == "emergent"


def test_history_of_stroke_is_not_a_new_deficit():
    d = triage(visit("2026-11-08", "Urinary urgency.", "This is a 55-year-old woman with a history of stroke.",
                     "Overactive bladder in a patient with history of stroke."))
    assert not {"ED", "Green"} & set(routes(d))


def test_old_fracture_is_not_a_suspected_fracture():
    d = triage(visit("2026-11-05", "Rash on the shins.", "She had a tibia fracture several years ago, now healed."))
    assert "Red" not in routes(d)


def test_named_rheumatoid_arthritis_goes_back_for_rheumatology():
    # 2010 ACR/EULAR: rheumatoid arthritis is managed by rheumatology, not orthopedics.
    d = triage(visit("2026-11-05", "Joint pain in both hands.", "", "Rheumatoid arthritis."))
    assert "Red" not in routes(d)
    assert "Referrer" in routes(d)


def test_gi_problem_goes_back_to_the_referrer():
    d = triage(visit("2026-11-05", "Difficulty swallowing solid food and weight loss.", "", "Progressive dysphagia."))
    assert set(routes(d)) == {"Referrer"}


def test_out_of_scope_does_not_override_a_clinic():
    d = triage(visit("2026-11-05", "Chest pressure on the stairs. Also has acid reflux.", "", "Exertional chest pressure."))
    assert "Blue" in routes(d) and "Referrer" not in routes(d)


# GIRFT suspected CES pathway: bladder change counts with back pain or sciatica; saddle numbness counts alone.
def test_urinary_retention_with_back_pain_is_cauda_equina():
    d = triage(visit("2026-11-08", "Low back pain with sciatica.", "Since yesterday he is unable to urinate."))
    assert routes(d).get("ED") == "emergent"


def test_urinary_retention_with_flank_pain_is_not_cauda_equina():
    d = triage(visit("2026-11-08", "Left flank pain and unable to urinate.", "", "Possible kidney stone."))
    assert "ED" not in routes(d)


def test_saddle_numbness_alone_is_cauda_equina():
    d = triage(visit("2026-11-08", "Numbness.", "New saddle numbness since this morning."))
    assert routes(d).get("ED") == "emergent"


# BSR/BOA hot swollen joint guideline: a hot swollen joint with fever is septic until proven otherwise.
def test_hot_swollen_knee_with_fever_goes_to_ed():
    d = triage(visit("2026-11-08", "Right knee pain.", "Right knee is hot and swollen since yesterday, with a fever of 101.5."))
    assert routes(d).get("ED") == "emergent"


def test_swollen_knee_without_fever_is_not_ed():
    d = triage(visit("2026-11-08", "Right knee pain.", "Right knee is swollen after a twisting injury. No fever."))
    assert "ED" not in routes(d)


# NICE NG232: anyone on an anticoagulant with a head injury needs a CT head within 8 hours.
def test_head_injury_on_blood_thinner_goes_to_ed():
    meds = ("med_list", "2026-11-01", "MEDICATION LIST\nCURRENT MEDICATIONS\nApixaban 5 mg twice daily")
    d = triage(meds, visit("2026-11-08", "Fall at home.", "Yesterday she slipped and hit her head on the counter. No loss of consciousness."))
    assert routes(d).get("ED") == "emergent"


def test_head_injury_without_blood_thinner_is_not_automatic_ed():
    d = triage(visit("2026-11-08", "Fall at home.", "Yesterday she slipped and hit her head on the counter. No loss of consciousness."))
    assert "ED" not in routes(d)


# 2022 ACC/AHA aortic disease guideline: tearing chest or back pain is a dissection until proven otherwise.
def test_tearing_chest_pain_goes_to_ed():
    d = triage(visit("2026-11-08", "Chest pain.", "Sudden tearing chest pain going through to the back this morning."))
    assert routes(d).get("ED") == "emergent"


# NICE NG217: a first seizure is seen by a specialist within 2 weeks; status epilepticus is an emergency.
def test_first_seizure_is_urgent_neurology():
    d = triage(visit("2026-11-06", "Seizure.", "First-ever generalized seizure at work on Monday, now back to baseline."))
    assert routes(d).get("Green") == "urgent" and "ED" not in routes(d)


def test_status_epilepticus_goes_to_ed():
    d = triage(visit("2026-11-08", "Seizures.", "Last night she had a seizure lasting 10 minutes."))
    assert routes(d).get("ED") == "emergent"


# BOAST compartment syndrome standard: pain out of proportion after an injury is an emergency.
def test_compartment_syndrome_goes_to_ed():
    d = triage(visit("2026-11-08", "Lower leg injury.", "Tibia injury yesterday, now with pain out of proportion and tense calf."))
    assert routes(d).get("ED") == "emergent"
