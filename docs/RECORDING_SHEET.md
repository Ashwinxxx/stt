# Recording Sheet: Kanglish Loan Calls (Batch 1)

**Purpose:** new consented recordings to build a real test set (target ≥ 1 hour) and more training data.
The current data is 16.3 minutes, which is only enough for a pilot.
**Source:** agent lines from [LOAN_QUESTIONNAIRES.md](LOAN_QUESTIONNAIRES.md) and spellings from [STYLE_GUIDE.md](STYLE_GUIDE.md) v1.0.
**Kannada lines here need the same native-speaker check as STYLE_GUIDE §12 before recording starts.**

---

## 1. Who records

| Role | Who | Notes |
|---|---|---|
| Agent (A) | Staff who make these calls | Record the agent's name/ID privately in the speaker sheet (§6). Each agent's ID goes on every file. |
| Customer (C) | **New** speakers, not anyone in the existing 52 conversations | Mix of ages and genders; Bengaluru and other Karnataka accents; some who speak mostly Kannada and some who mix a lot of English. |

**Split rule, decided before recording:** each new speaker is assigned to **test only** or **train only**, never both.
For batch 1, put the first ~60% of customer speakers in **test**. Agents: hold at least one agent out for test only.

## 2. Consent (before any recording)

Each speaker signs or records a short consent. A suggested wording is below; have it checked for your legal requirements:

> I agree that my voice recordings made today may be used by Runamarga to build and test a speech-recognition system.
> I will not say my real phone number, account number, address or other personal details; I'll use the made-up ones on the sheet.
> I can ask for my recordings to be deleted at any time.

Keep consent records separate from the audio, and never in git.

## 3. How to record

- **Best:** record over a **real phone call** (agent phone → customer phone, call-recorder app). This gives true telephone audio.
- **Acceptable:** phone voice-recorder app, phone held normally, 30 cm away.
- Format: WAV if the app allows it (otherwise M4A/MP3, and say so). One line per file. Leave 0.5 s of silence before and after.
- Mostly a quiet room. **About 20%** of lines should be recorded with natural background noise (traffic, fan, TV, office). Note it in the sheet.
- Speak naturally at a normal speed. Don't over-pronounce English words.
- **Use only made-up numbers, names and places** from this sheet. Never real ones.

### File naming
```
R<speaker>_<side>_<line-id>[_<take>].wav
  R014_C_HL4b.wav      speaker 14, customer, line HL4b
  R003_A_HL0.wav       speaker 3, agent, line HL0
  R014_C_PL3a_2.wav    second take
```
`R` marks new recordings, so they never clash with the old `<conv> T<turn> <side>.wav` names.

## 4. Two kinds of lines

| Mode | What the speaker does | Why |
|---|---|---|
| **Read** | Reads the exact line. The reference text is already known, so it only needs a listen-check. | Fast, and guarantees the domain terms appear. |
| **Role-play** | The agent asks a question; the customer answers **in their own words**, using the prompt card (e.g. "you want 35 lakh, you have a B khata"). | Natural speech. This is what real calls sound like. It needs transcribing. |

Aim for **half and half** per customer speaker.

## 5. Lines

### 5.1 Agent lines (side A, read)
All 20 agent lines in STYLE_GUIDE §12.1 (HL0–HL7, HL-close, PL1–PL5, BL2–BL7). Each agent reads each line **twice** (normal pace, then fast).

### 5.2 Customer answers (side C, read)
Spellings follow the style guide. Amounts and places are made up.

**Home loan**

| ID | Line |
|---|---|
| HL2a | `ಐವತ್ತು ಲಕ್ಷ ಬೇಕು sir` |
| HL2b | `thirty five lakh ಬೇಕಾಗಿದೆ` |
| HL2c | `ಒಂದು ಕೋಟಿ ಬೇಕು madam` |
| HL2d | `ಎರಡೂವರೆ ಕೋಟಿ ಆಗುತ್ತೆ sir` |
| HL2e | `ಒಂದೂವರೆ ಕೋಟಿ ಅಂದಾಜು` |
| HL3a | `property ಜಯನಗರದಲ್ಲಿ ಇದೆ` |
| HL3b | `ಹೆಬ್ಬಾಳ ಹತ್ತಿರ ಒಂದು site ಇದೆ` |
| HL4a | `A ಖಾತಾ ಇದೆ sir` |
| HL4b | `B ಖಾತಾ ಇದೆ` |
| HL4c | `E ಖಾತಾ ಇದೆ madam` |
| HL4d | `eleven A ಇದೆ` |
| HL4e | `ಹನ್ನೊಂದು B ಇದೆ sir` |
| HL4f | `BBMP ಖಾತಾ ಇದೆ` |
| HL4g | `E ಸ್ವತ್ತು ಮಾಡ್ಸಿದೀನಿ` |
| HL4h | `ಖಾತಾ ಯಾವ್ದು ಅಂತ ಗೊತ್ತಿಲ್ಲ sir` |
| HL5a | `salary ಬರುತ್ತೆ, IT companyಅಲ್ಲಿ ಕೆಲಸ` |
| HL6a | `EMI ಇಪ್ಪತ್ತು ಸಾವಿರ ಕಟ್ಟೋಕಾಗುತ್ತೆ` |
| HL6b | `fifteen thousand EMI ಕಟ್ಟಬಹುದು` |
| HL7a | `WhatsAppಗೆ ಕಳ್ಸಿ sir, ಸಂಜೆ free ಇರ್ತೀನಿ` |

