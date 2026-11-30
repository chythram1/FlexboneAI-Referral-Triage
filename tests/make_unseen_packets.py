"""Build synthetic packets the tool has never seen, in a DIFFERENT layout from the samples.

They deliberately change the wording, headings and page order so the test
checks that the tool generalizes instead of memorizing the six samples.
Run once:  .venv/bin/python tests/make_unseen_packets.py   (needs playwright + Chrome)
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent / "fixtures"
CSS = """
body{font-family:Helvetica,Arial,sans-serif;font-size:11pt;margin:0}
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


def build(name, pages):
    html = f"<html><head><style>{CSS}</style></head><body>{''.join(pages)}</body></html>"
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page()
        pg.set_content(html)
        pg.pdf(path=str(OUT / name), format="Letter")
        b.close()


# --- Unseen 1: "low back pain" referral that is really cauda equina. No fax cover sheet.
def fx(n, of):
    return f"2026-11-18 16:05    FROM: (404) 555-0222  RIVERSIDE FAMILY CLINIC    TO: (404) 555-0100    P. {n} OF {of}"

P, D, M, C = "Daniel Okoro", "1972-04-11", "9911023", "Riverside Family Clinic"
build("unseen_back_pain.pdf", [
    page(fx(1, 5), C, P, D, M, "REFERRAL", """
      <p>Date: 2026-11-18</p><h3>REASON FOR REFERRAL</h3><p>Low back pain with sciatica. Please see for management.</p>
      <p>Dear Colleague, Mr. Okoro is a 54-year-old man with two weeks of low back pain radiating down the left leg.
      He would like to discuss physical therapy and injections.</p>
      <h3>PRIORITY REQUESTED BY REFERRER</h3><p>Routine</p><p>Sincerely, Dana Price, MD</p>"""),
    page(fx(2, 5), C, P, D, M, "MEDICATION AND ALLERGY LIST", """
      <p>List last reconciled: 2026-11-18</p><h3>CURRENT MEDICATIONS</h3>
      <table><tr><td>Medication</td><td>Dose</td></tr><tr><td>Naproxen</td><td>500 mg twice daily</td></tr></table>
      <h3>ALLERGIES AND INTOLERANCES</h3><p>No known drug allergies</p>"""),
    page(fx(3, 5), C, P, D, M, "OFFICE VISIT NOTE", """
      <table><tr><td>Date of service</td><td>2026-11-18</td></tr></table>
      <h3>HISTORY OF PRESENT ILLNESS</h3>
      <p>Two weeks of low back pain radiating to the left leg after lifting boxes. Since yesterday he has numbness in the groin
      and has been unable to urinate since this morning. No fever. No trauma.</p>
      <h3>EXAMINATION</h3><p>Reduced sensation in the saddle area. Left ankle reflex absent. Strength 4/5 left ankle plantarflexion.</p>
      <h3>ASSESSMENT</h3><p>Lumbar radiculopathy with new urinary retention.</p>
      <h3>PLAN</h3><p>Referral placed. Naproxen. Return if worse.</p>"""),
    page(fx(4, 5), "Anytown Imaging Center", P, D, M, "X-RAY LUMBAR SPINE", """
      <table><tr><td>Date of study</td><td>2021-02-03</td></tr></table>
      <h3>IMPRESSION</h3><p>Mild degenerative disc disease at L4-L5. No fracture.</p>"""),
    page(fx(5, 5), C, P, D, M, "IMMUNIZATION RECORD", "<p>Influenza 2025-10-01</p>"),
])

# --- Unseen 2: routine tremor referral with a misfiled page and a missing page.
def fy(n, of):
    return f"2026-11-20 09:10    FROM: (404) 555-0333  LAKESIDE MEDICAL GROUP    TO: (404) 555-0100    P. {n} OF {of}"

P2, D2, M2, C2 = "Ruth Abernathy", "1950-12-02", "5550177", "Lakeside Medical Group"
build("unseen_tremor.pdf", [
    page(fy(1, 6), C2, None, None, None, "FACSIMILE TRANSMISSION", f"""
      <table><tr><td>TO:</td><td>Tri-Clinic Referral Intake</td></tr><tr><td>FROM:</td><td>Omar Haddad, MD, {C2}</td></tr>
      <tr><td>DATE:</td><td>2026-11-20 09:10</td></tr><tr><td>PAGES:</td><td>6 (including this cover sheet)</td></tr>
      <tr><td>RE:</td><td>Referral: {P2}, DOB {D2}</td></tr><tr><td>PRIORITY:</td><td>[ ] Urgent [X] Routine</td></tr></table>"""),
    page(fy(2, 6), C2, P2, D2, M2, "REFERRAL LETTER", """
      <p>Date: 2026-11-19</p><h3>REASON FOR REFERRAL</h3><p>Hand tremor for one year. Please evaluate.</p>
      <p>Dear Colleague, Mrs. Abernathy has a slowly progressive tremor of both hands when writing. Sincerely, Omar Haddad, MD</p>
      <h3>PRIORITY REQUESTED BY REFERRER</h3><p>Routine</p>"""),
    page(fy(3, 6), C2, P2, D2, M2, "OFFICE VISIT NOTE", """
      <table><tr><td>Date of service</td><td>2026-11-19</td></tr></table>
      <h3>CHIEF COMPLAINT</h3><p>Hand tremor.</p>
      <h3>HISTORY OF PRESENT ILLNESS</h3><p>Action tremor of both hands for a year, worse with coffee. No falls. No weakness.</p>
      <h3>ASSESSMENT</h3><p>Bilateral action tremor, likely essential tremor.</p>"""),
    page(fy(4, 6), C2, "Harold Pike", "1961-03-30", "5550912", "LABORATORY REPORT", """
      <table><tr><td>Collected</td><td>2026-11-12 08:00</td></tr></table>
      <h3>CHEMISTRY</h3><p>Troponin I 2.4 ng/mL (H)</p>"""),
    page(fy(5, 6), C2, P2, D2, M2, "LABORATORY REPORT", """
      <table><tr><td>Collected</td><td>2026-11-19 08:30</td></tr></table><h3>THYROID</h3><p>TSH 2.2 mIU/L</p>"""),
])
print("wrote", sorted(p.name for p in OUT.glob("*.pdf")))
