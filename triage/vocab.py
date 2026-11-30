"""The fixed vocabulary of clinical concepts both extractors produce.

The decision rules only ever look at these concept names, so the rules stay
the same whether a fact came from the keyword extractor or from the LLM.
Categories: red_flag, symptom, finding, diagnosis, medication, allergy, risk,
admin, referral. Specialty is where the concept points when it is a current
problem (cardiology = Blue, orthopedics = Red, neurology = Green).
"""

CHEST = (r"chest (?:pain|pressure|tightness|discomfort)|tightness in (?:his|her|the|their) chest|"
         r"\bsubsternal\b|\bangina\b")
DEFICIT = (r"(?:arm|leg|hand|face|facial|side|sided)\s+(?:weakness|numbness|heaviness)|"
           r"(?:weakness|numbness) (?:of|in) (?:the|his|her) (?:right|left)|slurred speech|"
           r"speech (?:was|became) slurred|speech difficulty|difficulty speaking|\baphasia\b|"
           r"facial droop|loss of vision|vision loss|double vision|focal (?:neurologic )?deficits?|"
           r"could not hold|\bhemipare(?:sis|tic)\b|\bhemiplegi|\bdysarthri|facial (?:weakness|asymmetry)|"
           r"visual field (?:cut|loss|defect)|weakness (?:on|of) one side|one[- ]sided weakness")

