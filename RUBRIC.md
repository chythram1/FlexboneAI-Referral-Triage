# Referral triage rubric

This is the checklist my tool runs on every referral packet to decide where the patient should go (Blue Clinic for cardiology, Red Clinic for orthopedics, Green Clinic for neurology, the emergency department, or back to the referring provider), how urgently, and what should happen next. I started it from my own annotated notes and rubric notes on the six sample packets (in the README), and then built it out with Claude. Each step says what to check, why, where to look, and what to do when the information is missing, conflicting, or out of date.

## Definitions

- **Emergent:** the patient needs the ED today, so call the patient and the referring office now.
- **Urgent:** a specialist visit within 7 days.
- **Routine:** the standard queue.
- **Next step:** one of schedule, hold for more information, flag for clinician review, return to the referrer, or call now.
- Anything emergent, and any conflict the tool can't resolve, goes to a clinician, since I don't think a triage tool should be the last word on either.

## Rules for every step

- [ ] **Believe the newest page over the referral letter.** Letters are often days old, and things get worse. Marcus's letter describes chest pressure with exertion, but a phone note six days later says it now happens at rest.
- [ ] **Trust signed reports and clinician notes most,** then nurse and phone notes, then the referral letter, then anything the patient filled out. If a less trusted page is newer and describes something worse, still treat it as a red flag.
- [ ] **Don't treat missing as negative.** A red flag only counts as absent if a note says so. If the packet never mentions it, it's unknown.
- [ ] **Resolve conflicts toward the safer reading** and flag them, since I'd rather over-call a patient and have a clinician downgrade it than under-call one and have nobody notice.
- [ ] **Judge "out of date" against the fax date.** Imaging over 12 months old can't rule out something new, and a medication list is out of date if a later note changed a dose.

## 1) Ensure all the pages belong to the patient

- **Check:** the name, date of birth, and MRN on each page match the fax cover sheet.
- **Why:** every other step depends on it, since a fact from another patient's page is wrong no matter how important it looks. Walter's packet has Thomas's ECG on page 11, and reading it as Walter's would add a finding he doesn't have.
- **Look in:** the patient header on every page, the cover sheet, and the face sheet.
- **If it's missing:** keep the page but mark it as unconfirmed.
- **If it conflicts:** leave the page out of the decision and flag it so the team can tell the sender, but still show it so a person can see what was excluded.
- **If it's out of date:** doesn't apply.

## 2) Check the date on every page

- **Check:** when the fax was sent and the date of every document.
- **Why:** time decides which page wins, what's out of date, and how long ago something dangerous happened. Elena's arm weakness was the evening before her visit, and that timing is what makes it a TIA that needs the ED now. Dates also catch problems in the packet, like Elena's lab being dated after the fax was sent.
- **Look in:** the fax cover sheet and header, and the date near the top of each document.
- **If it's missing:** count an undated page for less and flag it. Without a fax date, use the newest document date.
- **If it conflicts:** flag it and keep both dates instead of quietly picking one.
- **If it's out of date:** this step is how every other step gets judged as out of date.

## 3) Find what the referrer is asking for

- **Check:** what the referrer says the problem is and what they want done.
- **Why:** it's the natural starting point for picking a clinic, but I treat it as a starting point and not the answer, because it's often incomplete. Grace's letter just says joint pain and swelling, which sounds like ortho, but her labs point to rheumatoid arthritis.
- **Look in:** the referral letter and the plan in the latest visit note.
- **If it's missing:** use the latest visit note, and if there's nothing, hold for more information.
- **If it conflicts:** the newest note wins and the difference is flagged.
- **If it's out of date:** say when the letter is older than a worse note, like Marcus's.

## 4) Check the current symptoms and whether they're getting worse

