# Runamarga Loan Questionnaires (agent script)

Typed from handwritten notes (3 photos, 26 Oct 2026). Romanized Kanglish as written.
Items marked [?] were hard to read: please confirm.

Use in the STT project:
- Script for recording consented test/training clips (agent lines + varied customer answers).
- Source of domain vocabulary and normaliser rules.
- Later: the deterministic questionnaire for the voice agent.

---

## 1. Home Loan

0. Runamarga kadeinda namaskara sir/madam. Nimge yav loan beku? [?]
1. (HL) Construction madoka / purchase madoka (kondkolloka)?
2. Yestu bekagide?
3. Property yellide?
4. Yav khata? Options: E khata (E swathu) / A khata (11A) / B khata (11B)
5. Nimge salary barutta / business yenadru ideya?
6. EMI yestu kattokogutte?
7. Documents list kalistini, WhatsApp alli kalsi / illa namma manager call madtare. Yavag free irtira?

Close: Ok sir, thank you. Namma manager number kalistini, save madkoli.

## 2. Personal Loan

0. Runamarga kadeinda namaskara sir/madam.
1. Salary yestide?
2. Account ge barutte alva, salary?
3. Nimma credit score yestide andaju?
4. Present EMI yavdadru kattidira?
5. Loan yestu bekide eega?

Close: Ok, namma senior officer process madtare. Avra number kalistini, save madkoli. Avru guide madi process madtare.

## 3. Business Loan

1. Runamarga kadeinda namaskara sir/madam.
2. Neevu yenu business madtidira?
3. Yestu varshadinda madtidira?
4. Ok, monthly sales yestu agtide andaju? (TO / A/C transactions)
5. Last year sales yestu laksha / koti agittu?
6. Present loans yenadru ideya? If yes: any late payments?
   Capture per loan: Loan amount | EMI | No. of months yet to pay
7. Loan amount yestu beku eega?

Documents:
1. Business registration proof: GST / Form-C, BBMP trade licence, FSSAI licence, Udyam
2. 1 year bank statement
3. Aadhaar, PAN

---

## Domain vocabulary (for STT testing, normaliser and hotwords)

Loan types: home loan, personal loan, business loan, construction, purchase
Property: khata, E khata, A khata, B khata, 11A, 11B, e-swathu
Finance: salary, EMI, credit score, CIBIL, account, transactions, turnover (TO), sales, loan amount, late payment
Amounts: laksha, koti, savira, monthly, last year, varsha
Documents: GST, Form-C, BBMP, trade licence, FSSAI, Udyam, bank statement, Aadhaar, PAN, WhatsApp
Brand: Runamarga

## Open questions for the style guide

- Transcripts: Kannada script for Kannada words (as in the 5 verified examples), or romanized as in these notes? Pick one and use it everywhere.
- Spelling of fixed terms: "khata" vs "katha", "11A" vs "11 A", "Runamarga" in Kannada script (ರುಣಮಾರ್ಗ) or English?
