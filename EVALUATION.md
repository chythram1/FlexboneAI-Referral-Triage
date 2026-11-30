# How I evaluated the tool

My first round of testing was circular, because I read the six sample packets, wrote down where I thought each patient should go, wrote rules, and then tested the rules against my own answers. That shows the tool does what I meant it to do, but not that what I meant is clinically right or that it works on text I didn't write. To fix that, I added three checks that each compare the tool against something outside my own judgment: published clinical guidelines, a public set of clinical sentences annotated for negation, and a public set of real transcribed clinical notes labeled by specialty.

There is no public dataset of faxed referral packets with triage labels, since real packets contain patient information. MIMIC-IV-ED has emergency triage acuity labels, but it requires PhysioNet credentialing, and its data use agreement doesn't allow sending notes to an outside model or publishing them, so I left it as a next step.

Everything below comes from one command, and every number is copied from `eval/results.json`:

```bash
.venv/bin/python eval/run_eval.py      # downloads the datasets to eval/data/ on first run
.venv/bin/python -m pytest -q          # the packet tests and the guideline vignettes
```

## 1. The sample packets

The tool matches my hand-reviewed answer on all 8 packets (the 6 samples and the 2 I generated in a different layout) for destinations, urgency, and next step. I'm listing this first because it is the weakest evidence, since I wrote both the answers and the rules.

## 2. Guideline vignettes

`tests/test_guideline_cases.py` has 56 short clinical scenarios built from the criteria in the guidelines listed in RUBRIC.md under "Clinical basis for the rules." They run through the same parser, extractor, and rules as a faxed packet. They cover both sides of each rule, like a TIA yesterday versus nine days ago, rest chest pain versus exertional chest pain, fainting after palpitations versus a mechanical trip, seropositive synovitis versus osteoarthritis, and advice like "call 911 if chest pain at rest occurs," which should not count as a symptom. The second round of cases, added to handle unseen packets, covers the new vocabulary, the new red flags (like a hot swollen knee with and without fever, and a head injury with and without a blood thinner), long "denies" lists, "history of" findings, and problems none of the clinics treat.

54 pass. The other 2 are marked as expected failures, because they are places where I found the tool departs from its guideline:

- A TIA three days before the fax goes to urgent neurology instead of the ED, because the tool uses a 48-hour window while the AHA/ASA statement uses 72 hours and NICE NG128 asks for specialist review within 24 hours of any suspected TIA.
- A positive rheumatoid factor moves a patient away from Red Clinic even without synovitis, while the ACR/EULAR criteria only apply once synovitis is present.

I left both visible instead of changing them quietly, since the TIA window in particular is a clinical decision I think should be made with a clinician.

## 3. Negation on real clinical sentences

The tool has to tell "chest pain at rest" from "denies chest pain at rest," and a mistake there either sends someone to the ED for no reason or hides a red flag. To measure it, I used the annotated sentence set that Wendy Chapman's lab published with NegEx (`rsAnnotations-1-120-random.txt` from github.com/chapmanbe/negex). It has 2,376 sentences from de-identified clinical reports, each with a condition and a human label of negated or affirmed. I ran the tool's `is_negated()` check on each one, and I ran the original NegEx algorithm (the reference Python implementation from the same repository) on the same sentences as a baseline. The condition text couldn't be found in 11 sentences, so 2,365 were scored.

| | Precision | Recall | F1 | Specificity |
|---|---|---|---|---|
| This tool, first version | 0.925 | 0.955 | 0.940 | 0.980 |
| This tool, after fixes | 0.946 | 0.963 | 0.955 | 0.986 |
| NegEx reference | 0.951 | 0.912 | 0.931 | 0.988 |

In the first version, the tool found more of the real negations than NegEx (469 versus 448 of 491), but it also called 38 affirmed findings negated where NegEx called 23. For triage, a false negation is the worse mistake, since it can hide a red flag. When I read the false alarms, most came from a line like "COMPLICATIONS: None" sitting right before an unrelated finding in the next field. I made two fixes: a new "HEADING:" now ends a negation, and a ": No" answer only counts when it sits right after the finding in the same field. I also made a negation that opens a list, like "denies fever, chills, nausea, chest pain, or dyspnea on exertion," cover the whole list, since those lists ran past the 7-word window in real notes. After the fixes, false alarms dropped from 38 to 27 and the tool finds 473 of 491 real negations, so it now beats the NegEx reference on F1, though NegEx still has slightly fewer false alarms (23).