- **Check:** what the patient is feeling now, how often, how long, when it last happened, and whether it's getting worse.
- **Why:** I think the direction a symptom is moving matters as much as the symptom. Marcus's chest pressure went from occasional with exertion to 30 minutes at rest, which turns it into an emergency. Priya's migraines got more frequent but stayed the same pattern with a normal exam, so she stays routine.
- **Look in:** visit notes, and often nurse or phone notes that come after the letter.
- **If it's missing:** hold for more information.
- **If it conflicts:** the newest description wins, and if it's worse, flag it.
- **If it's out of date:** show older descriptions but don't use them for urgency.

## 5) Look for red flags that mean the ED

- **Check for:**
  - [ ] Chest pain at rest, or a long episode with sweating
  - [ ] Sudden weakness or slurred speech in the last 48 hours, even if it went away
  - [ ] Fainting with high-risk signs (while seated or exercising, right after palpitations, a family history of sudden death, or an abnormal ECG)
  - [ ] A slow heart rate with fainting
  - [ ] A sudden severe headache
  - [ ] Fever with a stiff neck
  - [ ] Saddle numbness, or new trouble urinating or controlling the bowels with back pain or sciatica
  - [ ] A raised troponin
  - [ ] Tearing chest or back pain
  - [ ] A hot, swollen joint with fever, or a joint called infected
  - [ ] Pain out of proportion after a limb injury
  - [ ] A head injury in someone on a blood thinner
  - [ ] A seizure lasting over 5 minutes, or repeated seizures
- **Why:** this is where a wrong answer can hurt someone, so it's a fixed list the tool checks instead of a judgment call. Two of the six patients need the ED, and neither referrer marked them emergent. Thomas is the judgment call: his fainting has several high-risk signs, but it was 10 days before the fax with nothing since, so the tool places him as urgent cardiology and flags him for a clinician.
- **Look in:** every page, which is why it's risky. In the samples it was in a phone note, a nurse note, and a visit note, and never the letter.
- **If it's missing:** treat it as unknown, not absent.
- **If it conflicts:** the more concerning page wins and the patient goes to clinician review.
- **If it's out of date:** each red flag has its own time window, and the tool shows how many days passed before the fax.

## 6) Check the vitals, exam, labs, ECGs and imaging

- **Check:** vitals, exam findings, ECGs, abnormal labs, and the conclusion of imaging reports, with their dates.
- **Why:** these often tell the story the referrer didn't. Walter's referral is about his knee, but his nurse note shows a heart rate of 48 with near-fainting, which sends him to cardiology first. I use the radiologist's conclusion instead of the full report, since that's where Thomas's X-ray warns a scaphoid fracture might not show at first.
- **Look in:** lab, ECG, and imaging reports, and the exam in visit notes.
- **If it's missing:** flag a missing key test, like an ECG for someone who fainted.
- **If it conflicts:** the newer result wins, and both are shown.
- **If it's out of date:** old normal results can't rule out something new, so Priya's 2019 MRI and Elena's 2024 MRI aren't used as reassurance.

## 7) Match the likely diagnosis to the right clinic

- **Check:** the most likely diagnosis, and whether it belongs to Blue, Red, Green, or none of them.
- **Why:** nothing in a packet says which clinic to send the patient to, so I think this is the core of the job. The body part doesn't decide the specialty. Grace has joint pain, but her labs, long morning stiffness, and family history point to rheumatoid arthritis, so she goes back to the referrer recommending rheumatology soon, since none of the clinics offer it.
- **Look in:** the assessment in visit notes, plus the labs and imaging behind it.
- **If none of the clinics fit:** send it back to the referrer naming the specialty it needs. The tool recognizes common problems the clinics don't treat (stomach and swallowing, skin, kidney and bladder, lungs, ear nose and throat, hormones, mental health, gynecology, cancer, eyes, and rheumatology), but only in the part of the note that says what the visit is about, and only when no clinic rule fired, so a passing mention of reflux never pulls a cardiology patient away from Blue Clinic.
- **If it's missing:** hold for clinician review instead of guessing a clinic.
- **If it conflicts:** the findings win over the referrer's framing, and the difference is flagged.
- **If it's out of date:** don't use problems that already resolved, like Grace's old ankle sprain, or anything written as "history of", "prior" or "status post".