CONCEPTS = {
    # ---------------- cardiology ----------------
    "chest_pain": {"label": "Chest pain or pressure", "category": "symptom", "specialty": "cardiology",
                   "patterns": [CHEST]},
    "chest_pain_rest": {"label": "Chest pain at rest", "category": "red_flag", "specialty": "cardiology",
                        "patterns": [r"\bat rest\b|while resting|woke (?:him|her|them) from sleep|during sleep"],
                        "require": [CHEST + r"|\bpressure\b|\bpain\b"]},
    "chest_pain_exertional": {"label": "Chest pain with exertion", "category": "symptom", "specialty": "cardiology",
                              "patterns": [r"exert|uphill|stairs|climbing|hurrying|exercise"],
                              "require": [CHEST + r"|\bpressure\b|tightness"]},
    "acs_associated": {"label": "Sweating with an episode", "category": "red_flag", "specialty": "cardiology",
                       "patterns": [r"\bsweating\b|diaphores|\bclammy\b"]},
    "syncope": {"label": "Fainting (syncope)", "category": "red_flag", "specialty": "cardiology",
                "patterns": [r"\bfainted\b|fainting (?:spell|episode)s?|\bsyncop(?:e|al)\b|passed out|"
                             r"loss of consciousness|lost consciousness|blacked out"],
                "exclude_prefix": r"near"},
    "near_syncope": {"label": "Near-fainting", "category": "symptom", "specialty": "cardiology",
                     "patterns": [r"near[- ]?(?:fainting|syncope)|pre-?syncope|lightheaded|nearly fainted"]},
    "palpitations": {"label": "Palpitations", "category": "symptom", "specialty": "cardiology",
                     "patterns": [r"palpitation|flutter(?:ing)? in (?:his|her|the|their) chest|heart racing|racing heart|pounding"]},
    "syncope_seated": {"label": "Fainted while seated or lying down", "category": "red_flag", "specialty": "cardiology",
                       "patterns": [r"while (?:sitting|seated|lying)|at the (?:kitchen )?table|during exertion|while exercising"],
                       "require": [r"faint|syncop|consciousness"], "record_negated": False},
    "fh_sudden_death": {"label": "Family history of sudden death", "category": "risk", "specialty": "cardiology",
                        "patterns": [r"died suddenly|sudden (?:cardiac )?death|sudden unexplained death"]},
    "fh_premature_cad": {"label": "Family history of early heart attack", "category": "risk",
                         "patterns": [r"(?:father|mother|brother|sister)[^.]{0,30}(?:myocardial infarction|heart attack)"]},
    "ventricular_ectopy": {"label": "Ventricular ectopy (PVCs)", "category": "finding", "specialty": "cardiology",
                           "patterns": [r"premature ventricular|\bPVCs?\b|ventricular tachycardia|\bNSVT\b|ventricular ectopy|ventricular arrhythmia"]},
    "afib": {"label": "Atrial fibrillation", "category": "diagnosis", "specialty": "cardiology",
             "patterns": [r"atrial fibrillation|\bafib\b|\ba-fib\b|atrial flutter"]},
    "heart_failure": {"label": "Heart failure", "category": "diagnosis", "specialty": "cardiology",
                      "patterns": [r"heart failure|reduced ejection fraction|\bHFrEF\b"]},
    "coronary_disease": {"label": "Coronary artery disease", "category": "diagnosis", "specialty": "cardiology",
                         "patterns": [r"coronary artery disease|\bCAD\b|coronary disease|ischemic heart disease|myocardial infarction|"
                                      r"heart attack|\bN?STEMI\b|coronary (?:stent|bypass)|\bCABG\b|aortocoronary|\bPCI\b"]},
    "cardiomyopathy": {"label": "Cardiomyopathy or weak heart muscle", "category": "diagnosis", "specialty": "cardiology",
                       "patterns": [r"cardiomyopathy|low ejection fraction|ejection fraction (?:of )?(?:[1-3]\d|40)\s?%|"
                                    r"left ventricular dysfunction|orthopnea|paroxysmal nocturnal dyspnea"]},
    "valve_disease": {"label": "Heart murmur or valve disease", "category": "diagnosis", "specialty": "cardiology",
                      "patterns": [r"\bmurmur|(?:aortic|mitral|tricuspid|pulmonic) (?:valve|stenosis|regurgitation|insufficiency|prolapse)|"
                                   r"valvular|valve disease|bicuspid aortic|endocarditis"]},
    "arrhythmia": {"label": "Heart rhythm problem", "category": "diagnosis", "specialty": "cardiology",
                   "patterns": [r"arrhythmia|supraventricular tachycardia|\bSVT\b|heart block|\bAV block|sick sinus|"
                                r"Wolff-Parkinson|\bWPW\b|long QT|QT prolongation|prolonged QT|pacemaker|defibrillator"]},
    "pericardial": {"label": "Pericarditis or pericardial effusion", "category": "diagnosis", "specialty": "cardiology",
                    "patterns": [r"pericarditis|pericardial effusion|myocarditis|tamponade"]},
    "aortic_dissection": {"label": "Possible aortic dissection", "category": "red_flag", "specialty": "cardiology",
                          "patterns": [r"aortic dissection|tearing (?:chest |back )?pain|ripping (?:chest |back )?pain"]},
    "bradycardia": {"label": "Slow heart rate", "category": "finding", "specialty": "cardiology",
                    "patterns": [r"\bbradycardia\b"]},
    "tachycardia": {"label": "Fast heart rate", "category": "finding", "specialty": "cardiology", "custom": True},
    "hypotension": {"label": "Low blood pressure", "category": "finding", "custom": True},
    "severe_hypertension": {"label": "Very high blood pressure", "category": "red_flag", "custom": True},
    "prolonged_episode": {"label": "Prolonged episode", "category": "finding", "custom": True},
    "ecg_abnormal": {"label": "Abnormal ECG", "category": "finding", "specialty": "cardiology", "custom": True},
    "ecg_normal": {"label": "Normal ECG", "category": "finding", "custom": True},
    "troponin_elevated": {"label": "Elevated troponin", "category": "red_flag", "specialty": "cardiology", "custom": True},

    # ---------------- neurology ----------------
    "neuro_deficit": {"label": "Focal weakness, numbness or speech change", "category": "red_flag",
                      "specialty": "neurology", "patterns": [DEFICIT]},
    "stroke_tia": {"label": "Stroke or TIA mentioned", "category": "diagnosis", "specialty": "neurology",
                   "patterns": [r"\bTIA\b|transient ischemic|\bstroke\b"]},
    "thunderclap": {"label": "Thunderclap or worst-ever headache", "category": "red_flag", "specialty": "neurology",
                    "patterns": [r"thunderclap|worst headache|sudden,? severe headache|sudden[- ]onset headache"]},
    "neck_stiffness": {"label": "Neck stiffness", "category": "red_flag", "specialty": "neurology",
                       "patterns": [r"neck stiffness|stiff neck|nuchal rigidity|meningism"]},
    "fever": {"label": "Fever", "category": "symptom", "patterns": [r"\bfever\b|\bfebrile\b"]},
    "seizure": {"label": "Seizure", "category": "symptom", "specialty": "neurology",
                "patterns": [r"\bseizure|convulsion|epilep"]},
    "first_seizure": {"label": "First seizure", "category": "symptom", "specialty": "neurology",
                      "patterns": [r"first(?:[- ]ever|[- ]time)? (?:generalized )?seizure|new[- ]onset seizure|seizure for the first time"]},
    "status_epilepticus": {"label": "Prolonged or repeated seizures", "category": "red_flag", "specialty": "neurology",
                           "patterns": [r"status epilepticus|seizures? (?:lasting|that lasted|for) (?:more than |over )?(?:[5-9]|\d\d) minutes|"
                                        r"(?:cluster of|back-to-back|repeated) seizures"]},
    "head_injury": {"label": "Head injury", "category": "symptom",
                    "patterns": [r"head injury|hit (?:his|her|their) head|struck (?:his|her|their) head|head trauma|"
                                 r"(?:hit|struck|bumped) the back of (?:his|her|their) head"]},
    "headache": {"label": "Migraine or headache", "category": "diagnosis", "specialty": "neurology",
                 "patterns": [r"migraine|headache"]},
    "other_neuro": {"label": "Neurologic problem", "category": "diagnosis", "specialty": "neurology",
                    "patterns": [r"neuropathy|\btremor\b|parkinson|memory loss|dementia|multiple sclerosis|vertigo|carpal tunnel|"
                                 r"numbness and tingling|tingling and numbness|paresthesia|hydrocephalus|meningioma|brain tumor|"
                                 r"glioma|brain mass|myasthenia|\bALS\b|amyotrophic|motor neuron disease|bell'?s palsy|"
                                 r"trigeminal neuralgia|restless legs|narcolepsy|\bataxia|gait (?:disturbance|impairment|instability)|"
                                 r"cognitive (?:impairment|decline)|concussion|encephalopathy|tethered cord|dystonia|chorea"]},

    # ---------------- orthopedics ----------------
    "osteoarthritis": {"label": "Osteoarthritis", "category": "diagnosis", "specialty": "orthopedics",
                       "patterns": [r"osteoarthritis|degenerative joint|bone-on-bone|joint space narrowing"]},
    "arthroplasty": {"label": "Joint replacement discussed", "category": "referral", "specialty": "orthopedics",
                     "patterns": [r"arthroplasty|joint replacement|knee replacement|hip replacement|total (?:knee|hip|shoulder)\b|\bTKA\b|\bTHA\b"]},
    "joint_pain": {"label": "Joint or back pain", "category": "symptom", "specialty": "orthopedics",
                   "patterns": [r"(?:knee|hip|shoulder|wrist|ankle|elbow|back|joint|neck) pain|polyarthralgia|"
                                r"\barthralgia|joint (?:pain|swelling)|polyarticular|low(?:er)? back|lumbar pain|buttock (?:and leg )?pain|"
                                r"back injury|back and leg pain"]},
    "spine": {"label": "Spine or nerve root problem", "category": "diagnosis", "specialty": "orthopedics",
              "patterns": [r"radiculopathy|radicular|sciatica|herniated (?:disc|disk|nucleus)|dis[ck] herniation|"
                           r"spinal stenosis|(?:lumbar|cervical) stenosis|spondylo(?:sis|listhesis)|degenerative dis[ck]|"
                           r"nerve root|scoliosis|compression fracture"]},
    "ortho_condition": {"label": "Tendon, ligament or joint condition", "category": "diagnosis", "specialty": "orthopedics",
                        "patterns": [r"rotator cuff|\bACL\b|anterior cruciate|tendini?tis|tendonitis|tendinopathy|bursitis|"
                                     r"plantar fasciitis|frozen shoulder|adhesive capsulitis|trigger finger|de ?quervain|"
                                     r"achilles|epicondylitis|tennis elbow|labral tear|impingement|chondromalacia|"
                                     r"patellofemoral|ganglion cyst"]},
    "septic_joint": {"label": "Possible infected joint", "category": "red_flag", "specialty": "orthopedics",
                     "patterns": [r"septic (?:arthritis|joint)|joint infection|infected (?:joint|knee|hip|prosthesis|replacement)"]},
    "hot_swollen_joint": {"label": "Hot, swollen joint", "category": "finding", "specialty": "orthopedics",
                          "patterns": [r"(?:hot|warm|red),? (?:and )?swollen|swollen,? (?:and )?(?:hot|warm|red)"],
                          "require": [r"knee|hip|ankle|wrist|elbow|shoulder|joint"]},
    "compartment_syndrome": {"label": "Possible compartment syndrome", "category": "red_flag", "specialty": "orthopedics",
                             "patterns": [r"compartment syndrome|pain out of proportion"]},
    "injury": {"label": "Injury (fall, sprain or tear)", "category": "diagnosis", "specialty": "orthopedics",
               "patterns": [r"\bsprain|outstretched hand|\bFOOSH\b|\bfell\b|meniscus tear|ligament tear|tendon rupture|dislocat"]},
    "fracture": {"label": "Fracture or suspected fracture", "category": "red_flag", "specialty": "orthopedics",
                 "patterns": [r"\bfractures?\b"]},
    "scaphoid_concern": {"label": "Possible scaphoid fracture", "category": "red_flag", "specialty": "orthopedics",
                         "patterns": [r"snuffbox|scaphoid"]},
    "cauda_equina": {"label": "Saddle numbness or bladder/bowel change", "category": "red_flag", "specialty": "orthopedics",
                     "patterns": [r"saddle (?:anesthesia|anaesthesia|numbness)|urinary retention|"
                                  r"(?:bladder|bowel) (?:incontinence|dysfunction)|loss of (?:bladder|bowel) control|"
                                  r"cauda equina|unable to urinate|numb(?:ness)? (?:in|around) the (?:groin|buttocks)"]},

    # ---------------- rheumatology (none of the clinics) ----------------
    "synovitis": {"label": "Synovitis / symmetric small-joint swelling", "category": "finding", "specialty": "rheumatology",
                  "patterns": [r"synovitis|symmetric swelling|symmetric polyarthritis"]},
    "rheum_diagnosis": {"label": "Rheumatologic disease named", "category": "diagnosis", "specialty": "rheumatology",
                        "patterns": [r"rheumatoid arthritis|\blupus\b|\bSLE\b|psoriatic arthritis|ankylosing spondylitis|"
                                     r"polymyalgia|\bgout\b|gouty|vasculitis|scleroderma|sj[oö]gren|inflammatory arthritis"]},
    "morning_stiffness": {"label": "Prolonged morning stiffness", "category": "finding", "specialty": "rheumatology", "custom": True},
    "inflammatory_serology": {"label": "Positive RF / anti-CCP", "category": "finding", "specialty": "rheumatology", "custom": True},
    "inflammatory_markers": {"label": "Raised ESR / CRP", "category": "finding", "custom": True},
    "lab_abnormal": {"label": "Abnormal lab", "category": "finding", "custom": True},

    # ---------------- medications, allergies, risk ----------------
    "anticoagulant": {"label": "On a blood thinner", "category": "medication",
                      "patterns": [r"apixaban|rivaroxaban|warfarin|dabigatran|edoxaban|enoxaparin|eliquis|xarelto"],
                      "record_negated": False},
    "med_change": {"label": "Recent medication change", "category": "medication", "custom": True},
    "contrast_reaction": {"label": "Reaction to imaging contrast", "category": "allergy",
                          "patterns": [r"(?:contrast|gadolinium|gadobutrol|iodinated)[^.]{0,120}(?:hives|urticaria|rash|anaphyla|reaction|wheez)",
                                       r"(?:hives|urticaria|anaphyla)[^.]{0,120}(?:contrast|gadolinium)"]},
    "contrast_requested": {"label": "Study with contrast requested", "category": "referral",
                           "patterns": [r"with(?: and without)? contrast"]},
    "estrogen": {"label": "Estrogen-containing contraceptive", "category": "risk",
                 "patterns": [r"combined oral contraceptive|ethinyl estradiol|\bestrogen\b"], "record_negated": False},

    # ---------------- section-level / admin ----------------
    "referral_reason": {"label": "Reason for referral", "category": "referral", "custom": True},
    "referrer_priority_letter": {"label": "Priority in referral letter", "category": "referral", "custom": True},
    "chief_complaint": {"label": "Chief complaint", "category": "referral", "custom": True},
    "assessment": {"label": "Clinician assessment", "category": "finding", "custom": True},
    "imaging_impression": {"label": "Imaging impression", "category": "finding", "custom": True},
    "member_id": {"label": "Insurance member ID", "category": "admin", "custom": True},
    "llm_problem": {"label": "Problem identified by the model", "category": "diagnosis", "custom": True},
    "other_specialty": {"label": "Needs a specialty none of the clinics offer", "category": "diagnosis", "custom": True},
}

