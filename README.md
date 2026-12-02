# Referral Triage Project for Flexbone AI

A local web tool that reads a faxed referral packet (PDF) and decides where the patient should go (Blue Clinic for cardiology, Red Clinic for orthopedics, Green Clinic for neurology, the emergency department, or back to the referring provider), how urgently, and what should happen next, with the packet page behind every fact it used.

## How to run

You need Python 3.9 or newer. From a fresh clone:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

Then open the address it prints, which is `http://localhost:8765` unless that port is busy. The six sample packets are already in `packets/`, so the queue fills in on the first load.

The tool runs with no API key, no internet, and no special hardware. If you add a free Groq key from console.groq.com (copy `.env.example` to `.env` and fill in `GROQ_API_KEY`), it also uses a model on Groq to find facts the keyword matching might miss. Without the key, everything still works, and the sidebar says it is running on keyword matching only.

To run the tests and the evaluation:

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python eval/run_eval.py
```

## Demo video

[[Link to the 90 second to 2 minute video, viewable by anyone with the link]](https://drive.google.com/file/d/1SFN_T09E8AUO_SVJgJ50UiYaZcLDyzDS/view?usp=sharing)

## How I thought through this

Before writing any code, I read all six packets myself and took my own annotated notes on each patient, writing down what stood out, what the referrer asked for, and where I thought the patient should actually go. Once I had those, I used them to write a high-level rubric of what I was checking for across every packet, like the wrong patient's page showing up in someone's file or a referral letter that was older than a worse phone note. I then gave my notes and rubric to Claude to add onto the rubric and build it out into RUBRIC.md and the tool, and I checked the tool's answers against my own notes.

<details>
<summary>My annotated notes</summary>

**Elena:** Right Arm Weakness, could not hold a pan and was slurring her speech for 20 minutes (seems like a sign of a stroke) referral on 11/06, priority says routine, Problem list, routine migraines, no medication

**Marcus:** has hypertension and high cholesterol, with three weeks of exertional chest pressure. Visited in October and the doctor said to continue his medication and call if something more occurs. Visited again 11/01 with more frequent chest pressure, and the note says an urgent referral is needed. Then on 11/08 he called saying the pressure now happens at rest, with a 30-minute episode, sweating and nausea, which is newer than the referral letter. ED now, then Blue.

**Walter:** referred for right knee osteoarthritis, routine, failed PT and injections, looking at a knee replacement. His metoprolol was doubled on 10/16, then on 11/06 he had three near-fainting episodes with a heart rate of 48 and low blood pressure. The med list still shows the old dose, and page 11 is actually Thomas Brennan's ECG, not his. Blue urgent first, Red routine, and hold surgery planning since he's also on a blood thinner.

**Grace:** referred for joint pain and swelling in her hands, wrists and knees, routine, which reads like ortho. But her labs show high RF and anti-CCP, her morning stiffness lasts 90 minutes, and her mom has rheumatoid arthritis, so this looks like RA, not a bone problem. None of the clinics do rheumatology, so send her back to the referrer recommending rheumatology soon.

**Thomas:** palpitations for 6 weeks, and on 10/30 he fainted while sitting at the kitchen table right after an episode. His dad died suddenly at 54, and his ECG shows frequent PVCs, which are all high-risk signs. Referral marked routine. Separately, on 11/07 he fell off a ladder onto his hand with snuffbox tenderness, and the X-ray was clear but the radiologist warns of a hidden scaphoid fracture.

**Priya:** migraines with aura getting worse, from once a week to 2 to 3 times a week over 4 months, routine, and the referrer wants an MRI with contrast. Her 2019 MRI says she got hives after gadolinium, but it's not on her allergy list, and her insurance ID doesn't match between pages.

</details>

<details>
<summary>My rubric notes</summary>

- Check for any inconsistencies, like the wrong patient's page in someone's file (Thomas's ECG in Walter's packet) or out-of-date medications (Walter's med list still shows the old metoprolol dose).
- Base it off actual clinical knowledge and pull from clinical sources and test it against public clinical data
- The newest page wins over the referral letter, since letters are often days old and things get worse
- The referrer's priority is a starting point, not the answer. The tool can raise it but never lower it without a clinician.
- Missing is not the same as negative: if the packet never mentions a red flag, that's unknown, not ruled out
- Look for red flags anywhere in the packet, not just the letter, since they showed up in phone notes, nurse notes and visit notes
- Patient could need more than one clinic, thomas had fainting and a wrist fracture
- Check the dates on everything. Old imaging and questionnaires don't rule out something new, and a lab dated after the fax was sent means a timestamp is wrong
- When unsure, flag it for a clinician instead of guessing
- Every decision should be traceable to something within the PDF
- (Claude added) The body part doesn't decide the specialty. Joint pain with positive RF and anti-CCP is rheumatoid arthritis, not ortho (Grace)
- Watch for safety details hidden outside where they belong, like Priya's contrast reaction missing from her allergy list

</details>

## How it works

Each packet goes through three steps, and the web page shows the result of each one. First, the tool reads the PDF page by page and pulls out the structure, like the patient name and date of birth on each page, what kind of page it is (referral letter, visit note, lab, ECG, imaging), its date, and the fax cover sheet details. Next, it turns sentences into facts, like "chest pain at rest" or "fainted while seated," keeping the page number and exact sentence for each one. Lastly, it runs named rules over those facts to decide the destinations, urgency, next step, and anything it should flag. The code is in `triage/`, and `app.py` serves the web page in `static/`.

## Technology and design decisions

**Reading the PDFs.** I used `pypdf` because the sample packets have real text and it installs with nothing else. I also looked at PyMuPDF and at OCR with Tesseract. Real faxes are often scanned images, so OCR is the first thing I would add, and for now a page with no readable text is flagged instead of skipped.

**Extracting information.** I went with keyword matching as the base, since it is free, works offline, and gives the same answer every time. It also handles the tricky parts, like "denies chest pain" being recorded as absent and "call 911 if chest pain occurs" being skipped since it's advice, not a symptom. A model on Groq runs on top to catch wording the keywords miss, but I didn't want to rely on a model alone, so the tool checks that every quote the model returns actually appears on the page it cites and throws out any that don't. I started with Gemini, but its free tier only allows 20 requests a day, which ran out during testing, so I switched to Groq, which serves open models like Llama for free and fast. I also considered a local model through Ollama, but it was too slow on a laptop for a live demo. Groq retires models often, so instead of hardcoding one, the tool asks Groq which models the key can use and picks the best one (right now `openai/gpt-oss-120b`). The free tier allows about one packet per minute, so when packets arrive together the tool waits the time Groq asks for, up to 75 seconds, before falling back to keywords. I ran all 11 packets through it, and every decision matched the keyword-only result.

**Reaching a decision.** The decision is made by plain rules, never by the model. I think every decision needs to be explainable on a call and testable before it touches a patient, and I don't think a model should be able to talk itself out of an ED referral. Every rule has a name, points back to an item in RUBRIC.md, and is tied to a published guideline. I considered letting an LLM decide with guardrails or using a weighted score, but both are harder to defend line by line.

**Presenting results.** The interface is one web page with no build step. The sidebar is the queue sorted by urgency, and each patient expands into Overview, Flags, Packet pages, Evidence, Notes, and Annotations, where you can highlight a line on the fax and add a note on it. The real fax page stays on the right, and clicking any page number opens it with the quote highlighted. I picked this over Streamlit because I think seeing the actual page next to every fact is what makes a decision checkable for someone who doesn't trust the tool yet. Notes are saved locally in `notes/` and never committed, since they're about patients.

**Checking my work.** I first tested the tool against my own answers for the six packets plus two packets I generated in a different layout, and all eight match. Since those answers were my own, I also checked it against outside references, which are in [EVALUATION.md](EVALUATION.md). Every rule is tied to a published guideline, 56 short guideline cases test both sides of each rule, the negation check is scored on a public set of annotated clinical sentences, and the clinic routing is scored on real transcribed clinical notes. This found places the tool doesn't match the guidelines, like a TIA window of 48 hours where the guidelines use 72, which I left visible instead of changing on my own.

## Rubric

The rubric is in [RUBRIC.md](RUBRIC.md). It started from my rubric notes above and works as a 12-step checklist the tool runs on every packet:

1. Ensure all the pages belong to the patient
2. Check the date on every page
3. Find what the referrer is asking for
4. Check the current symptoms and whether they're getting worse
5. Look for red flags that mean the ED
6. Check the vitals, exam, labs, ECGs and imaging
7. Match the likely diagnosis to the right clinic
8. Look for a second problem that needs its own clinic
9. Check medications and allergies for safety issues
10. Note risk factors that raise concern
11. Compare the referrer's priority with what the packet shows
12. Make sure the office has what it needs to schedule

The rubric also sets rules that apply to everything, like the newest page winning over the referral letter and missing not being the same as negative. Every rule and flag on screen names the rubric item it comes from.

## How the tool decides

Emergency rules run first, like chest pain at rest, sudden weakness or slurred speech in the last 48 hours, high-risk fainting, or a sudden severe headache, and those send the patient to the ED plus a clinic follow-up. Urgent rules come next, like chest pain with exertion or a suspected fracture, which mean a specialist within 7 days. Lastly, the problem the referral is actually about is matched to a clinic at routine urgency. Two rules handle cases where the obvious answer is wrong: inflammatory joint pain goes back to the referrer for rheumatology instead of Red Clinic, and a knee replacement gets its surgery planning put on hold when the heart problem has to come first.

The referrer's priority is a starting point, so the tool can raise it and shows why, but it never lowers it without a clinician. The next step is to call the patient and referrer now for anything emergent, hold for more information when pages are missing, flag for clinician review on judgment calls, return to the referrer when no clinic fits, or schedule.

| Patient | Referrer said | Tool says |
|---|---|---|
| Priya Raman | Routine | Green, routine, with a must-resolve flag that her contrast reaction isn't on her allergy list |
| Marcus Delaney | Urgent | ED now, then Blue, because of the 11/08 call about chest pressure at rest |
| Walter Okafor | Routine | Blue urgent for a slow heart rate after his metoprolol was doubled, and Red routine with surgery planning on hold. Thomas's misfiled ECG is excluded |
| Grace Liu | Routine | Back to the referrer recommending rheumatology, and Red Clinic ruled out |
| Thomas Brennan | Routine | Blue urgent for high-risk fainting (flagged for clinician review), and Red urgent for a possible scaphoid fracture |
| Elena Vasquez | Routine | ED now, then Green, since arm weakness with slurred speech the day before is a TIA |

## Evidence and uncertainty

Every fact shows the exact sentence, the page, the date, and which rule used it, and clicking the page number opens the real fax page with that sentence highlighted. When something is missing, conflicting, or out of date, the tool flags it instead of guessing, as must resolve, check, or note. It catches another patient's pages and leaves them out of the decision, missing pages, documents dated after the fax was sent, old imaging, medication lists older than a dose change, allergies documented outside the allergy list, and referral letters that are older than a worse note. Red flags that a note explicitly denies are listed separately, so a reviewer can tell "the packet says no" apart from "the packet doesn't say."

## Handling new packets

Drop a PDF onto the queue or use "Add packet (PDF)," and it is triaged right away, with no code changes, since nothing in the code refers to a specific patient. The two test packets I generated in a different layout are both triaged correctly. To handle packets that don't look like the samples, I expanded the keywords using real clinical notes from MTSamples, added red flags the samples never had (like an infected joint or a head injury on a blood thinner), and taught it to skip past history like "history of stroke" and whole "denies" lists. When the problem is one none of the clinics treat, like trouble swallowing or a rash, it goes back to the referrer naming the specialty it needs, and when the tool can't tell what the problem is, it holds the packet for a person instead of guessing. Test packets are in `sample pdfs/`.

## Where I invested, and what I skipped

I spent most of my time on the rubric and the decision rules, since that is where a wrong answer can hurt someone, and on making every decision traceable back to a page. I skipped making it a live web app and adding accounts.

## AI tools used

I used Claude Code (Anthropic). After I took my own annotated notes and wrote my rubric notes, I gave them to Claude to add onto the rubric and build it out into RUBRIC.md, and to plan the design, write the code and tests, check the interface with screenshots, and draft this README. I reviewed the clinical reasoning and where each sample patient landed against my own notes.

## What I would not trust this system to decide on its own

I wouldn't trust it to downgrade anyone or to clear a patient as safe, because it only sees what was faxed, and a packet that never mentions a red flag is not the same as a patient who doesn't have one. I also wouldn't let it make the final call on judgment cases like Thomas's fainting, where clinicians could reasonably choose the ED or urgent cardiology, or decide what to do about a medication that might be causing harm. Overall, I think the tool is useful for getting the dangerous referrals to the top of the pile with the evidence attached, but a clinician should own every emergent decision and every judgment call it flags.

## Extra features
I added a notes tab and a annotation tab where you can go in and highlight a part of the packet and add your notes to it! This would be useful if user accounts were added to the tool, but it is also good to help take notes!