## 8) Look for a second problem that needs its own clinic

- **Check:** any other current problem that needs its own destination.
- **Why:** a patient can need more than one clinic. Thomas was referred for fainting, but he also fell on his hand and might have a hidden scaphoid fracture, so he needs Red Clinic too. Walter is the reverse, with a routine knee referral and an urgent heart problem behind it. The tool also checks that a second problem is really separate, and Thomas's fall had no dizziness, so it isn't counted as a second faint.
- **Look in:** usually later pages, like a walk-in visit or nurse note.
- **If it's missing:** nothing to flag, since most patients have one problem.
- **If it conflicts:** if the second problem might be part of the first, send it to clinician review.
- **If it's out of date:** don't route resolved problems, like Marcus's 2019 knee surgery.

## 9) Check medications and allergies for safety issues

- **Check:** blood thinners, heart rate drugs, recent dose changes, and allergies, including ones only written in a note.
- **Why:** medications rarely change the clinic, but they change what's safe and sometimes explain the problem. Walter's metoprolol was doubled three weeks before his slow heart rate, and he's on a blood thinner that matters for knee surgery. Priya had hives after MRI contrast in 2019, but it's only in an old imaging note and not on her allergy list, while her referrer wants an MRI with contrast.
- **Look in:** the medication and allergy list, visit note plans, and notes on imaging reports.
- **If it's missing:** flag it, but don't hold the referral for it.
- **If it conflicts:** flag a reaction that's missing from the allergy list so whoever orders the next test sees it.
- **If it's out of date:** flag a med list that's older than a dose change and use the newer dose, like Walter's.

## 10) Note risk factors that raise concern

- **Check:** background that changes how worried to be, like age, heart risk factors, smoking, family history, and estrogen birth control.
- **Why:** these don't route anyone on their own, but they decide how seriously to take a borderline symptom. Thomas's father dying suddenly at 54 makes his fainting high risk, and Elena's estrogen pill adds to her stroke risk.
- **Look in:** the problem list, family and social history, and medication list.
- **If it's missing:** don't flag it, since it would add noise without changing the decision.
- **If it conflicts:** use the more concerning version.
- **If it's out of date:** family history doesn't go out of date, but an old patient questionnaire, like Elena's from 2024, does.

## 11) Compare the referrer's priority with what the packet shows

- **Check:** the urgent or routine box on the cover sheet and the priority line in the letter.
- **Why:** the brief says it's one input and not the answer. Four of the six referrals are marked routine, and two of those patients need the ED or urgent care. The tool can raise urgency above it and shows why, but it never lowers an urgent without a clinician.
- **Look in:** the cover sheet and the end of the letter.
- **If it's missing:** set urgency from the clinical steps alone.
- **If it conflicts:** use the higher of the two and flag the mismatch.
- **If it's out of date:** say so if the priority was set before a later page got worse.

## 12) Make sure the office has what it needs to schedule

- **Check:** the insurance member ID, the patient's phone, and the referring office's contact info.
- **Why:** it doesn't change where the patient goes, but the team can't schedule or make an urgent call without it. Priya's member ID doesn't match between two pages, which can get a claim denied or delay a visit.
- **Look in:** the cover sheet, the letter, and the insurance face sheet.
- **If it's missing:** flag it so the team can call for it.
- **If it conflicts:** flag it as "verify with the referring office," and never let it delay an urgent or emergent decision.
- **If it's out of date:** note it, but don't let it affect routing.

## Clinical basis for the rules

I tied every rule to a published guideline so the thresholds come from somewhere other than my reading of six packets, and the tool shows the source next to each rule. I checked each source against its published summary, not every full text, so a clinician should confirm the details before this is used on real patients. The rows marked [confirm] were added later to handle unseen packets, and I haven't checked those against their sources yet.