# Problems none of the three clinics treat (rubric item 7). Only matched in the sections that say
# what the referral is about, and only used when no clinic rule fired, so a passing mention of
# "reflux" in a cardiology note never pulls the patient away from Blue Clinic.
OUT_OF_SCOPE = {
    "gastroenterology": r"dysphagia|difficulty swallowing|trouble swallowing|food (?:sticking|getting stuck)|\bGERD\b|"
                        r"acid reflux|heartburn|colonoscopy|endoscopy|rectal bleeding|hematochezia|melena|cirrhosis|"
                        r"hepatitis|pancreatitis|crohn|ulcerative colitis|irritable bowel|abdominal pain|diverticulitis",
    "dermatology": r"\brash\b|eczema|psoriasis(?! arthritis)|\bacne\b|melanoma|skin (?:lesion|cancer)|\bmole\b|dermatitis|"
                   r"erythema nodosum|urticaria|hives",
    "urology": r"kidney stone|nephrolithiasis|hematuria|prostat|\bBPH\b|erectile|urinary (?:frequency|urgency|tract infection)|"
               r"overactive bladder|neurogenic bladder|flank pain",
    "pulmonology": r"\bCOPD\b|asthma|pneumonia|sleep apnea|(?:lung|pulmonary) nodule|interstitial lung|pulmonary fibrosis|"
                   r"bronchiectasis|chronic cough",
    "ENT": r"hearing loss|tinnitus|sinusitis|tonsil|hoarseness|nasal (?:polyp|obstruction)",
    "endocrinology": r"diabetes|thyroid|hypothyroid|hyperthyroid|osteoporosis|adrenal|pituitary",
    "psychiatry": r"depression|anxiety|bipolar|schizophreni|\bPTSD\b|panic attack|substance use|alcohol use disorder",
    "gynecology": r"pregnan|pelvic pain|menstrual|menorrhagia|breast (?:mass|lump|calcification)|ovarian|uterine|endometriosis",
    "oncology": r"cancer|carcinoma|lymphoma|leukemia|myeloma|metasta",
    "nephrology": r"chronic kidney disease|\bCKD\b|renal failure|kidney failure|dialysis|proteinuria",
    "ophthalmology": r"cataract|glaucoma|macular degeneration|retinal",
}

RATE_LOWERING_DRUGS = {
    "metoprolol", "atenolol", "carvedilol", "propranolol", "bisoprolol", "nadolol", "sotalol",
    "diltiazem", "verapamil", "digoxin", "amiodarone", "dronedarone",
}

SPECIALTY_DEST = {"cardiology": "Blue", "orthopedics": "Red", "neurology": "Green"}
