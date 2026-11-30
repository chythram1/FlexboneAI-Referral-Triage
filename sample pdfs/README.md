# Sample packets for testing uploads

Five made-up referral packets to drop onto the queue (or upload with "Add packet (PDF)") to check that the tool reads a new packet and ranks the patient correctly. Every patient, clinic, phone number and ID is fictional. Each packet tests a different rule, and none of them reuse a sample patient.

To rebuild them: `.venv/bin/python "sample pdfs/make_sample_pdfs.py"` (needs playwright and Chrome).

| File | What's in it | What the tool should say |
|---|---|---|
| sample_01_sofia_marchetti.pdf | Routine "migraine" referral, but the visit note says a sudden worst-ever headache while lifting weights. On warfarin. CT from 2019. | ED now, then Green. Flags the old CT. |
| sample_02_james_whitfield.pdf | Routine rotator cuff referral. The visit note also mentions chest tightness on the stairs, and denies chest pain at rest. | Blue urgent for exertional chest pain and Red routine for the shoulder. "Denies" is listed as absent, not as a symptom. |
| sample_03_linda_okonkwo.pdf | Urgent ankle injury with a suspected fracture. Page 5 is another patient's lab. | Red urgent. Robert Liang's lab is excluded and flagged. |
| sample_04_henry_castillo.pdf | Trouble swallowing and weight loss, which none of the clinics treat. The cover says 5 pages but 4 arrived, and a lab is dated after the fax. | Back to the referrer for gastroenterology, with or without a Groq key, but held until the missing page arrives. Flags the missing page and the bad date. |
| sample_05_aisha_rahman.pdf | Routine headache referral, then a newer phone note with fever, a stiff neck and light sensitivity. Brain MRI from 2018. | ED now for possible meningitis, then Green. The newer phone note wins over the letter. Flags the old MRI. |

Once all five are uploaded, the queue should show Sofia and Aisha at the top (emergent), then James and Linda (urgent), and Henry at the bottom.