**Personal loan**

| ID | Line |
|---|---|
| PL1a | `salary ಐವತ್ತು ಸಾವಿರ` |
| PL1b | `salary seventy five thousand ಬರುತ್ತೆ` |
| PL2a | `ಹೌದು, accountಗೆ ಬರುತ್ತೆ` |
| PL3a | `CIBIL seven fifty ಇದೆ` |
| PL3b | `CIBIL score ಏಳುನೂರು ಇರಬಹುದು` |
| PL3c | `credit score ಗೊತ್ತಿಲ್ಲ sir` |
| PL3d | `CIBIL eight hundred ಇದೆ madam` |
| PL4a | `car loan EMI ಹತ್ತು ಸಾವಿರ ಕಟ್ತಿದ್ದೀನಿ` |
| PL4b | `ಯಾವ್ದೂ EMI ಇಲ್ಲ` |
| PL5a | `ಐದು ಲಕ್ಷ ಬೇಕು ಈಗ` |
| PL5b | `three lakh ಸಾಕು sir` |

**Business loan**

| ID | Line |
|---|---|
| BL2a | `kirana store ಇದೆ` |
| BL2b | `hotel business ಮಾಡ್ತಿದ್ದೀನಿ` |
| BL3a | `ಐದು ವರ್ಷದಿಂದ ಮಾಡ್ತಿದ್ದೀನಿ` |
| BL4a | `monthly sales ಮೂರು ಲಕ್ಷ ಆಗುತ್ತೆ` |
| BL4b | `ತಿಂಗಳಿಗೆ eight lakh transactions ಆಗುತ್ತೆ` |
| BL5a | `last year ಒಂದೂವರೆ ಕೋಟಿ turnover ಆಗಿತ್ತು` |
| BL5b | `ಎಪ್ಪತ್ತು ಲಕ್ಷ sales ಆಗಿತ್ತು` |
| BL6a | `ಒಂದು business loan ಇದೆ, EMI ಮೂವತ್ತು ಸಾವಿರ` |
| BL6b | `ಇನ್ನೂ ಹನ್ನೆರಡು months ಕಟ್ಟಬೇಕು` |
| BL6c | `ಯಾವ್ದೂ late payment ಇಲ್ಲ sir` |
| DOC1 | `GST ಇದೆ, Udyam ಕೂಡ ಇದೆ` |
| DOC2 | `FSSAI licence ಇದೆ` |
| DOC3 | `BBMP trade licence ಇದೆ` |
| DOC4 | `GST ಇಲ್ಲ sir, Udyam ಮಾತ್ರ ಇದೆ` |
| DOC5 | `Aadhaar, PAN ಎರಡೂ ಇದೆ` |
| DOC6 | `one year bank statement ಕಳಿಸ್ತೀನಿ` |
| DOC7 | `form C ಇದೆ, GST apply ಮಾಡಿದೀನಿ` |

### 5.3 Role-play prompt cards (side C, own words)
The agent asks the questionnaire in order; the customer answers from one card. Make 20 cards by mixing:
- **Loan:** home 25 lakh–3 crore · personal 2–15 lakh · business 10 lakh–2 crore
- **Khata:** A / B / E / eleven A / eleven B / "don't know"
- **Income:** salary 25,000–2,00,000 per month, or business sales 2–20 lakh per month
- **CIBIL:** 650–820, or "don't know"
- **Existing EMI:** none / 5,000–40,000
- **Documents:** any of GST, Udyam, FSSAI, BBMP trade licence, Aadhaar, PAN
- Fillers (`haan`, `hmm`), hesitations and self-corrections are fine. Keep them.

## 6. Speaker sheet (kept privately, never in git)
| Speaker ID | Role | Split | Gender | Age band | Region/accent | Consent date | Phone/device | Notes |
|---|---|---|---|---|---|---|---|---|

## 7. Targets for batch 1

| Item | Target |
|---|---|
| Customer speakers | 15 (9 test, 6 train) |
| Agents | 3 (1 test only) |
| Lines per customer | 49 read + ~25 role-play ≈ 74 clips ≈ 5 min |
| Total | ~75 min customer + ~15 min agent |
| Test set from batch 1 | ~45 min customer + agent from the test-only agent. Together with the pilot this gets close to 1 hour. |

Each test customer reads every line in §5.2 once, so each required domain term appears in test at least 9 times
(at least once per test speaker). That meets every minimum in `configs/domain_terms.yaml` except ಖಾತಾ, EMI and ಲಕ್ಷ (min 10).
Those three also come up in the role-play cards, so they'll pass comfortably.

## 8. After recording
Put the files in a **new** folder (e.g. `data/incoming/batch1/`), plus the speaker sheet as CSV. Don't add them to `data/raw/` yourself.
I'll audit them, check them against this sheet, and add them to the manifests with their test/train assignment.