| Rule | What it does | Source |
|---|---|---|
| ED-CHEST | Chest pain at rest or a long episode with sweating goes to the ED | 2021 AHA/ACC chest pain guideline |
| CHEST-EXERTIONAL, ED-TROPONIN | Chest pain with exertion is urgent cardiology, and a raised troponin goes to the ED | 2021 AHA/ACC chest pain guideline |
| ED-TIA, NEURO-DEFICIT | Sudden weakness or speech change within 48 hours goes to the ED, and older is urgent neurology | AHA/ASA TIA statements (2009, 2023), NICE NG128 |
| SYNCOPE-HIGH-RISK, SYNCOPE | High-risk fainting within 3 days goes to the ED, and older is urgent cardiology with review | 2017 ACC/AHA/HRS and 2018 ESC syncope guidelines |
| BRADY rules | A slow heart rate with symptoms is urgent or emergent, and the tool points at recent heart rate drug changes | 2018 ACC/AHA/HRS bradycardia guideline |
| ED-HEADACHE | A sudden severe headache goes to the ED | ACEP 2019 acute headache policy |
| ED-CAUDA | Saddle numbness, or not being able to urinate with back pain or sciatica, goes to the ED and Red Clinic | GIRFT cauda equina pathway (2023) |
| ED-MENINGISM | Fever with a stiff neck goes to the ED | IDSA bacterial meningitis guideline (2004) [confirm: I did not re-check this one] |
| FRACTURE-SUSPECTED | Snuffbox tenderness after a fall is urgent Red Clinic even with a clear X-ray | NICE NG38, BSSH scaphoid standard |
| RHEUM rules | Inflammatory arthritis goes back to the referrer for rheumatology instead of Red Clinic | 2010 ACR/EULAR rheumatoid arthritis criteria |
| ED-DISSECTION | Tearing chest or back pain goes to the ED and Blue Clinic | 2022 ACC/AHA aortic disease guideline [confirm] |
| ED-SEPTIC-JOINT | A hot swollen joint with fever, or a joint called infected, goes to the ED and Red Clinic | BSR/BOA hot swollen joint guideline (2006) [confirm] |
| ED-COMPARTMENT | Pain out of proportion after a limb injury goes to the ED and Red Clinic | BOAST compartment syndrome standard [confirm] |
| ED-HEAD-INJURY | A head injury in someone on a blood thinner goes to the ED for a CT scan | NICE NG232 head injury (2023) [confirm] |
| ED-STATUS-EPILEPTICUS, SEIZURE-FIRST | A seizure over 5 minutes or repeated seizures go to the ED, and a first seizure is urgent neurology | NICE NG217 epilepsies (2022) [confirm] |
| Contrast reaction flag | A contrast reaction missing from the allergy list must be resolved | ACR Manual on Contrast Media |
| Old imaging, clinic matching | Imaging over 12 months isn't used as reassurance, and the referred problem is matched to a clinic | My own judgment, labeled "Local judgment" on screen |

Checking against these sources found three places where the tool doesn't match, and I kept them visible instead of changing them quietly.

1. **The TIA window.** The tool uses 48 hours, but the AHA/ASA statement uses 72 hours and NICE wants a specialist within 24 hours of any suspected TIA, so a TIA three days ago currently goes to urgent neurology instead of the ED. [Decide whether to move the window to 72 hours.]
2. **Fainting signs.** The tool counts fainting while seated and a family history of sudden death on its own as high risk, which is broader than the ESC list. I kept it because it leans toward review.
3. **Inflammatory arthritis.** The tool moves a patient away from Red Clinic on a positive RF or anti-CCP alone, but the ACR/EULAR criteria only apply once joint swelling is present, so an incidental positive RF in a knee injury could be misrouted.

## What I left out, and why

I left out anything that doesn't change where the patient goes, how fast, or what's safe to do next, like immunization records, most social history, old problems that already resolved, addresses, emergency contacts, the confidentiality notice, normal lab panels, and unrelated care like Priya's dermatology visit. I also didn't make insurance or treatment decisions, since those belong to the specialist and billing team. I think leaving these out makes the tool safer too, since every extra field is one more place it could misread a page and one more line a reviewer has to read past.
