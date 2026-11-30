"""Build five made-up referral packets to upload to the tool by hand.

Every patient, clinic, phone number and ID here is fictional. Each packet tests a
different path through the rules, and the expected answer is in README.md.
Run:  .venv/bin/python "sample pdfs/make_sample_pdfs.py"   (needs playwright + Chrome)
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent
CSS = """
body{font-family:Helvetica,Arial,sans-serif;font-size:11pt;margin:0;font-variant-ligatures:none}
.page{page-break-after:always;padding:36px 48px;position:relative;min-height:900px}
.hdr{display:flex;justify-content:space-between;border-bottom:1px solid #999;padding-bottom:6px;margin-bottom:18px}
.fax{font-size:8pt;color:#555;margin-bottom:10px}
h2{font-size:14pt;margin:12px 0}
h3{font-size:10pt;margin:14px 0 4px}
td{border:1px solid #aaa;padding:3px 8px}
"""


def page(fax, clinic, patient, dob, mrn, title, body):
    pt = f"<div style='text-align:right'><b>PATIENT: {patient}</b><br>DOB: {dob}     MRN: {mrn}</div>" if patient else ""
    return f"<div class='page'><div class='fax'>{fax}</div><div class='hdr'><div><b>{clinic}</b></div>{pt}</div><h2>{title}</h2>{body}</div>"


def cover(fax, clinic, doctor, sent, pages, patient, dob, priority):
    boxes = "[X] Urgent [ ] Routine" if priority == "Urgent" else "[ ] Urgent [X] Routine"
    return page(fax, clinic, None, None, None, "FACSIMILE TRANSMISSION", f"""
      <table><tr><td>TO:</td><td>Tri-Clinic Referral Intake</td></tr><tr><td>FROM:</td><td>{doctor}, {clinic}</td></tr>
      <tr><td>DATE:</td><td>{sent}</td></tr><tr><td>PAGES:</td><td>{pages} (including this cover sheet)</td></tr>
      <tr><td>RE:</td><td>Referral: {patient}, DOB {dob}</td></tr><tr><td>PRIORITY:</td><td>{boxes}</td></tr></table>""")


def footer(sent, clinic, phone):
    return lambda n, of: f"{sent}    FROM: {phone}  {clinic.upper()}    TO: (404) 555-0100    P. {n} OF {of}"


def build(name, pages):
    html = f"<html><head><style>{CSS}</style></head><body>{''.join(pages)}</body></html>"
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page()
        pg.set_content(html)
        pg.pdf(path=str(OUT / name), format="Letter")
        b.close()


# 1. Routine "headache" referral, but the visit note describes a thunderclap headache. On warfarin.
S, C, DR = "2026-11-26 14:20", "Maple Grove Family Medicine", "Priyanka Shah, MD"
f = footer(S, C, "(404) 555-0411")
P, D, M = "Sofia Marchetti", "1985-06-14", "7720431"
build("sample_01_sofia_marchetti.pdf", [
    cover(f(1, 5), C, DR, S, 5, P, D, "Routine"),
    page(f(2, 5), C, P, D, M, "REFERRAL LETTER", f"""
      <p>Date: 2026-11-25</p><h3>REASON FOR REFERRAL</h3><p>Headaches. History of migraine, please evaluate and adjust treatment.</p>
      <p>Dear Colleague, Ms. Marchetti is a 41-year-old woman with migraines since college, usually twice a month.
      Please see her at your convenience.</p>
      <h3>PRIORITY REQUESTED BY REFERRER</h3><p>Routine</p><p>Sincerely, {DR}</p>"""),
    page(f(3, 5), C, P, D, M, "MEDICATION AND ALLERGY LIST", """
      <p>List last reconciled: 2026-11-25</p><h3>CURRENT MEDICATIONS</h3>
      <table><tr><td>Medication</td><td>Dose</td></tr><tr><td>Sumatriptan</td><td>50 mg as needed</td></tr>
      <tr><td>Warfarin</td><td>5 mg daily (mechanical heart valve)</td></tr></table>
      <h3>ALLERGIES AND INTOLERANCES</h3><p>No known drug allergies</p>"""),
    page(f(4, 5), C, P, D, M, "OFFICE VISIT NOTE", """
      <table><tr><td>Date of service</td><td>2026-11-25</td></tr></table>
      <h3>CHIEF COMPLAINT</h3><p>Headache.</p>
      <h3>HISTORY OF PRESENT ILLNESS</h3>
      <p>Yesterday while lifting weights at the gym she had a sudden, severe headache at the back of her head that peaked
      within a minute. She says it is the worst headache of her life and nothing like her usual migraines.
      She vomited twice. No weakness. No fever.</p>
      <h3>ASSESSMENT</h3><p>Headache, different from her usual migraine pattern.</p>
      <h3>PLAN</h3><p>Referral placed. Continue sumatriptan as needed.</p>"""),
    page(f(5, 5), "Northside Imaging", P, D, M, "CT HEAD WITHOUT CONTRAST", """
      <table><tr><td>Date of study</td><td>2019-03-02</td></tr></table>
      <h3>IMPRESSION</h3><p>No acute intracranial abnormality.</p>"""),
])

# 2. Routine shoulder referral that also mentions exertional chest tightness. Two clinics.
S, C, DR = "2026-11-24 10:05", "Peachtree Internal Medicine", "Gregory Allen, MD"
f = footer(S, C, "(404) 555-0522")
P, D, M = "James Whitfield", "1960-02-03", "3318820"
build("sample_02_james_whitfield.pdf", [
    cover(f(1, 5), C, DR, S, 5, P, D, "Routine"),
    page(f(2, 5), C, P, D, M, "REFERRAL LETTER", f"""
      <p>Date: 2026-11-21</p><h3>REASON FOR REFERRAL</h3><p>Right shoulder pain. MRI shows a full thickness rotator cuff tear. Please discuss repair.</p>
      <p>Dear Colleague, Mr. Whitfield is a 66-year-old retired electrician with four months of right shoulder pain and weakness lifting his arm overhead.
      Physical therapy has not helped.</p>
      <h3>PRIORITY REQUESTED BY REFERRER</h3><p>Routine</p><p>Sincerely, {DR}</p>"""),
    page(f(3, 5), C, P, D, M, "OFFICE VISIT NOTE", """
      <table><tr><td>Date of service</td><td>2026-11-21</td></tr></table>
      <h3>CHIEF COMPLAINT</h3><p>Right shoulder pain.</p>
      <h3>HISTORY OF PRESENT ILLNESS</h3>
      <p>Right shoulder pain for four months, worse at night. He also mentions chest tightness when climbing the stairs to his apartment
      for the past month, which goes away after a few minutes of rest. Denies chest pain at rest. Denies fainting.</p>
      <h3>FAMILY HISTORY</h3><p>Father had a heart attack at 52.</p>
      <h3>ASSESSMENT</h3><p>Right rotator cuff tear. Exertional chest tightness, possible angina.</p>
      <h3>PLAN</h3><p>Referral to orthopedics. Start aspirin 81 mg daily.</p>"""),
    page(f(4, 5), C, P, D, M, "ECG REPORT", """
      <table><tr><td>Date</td><td>2026-11-21</td></tr></table>
      <h3>INTERPRETATION</h3><p>Normal sinus rhythm, rate 74. No acute ST changes.</p>"""),
    page(f(5, 5), "Northside Imaging", P, D, M, "MRI RIGHT SHOULDER", """
      <table><tr><td>Date of study</td><td>2026-11-10</td></tr></table>
      <h3>IMPRESSION</h3><p>Full thickness tear of the supraspinatus tendon with 1.5 cm retraction.</p>"""),
])

# 3. Ankle injury with a suspected fracture, plus another patient's lab misfiled in the packet.
S, C, DR = "2026-11-25 16:40", "Eastside Urgent Care", "Marcus Bell, PA-C"
f = footer(S, C, "(404) 555-0633")
P, D, M = "Linda Okonkwo", "1997-09-21", "6604117"
build("sample_03_linda_okonkwo.pdf", [
    cover(f(1, 5), C, DR, S, 5, P, D, "Urgent"),
    page(f(2, 5), C, P, D, M, "REFERRAL LETTER", f"""
      <p>Date: 2026-11-25</p><h3>REASON FOR REFERRAL</h3><p>Left ankle injury, suspected fracture of the lateral malleolus.</p>
      <p>Dear Colleague, Ms. Okonkwo rolled her left ankle playing soccer on 2026-11-23 and could not walk on it afterward.
      She is in a splint and on crutches. Please see her this week.</p>
      <h3>PRIORITY REQUESTED BY REFERRER</h3><p>Urgent</p><p>Sincerely, {DR}</p>"""),
    page(f(3, 5), C, P, D, M, "URGENT CARE VISIT NOTE", """
      <table><tr><td>Date of service</td><td>2026-11-25</td></tr></table>
      <h3>HISTORY OF PRESENT ILLNESS</h3>
      <p>Inversion injury of the left ankle two days ago. Unable to bear weight for four steps. No numbness in the foot.</p>
      <h3>EXAMINATION</h3><p>Swelling and bruising over the lateral ankle. Tender at the posterior edge of the lateral malleolus.
      Foot is warm with normal pulses.</p>
      <h3>ASSESSMENT</h3><p>Left ankle injury, suspected fracture of the lateral malleolus.</p>
      <h3>PLAN</h3><p>Posterior splint, crutches, ibuprofen. Orthopedics within one week.</p>"""),
    page(f(4, 5), "Eastside Urgent Care", P, D, M, "X-RAY LEFT ANKLE", """
      <table><tr><td>Date of study</td><td>2026-11-25</td></tr></table>
      <h3>IMPRESSION</h3><p>Soft tissue swelling laterally. Possible nondisplaced fracture of the distal fibula. Recommend follow-up imaging.</p>"""),
    page(f(5, 5), C, "Robert Liang", "1958-01-30", "6609902", "LABORATORY REPORT", """
      <table><tr><td>Collected</td><td>2026-11-20 08:15</td></tr></table>
      <h3>CHEMISTRY</h3><p>Hemoglobin A1c 9.1 % (H)</p>"""),
])

# 4. Trouble swallowing and weight loss. None of the clinics fit, a page is missing, and a lab is dated after the fax.
S, C, DR = "2026-11-24 11:30", "Riverside Family Clinic", "Dana Price, MD"
f = footer(S, C, "(404) 555-0222")
P, D, M = "Henry Castillo", "1968-11-08", "9910455"
build("sample_04_henry_castillo.pdf", [
    cover(f(1, 5), C, DR, S, 5, P, D, "Routine"),
    page(f(2, 5), C, P, D, M, "REFERRAL LETTER", f"""
      <p>Date: 2026-11-20</p><h3>REASON FOR REFERRAL</h3><p>Difficulty swallowing solid food and unintentional weight loss. Please evaluate for endoscopy.</p>
      <p>Dear Colleague, Mr. Castillo is a 58-year-old man with three months of food sticking in his lower throat and a 15 pound weight loss.
      He has had heartburn for years.</p>
      <h3>PRIORITY REQUESTED BY REFERRER</h3><p>Routine</p><p>Sincerely, {DR}</p>"""),
    page(f(3, 5), C, P, D, M, "OFFICE VISIT NOTE", """
      <table><tr><td>Date of service</td><td>2026-11-20</td></tr></table>
      <h3>CHIEF COMPLAINT</h3><p>Trouble swallowing.</p>
      <h3>HISTORY OF PRESENT ILLNESS</h3>
      <p>Solid food feels stuck behind the breastbone for three months, now with bread and meat most days. Liquids go down fine.
      Lost 15 pounds without trying. Long history of heartburn. No vomiting blood. No black stools.</p>
      <h3>ASSESSMENT</h3><p>Progressive dysphagia to solids with weight loss.</p>
      <h3>PLAN</h3><p>Refer for upper endoscopy. Start omeprazole 40 mg daily.</p>"""),
    page(f(5, 5), C, P, D, M, "LABORATORY REPORT", """
      <table><tr><td>Collected</td><td>2026-12-01 08:00</td></tr></table>
      <h3>HEMATOLOGY</h3><p>Hemoglobin 11.2 g/dL (L)</p>"""),
])

# 5. Routine headache referral, then a newer phone note with fever and a stiff neck.
S, C, DR = "2026-11-26 17:15", "Lakeside Medical Group", "Omar Haddad, MD"
f = footer(S, C, "(404) 555-0333")
P, D, M = "Aisha Rahman", "1992-04-27", "5551840"
build("sample_05_aisha_rahman.pdf", [
    cover(f(1, 6), C, DR, S, 6, P, D, "Routine"),
    page(f(2, 6), C, P, D, M, "REFERRAL LETTER", f"""
      <p>Date: 2026-11-19</p><h3>REASON FOR REFERRAL</h3><p>New daily headaches for two weeks. Please evaluate.</p>
      <p>Dear Colleague, Ms. Rahman is a 34-year-old teacher with two weeks of daily headaches across the forehead, worse at the end of the day.
      Exam was normal.</p>
      <h3>PRIORITY REQUESTED BY REFERRER</h3><p>Routine</p><p>Sincerely, {DR}</p>"""),
    page(f(3, 6), C, P, D, M, "MEDICATION AND ALLERGY LIST", """
      <p>List last reconciled: 2026-11-19</p><h3>CURRENT MEDICATIONS</h3>
      <table><tr><td>Medication</td><td>Dose</td></tr><tr><td>Norgestimate and ethinyl estradiol</td><td>1 tablet daily</td></tr>
      <tr><td>Acetaminophen</td><td>500 mg as needed</td></tr></table>
      <h3>ALLERGIES AND INTOLERANCES</h3><p>Sulfa: rash</p>"""),
    page(f(4, 6), C, P, D, M, "OFFICE VISIT NOTE", """
      <table><tr><td>Date of service</td><td>2026-11-19</td></tr></table>
      <h3>CHIEF COMPLAINT</h3><p>Headache.</p>
      <h3>HISTORY OF PRESENT ILLNESS</h3><p>Daily headaches for two weeks, pressure-like, across the forehead. No fever. No neck stiffness. No weakness.</p>
      <h3>ASSESSMENT</h3><p>New daily headache, likely tension type.</p>"""),
    page(f(5, 6), C, P, D, M, "TELEPHONE NOTE", """
      <table><tr><td>Date</td><td>2026-11-26 15:40</td></tr></table>
      <p>Patient called the nurse line. Since last night she has a fever of 102.4 F, a stiff neck, and light hurts her eyes.
      She has vomited three times. Advised to go to the emergency department now. Referral packet sent today.</p>"""),
    page(f(6, 6), "Northside Imaging", P, D, M, "MRI BRAIN", """
      <table><tr><td>Date of study</td><td>2018-07-11</td></tr></table>
      <h3>IMPRESSION</h3><p>Normal MRI of the brain.</p>"""),
])
print("wrote", sorted(p.name for p in OUT.glob("*.pdf")))