The same corpus also labels who the finding belongs to, but only 6 of the 2,376 sentences are about someone other than the patient. The tool's family history check found 2 of those 6 with 1 false alarm, which is too few sentences to say anything. The corpus has no "hypothetical" label, so I couldn't measure the check that skips instructions like "call 911 if" here; the vignettes in section 2 are the only test of it.

## 4. Routing on real clinical notes

To see whether the specialty routing works on notes I didn't write, I used MTSamples, a public collection of about 5,000 transcribed clinical notes labeled by specialty (the Hugging Face mirror `harishnair04/mtsamples`). I kept consult-type notes, meaning notes with a chief complaint, reason for consultation, or history of present illness, and removed operative and procedure notes. I also removed notes listed under specialties that point to different destinations. That left 361 notes.

The expected answer is Blue for Cardiovascular / Pulmonary, Red for Orthopedic, and Green for Neurology. For 12 specialties none of the clinics offer, like dermatology, gastroenterology, urology, and psychiatry, the expected answer is that the tool doesn't send the patient to any clinic.

Because I planned to fix whatever this turned up, I split the notes in half by a hash of the text before looking at anything. I only read errors from the development half, and I'm reporting the untouched test half as the honest number.

| Test half | First version | After round 1 | After round 2 |
|---|---|---|---|
| Cardiology, orthopedic, and neurology notes sent to the right clinic | 39 of 74 (52.7%) | 44 of 74 (59.5%) | 49 of 74 (66.2%) |
| Other-specialty notes kept out of all three clinics | 79 of 101 (78.2%) | 78 of 101 (77.2%) | 80 of 101 (79.2%) |

The fixes came from reading the development half. Most misses were notes where the problem sat under a heading the tool didn't treat as "what this referral is about," like "Reason for consultation" or "Diagnosis," or under mixed-case headings like "Chief Complaint:". I added those headings and the word "epilepsy" to the seizure vocabulary. On the development half, the same fixes moved the in-scope result from 45 of 81 to 54 of 81.

Round 2 was about handling packets that don't look like the six samples. From the development half, I added the cardiology words that were missing (coronary artery disease, cardiomyopathy, murmur and valve disease, rhythm problems, pericardial disease), neurology words (carpal tunnel, hydrocephalus, brain tumors, myasthenia and others), and spine and sports injury words (sciatica, radiculopathy, spinal stenosis, rotator cuff, ACL and others). Reading the false routes also showed three problems that would hit any unseen packet: long "denies" lists, past history like "history of stroke" or "status post hip fracture" being read as a current problem, and "unable to urinate" from a kidney stone firing the cauda equina rule. I fixed all three, and I also added a keyword list for problems none of the clinics treat, so a packet like a swallowing problem goes back to the referrer even without a model key. On the development half, round 2 moved the in-scope result from 54 to 63 of 81 and the out-of-scope result from 93 to 95 of 105. One caveat on the test half: I first spotted the missing cardiology words in round 1 while reading notes from both halves, so the round 2 test number isn't fully independent of what I've seen.

Across all 361 notes after round 2, orthopedic notes route correctly 37 of 44 times (84.1%), neurology 33 of 41 (80.5%), and cardiovascular / pulmonary 42 of 70 (60.0%). Most of the remaining cardiovascular / pulmonary misses are lung problems, like COPD, pneumonia, lung cancer, and sleep apnea, so not sending them to cardiology is reasonable and the label is the issue.

The tool sent 10 of the 361 notes to the ED, down from 15 before round 2, mostly because past history no longer counts as a new event. MTSamples has no urgency labels, so I can't say whether those 10 were right.

## What this evaluation can't show

None of these checks measure the thing that matters most, which is whether the tool's urgency is right on real referral packets. The guideline vignettes test the rules on cases I wrote, the negation set tests one component, and MTSamples tests specialty routing on notes that aren't referrals and have no urgency labels. I also only checked the guidelines against their published summaries, not every full text. The next steps I'd take are to have a clinician adjudicate a sample of real de-identified referrals blind to the tool's answer, which is the only way I know to measure urgency, to evaluate the red-flag rules against MIMIC-IV-ED acuity once credentialed, and to have a clinician check the new red flag rules and the sources marked [confirm] in RUBRIC.md.

Overall, I think the outside references made the tool better in ways my own tests couldn't. They found a TIA window that is shorter than the guidelines, a rheumatology rule that is broader than its criteria, real vocabulary gaps, and false alarms from past history and long "denies" lists that would have hit any unseen packet. I would still want a clinician to own every emergent decision.
