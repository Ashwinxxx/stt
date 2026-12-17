# Amount Recording Sheet (amount slot)

**Purpose:** make the amount-slot target fair. Today the 98% target rests on 26 clips in test_v2_meta (one clip = 3.8 points). This sheet adds **200 training sentences** and a **new locked amount test set of 100 sentences**, recorded by different speakers.
**Every sentence is made up** for this sheet (no real names, numbers, customers or lines from the role-play scripts). Same rules as [RECORDING_SHEET.md](RECORDING_SHEET.md): consent first, telephone audio, one sentence per file, 0.5 s of silence before and after, about 20% with natural background noise.
**Kannada lines need the native-speaker check (STYLE_GUIDE §12) before recording.** Spellings follow STYLE_GUIDE v1.0; numbers are written as spoken words, as the `text` field requires.

**Trimmed 2026-11-12 to the amount types with fewer than ~30 clips in the sv1_E training set** (crore 0, ranges 0, decimals/halves 1, compounds 8, eighteen 7, fifty-five 12). Lakh, thousand, corrections and "ten" already have 54-742 training clips, so their AT lines were removed; IDs are unchanged (gaps in numbering are deliberate). **Training lines to record: 118.** The locked test part (AX, 100) is kept complete: it must test every type.

## 1. Who records which part

| Part | IDs | Sentences | Speakers |
|---|---|---|---|
| Training | AT (trimmed) | 118 | Speakers in **no** test set (not spk03 / spk04, not any test_v2 speaker). 4-6 speakers, ~40 sentences each. |
| **Locked test** | AX001-AX100 | 100 | **New** speakers who record nothing else for training. At least 3 speakers, mixed gender. Lock the set (lock_test_set.py) before any model sees it. |

Assign every speaker to training **or** test before recording, never both. Train and test sentences use different amounts and never repeat each other.

### File naming
```
AMT<speaker>_<id>[_<take>].wav
  AMT21_AT014.wav     speaker 21, training sentence AT014
  AMT30_AX007_2.wav   speaker 30, test sentence AX007, second take
```
Say the sentence naturally, like answering an agent on a call. If you say a different amount by mistake, re-record (the label is the sheet line).

## 2. Coverage

| Type | Training | Test |
|---|---|---|
| Lakh | 0 | 14 |
| Crore | 20 | 10 |
| Thousand | 0 | 8 |
| Compounds | 26 | 13 |
| Decimals and halves | 30 | 15 |
| Ranges | 20 | 10 |
| Corrections | 0 | 13 |
| Ten, eighteen, fifty-five | 22 | 17 |
| **Total** | **118** | **100** |

## 3. Training sentences (AT)

### Crore

| ID | Say | Amount |
|---|---|---|
| AT029 | shop renovationಗೆ ಒಂದು ಕೋಟಿ ಆಗುತ್ತೆ | ₹1,00,00,000 |
| AT030 | gold loan ಮೇಲೆ one crore ಸಿಗುತ್ತಾ? | ₹1,00,00,000 |
| AT031 | business expand ಮಾಡೋಕೆ ಒಂದು ಕೋಟಿ ಬೇಕು | ₹1,00,00,000 |
| AT032 | ನಮಗೆ ಸುಮಾರು four crore ಬೇಕಾಗುತ್ತೆ madam | ₹4,00,00,000 |
| AT033 | ಒಟ್ಟು ಒಂದು ಕೋಟಿ sanction ಆದ್ರೆ ಸಾಕು | ₹1,00,00,000 |
| AT034 | house constructionಗೆ one crore ಸಾಕು | ₹1,00,00,000 |
| AT035 | ನನಗೆ ಎರಡು ಕೋಟಿ loan ಬೇಕು | ₹2,00,00,000 |
| AT036 | gold loan ಮೇಲೆ four crore ಸಿಗುತ್ತಾ? | ₹4,00,00,000 |
| AT037 | gold loan ಮೇಲೆ ನಾಲ್ಕು ಕೋಟಿ ಸಿಗುತ್ತಾ? | ₹4,00,00,000 |
| AT038 | shop renovationಗೆ one crore ಆಗುತ್ತೆ | ₹1,00,00,000 |
| AT039 | ಒಟ್ಟು ಎರಡು ಕೋಟಿ sanction ಆದ್ರೆ ಸಾಕು | ₹2,00,00,000 |
| AT040 | ನನ್ನ budget three crore ಅಷ್ಟೇ | ₹3,00,00,000 |
| AT041 | please ಒಂದು ಕೋಟಿ ಗೆ apply ಮಾಡಿ | ₹1,00,00,000 |
| AT042 | ನನಗೆ three crore loan ಬೇಕು | ₹3,00,00,000 |
| AT043 | ನಮಗೆ ಸುಮಾರು ನಾಲ್ಕು ಕೋಟಿ ಬೇಕಾಗುತ್ತೆ madam | ₹4,00,00,000 |
| AT044 | house constructionಗೆ two crore ಸಾಕು | ₹2,00,00,000 |
| AT045 | ನನಗೆ ಒಂದು ಕೋಟಿ loan ಬೇಕು | ₹1,00,00,000 |
| AT046 | car purchaseಗೆ one crore ಬೇಕಿತ್ತು | ₹1,00,00,000 |
| AT047 | loan amount ನಾಲ್ಕು ಕೋಟಿ ಇರಲಿ sir | ₹4,00,00,000 |
| AT048 | house constructionಗೆ six crore ಸಾಕು | ₹6,00,00,000 |

### Compounds (lakh + thousand, crore + lakh)

| ID | Say | Amount |
|---|---|---|
| AT065 | ನಮಗೆ ಸುಮಾರು ಒಂದು ಕೋಟಿ ಹತ್ತು ಲಕ್ಷ ಬೇಕಾಗುತ್ತೆ madam | ₹1,10,00,000 |
| AT066 | ಒಟ್ಟು twelve lakh fifty thousand sanction ಆದ್ರೆ ಸಾಕು | ₹12,50,000 |
| AT067 | shop renovationಗೆ ಹದಿನೈದು ಲಕ್ಷ ಹತ್ತು ಸಾವಿರ ಆಗುತ್ತೆ | ₹15,10,000 |
| AT068 | shop renovationಗೆ three crore twenty five lakh ಆಗುತ್ತೆ | ₹3,25,00,000 |
| AT069 | shop renovationಗೆ ಐವತ್ತು ಲಕ್ಷ ಇಪ್ಪತ್ತು ಸಾವಿರ ಆಗುತ್ತೆ | ₹50,20,000 |
| AT070 | shop renovationಗೆ sixty lakh seventy five thousand ಆಗುತ್ತೆ | ₹60,75,000 |
| AT071 | gold loan ಮೇಲೆ ಎರಡು ಕೋಟಿ ಎಪ್ಪತ್ತೈದು ಲಕ್ಷ ಸಿಗುತ್ತಾ? | ₹2,75,00,000 |
| AT072 | loan amount nine lakh sixty thousand ಇರಲಿ sir | ₹9,60,000 |
| AT073 | shop renovationಗೆ ಇಪ್ಪತ್ತೈದು ಲಕ್ಷ ಇಪ್ಪತ್ತು ಸಾವಿರ ಆಗುತ್ತೆ | ₹25,20,000 |
| AT074 | house constructionಗೆ two crore sixty lakh ಸಾಕು | ₹2,60,00,000 |
| AT075 | ಒಟ್ಟು ಒಂಬತ್ತು ಲಕ್ಷ ಅರವತ್ತು ಸಾವಿರ sanction ಆದ್ರೆ ಸಾಕು | ₹9,60,000 |
| AT076 | ಒಟ್ಟು eighty lakh twenty thousand sanction ಆದ್ರೆ ಸಾಕು | ₹80,20,000 |
| AT077 | shop renovationಗೆ ನಾಲ್ಕು ಕೋಟಿ ನಲವತ್ತು ಲಕ್ಷ ಆಗುತ್ತೆ | ₹4,40,00,000 |
| AT078 | ನನಗೆ four lakh forty thousand loan ಬೇಕು | ₹4,40,000 |
| AT079 | ನನಗೆ ಆರು ಲಕ್ಷ ಹತ್ತು ಸಾವಿರ loan ಬೇಕು | ₹6,10,000 |
| AT080 | please three crore twenty lakhಗೆ apply ಮಾಡಿ | ₹3,20,00,000 |
| AT081 | gold loan ಮೇಲೆ ನಲವತ್ತು ಲಕ್ಷ ಇಪ್ಪತ್ತೈದು ಸಾವಿರ ಸಿಗುತ್ತಾ? | ₹40,25,000 |
| AT082 | ಮಗಳ educationಗೆ sixty lakh twenty five thousand ಬೇಕು sir | ₹60,25,000 |
| AT083 | ನಮಗೆ ಸುಮಾರು ಎರಡು ಕೋಟಿ ಅರವತ್ತು ಲಕ್ಷ ಬೇಕಾಗುತ್ತೆ madam | ₹2,60,00,000 |
| AT084 | car purchaseಗೆ seven lakh twenty thousand ಬೇಕಿತ್ತು | ₹7,20,000 |
| AT085 | shop renovationಗೆ ಎಂಬತ್ತು ಲಕ್ಷ ಅರವತ್ತು ಸಾವಿರ ಆಗುತ್ತೆ | ₹80,60,000 |
| AT086 | house constructionಗೆ one crore twenty five lakh ಸಾಕು | ₹1,25,00,000 |
| AT087 | ನನಗೆ ಹನ್ನೆರಡು ಲಕ್ಷ ಅರವತ್ತು ಸಾವಿರ loan ಬೇಕು | ₹12,60,000 |
| AT088 | gold loan ಮೇಲೆ four lakh twenty five thousand ಸಿಗುತ್ತಾ? | ₹4,25,000 |
| AT089 | ನನಗೆ ನಾಲ್ಕು ಕೋಟಿ ಇಪ್ಪತ್ತು ಲಕ್ಷ loan ಬೇಕು | ₹4,20,00,000 |
| AT090 | business expand ಮಾಡೋಕೆ three lakh twenty thousand ಬೇಕು | ₹3,20,000 |

### Decimals and halves

| ID | Say | Amount |
|---|---|---|
| AT091 | please six point five lakhಗೆ apply ಮಾಡಿ | ₹6,50,000 |
| AT092 | ನಮಗೆ ಸುಮಾರು ಮೂರೂವರೆ ಲಕ್ಷ ಬೇಕಾಗುತ್ತೆ madam | ₹3,50,000 |
| AT093 | loan amount six and a half lakh ಇರಲಿ sir | ₹6,50,000 |
| AT094 | ನನ್ನ budget ಮೂರೂವರೆ ಕೋಟಿ ಅಷ್ಟೇ | ₹3,50,00,000 |
| AT095 | shop renovationಗೆ nine point five crore ಆಗುತ್ತೆ | ₹9,50,00,000 |
| AT096 | shop renovationಗೆ three point five lakh ಆಗುತ್ತೆ | ₹3,50,000 |
| AT097 | ನನಗೆ ಒಂದೂವರೆ ಲಕ್ಷ loan ಬೇಕು | ₹1,50,000 |
| AT098 | ನನ್ನ budget eight and a half lakh ಅಷ್ಟೇ | ₹8,50,000 |
| AT099 | ನನಗೆ ಮೂರೂವರೆ ಕೋಟಿ loan ಬೇಕು | ₹3,50,00,000 |
| AT100 | shop renovationಗೆ one point five crore ಆಗುತ್ತೆ | ₹1,50,00,000 |
| AT101 | car purchaseಗೆ two point five lakh ಬೇಕಿತ್ತು | ₹2,50,000 |
| AT102 | please ಎರಡೂವರೆ ಲಕ್ಷ ಗೆ apply ಮಾಡಿ | ₹2,50,000 |
| AT103 | ನನ್ನ budget five and a half lakh ಅಷ್ಟೇ | ₹5,50,000 |
| AT104 | ನಮಗೆ ಸುಮಾರು ಮೂರೂವರೆ ಕೋಟಿ ಬೇಕಾಗುತ್ತೆ madam | ₹3,50,00,000 |
| AT105 | car purchaseಗೆ two point five crore ಬೇಕಿತ್ತು | ₹2,50,00,000 |
| AT106 | ನನ್ನ budget nine point five lakh ಅಷ್ಟೇ | ₹9,50,000 |
| AT107 | please ಒಂದೂವರೆ ಲಕ್ಷ ಗೆ apply ಮಾಡಿ | ₹1,50,000 |
| AT108 | ನನ್ನ budget three and a half lakh ಅಷ್ಟೇ | ₹3,50,000 |
| AT109 | please ಮೂರೂವರೆ ಕೋಟಿ ಗೆ apply ಮಾಡಿ | ₹3,50,00,000 |
| AT110 | ನಮಗೆ ಸುಮಾರು eight point five crore ಬೇಕಾಗುತ್ತೆ madam | ₹8,50,00,000 |
| AT111 | ನನಗೆ seven point five lakh loan ಬೇಕು | ₹7,50,000 |
| AT112 | shop renovationಗೆ ಎಂಟೂವರೆ ಲಕ್ಷ ಆಗುತ್ತೆ | ₹8,50,000 |
| AT113 | shop renovationಗೆ one and a half lakh ಆಗುತ್ತೆ | ₹1,50,000 |
| AT114 | gold loan ಮೇಲೆ ಮೂರೂವರೆ ಕೋಟಿ ಸಿಗುತ್ತಾ? | ₹3,50,00,000 |
| AT115 | ಒಟ್ಟು one point five crore sanction ಆದ್ರೆ ಸಾಕು | ₹1,50,00,000 |
| AT116 | ನಮಗೆ ಸುಮಾರು two point five lakh ಬೇಕಾಗುತ್ತೆ madam | ₹2,50,000 |
| AT117 | ಒಟ್ಟು ಎರಡೂವರೆ ಲಕ್ಷ sanction ಆದ್ರೆ ಸಾಕು | ₹2,50,000 |
| AT118 | business expand ಮಾಡೋಕೆ two and a half lakh ಬೇಕು | ₹2,50,000 |
| AT119 | ಮಗಳ educationಗೆ ಮೂರೂವರೆ ಕೋಟಿ ಬೇಕು sir | ₹3,50,00,000 |
| AT120 | gold loan ಮೇಲೆ six point five crore ಸಿಗುತ್ತಾ? | ₹6,50,00,000 |

### Ranges (expected value = the upper number)

| ID | Say | Amount |
|---|---|---|
| AT121 | ನಮಗೆ ಏಳು ಎಂಟು ಲಕ್ಷ ಸಾಕಾಗುತ್ತೆ | ₹8,00,000 |
| AT122 | ನಮಗೆ five or six lakh ಸಾಕಾಗುತ್ತೆ | ₹6,00,000 |
| AT123 | ಸುಮಾರು eight to nine lakh ಬೇಕಾಗಬಹುದು | ₹9,00,000 |
| AT124 | ಸುಮಾರು ಆರು ಏಳು ಲಕ್ಷ ಬೇಕಾಗಬಹುದು | ₹7,00,000 |
| AT125 | ಸುಮಾರು four or five lakh ಬೇಕಾಗಬಹುದು | ₹5,00,000 |
| AT126 | ಸುಮಾರು five to six lakh ಬೇಕಾಗಬಹುದು | ₹6,00,000 |
| AT127 | ಸುಮಾರು ಮೂರು ನಾಲ್ಕು ಲಕ್ಷ ಬೇಕಾಗಬಹುದು | ₹4,00,000 |
| AT128 | ಸುಮಾರು five or six lakh ಬೇಕಾಗಬಹುದು | ₹6,00,000 |
| AT129 | ಸುಮಾರು four to five lakh ಬೇಕಾಗಬಹುದು | ₹5,00,000 |
| AT130 | ನಾಲ್ಕು ಐದು ಲಕ್ಷ ಮಧ್ಯೆ ಬೇಕು madam | ₹5,00,000 |
| AT131 | three or four lakh ಆದ್ರೆ ok sir | ₹4,00,000 |
| AT132 | six to seven lakh ಆದ್ರೆ ok sir | ₹7,00,000 |
| AT133 | ಎಂಟು ಒಂಬತ್ತು ಲಕ್ಷ ಮಧ್ಯೆ ಬೇಕು madam | ₹9,00,000 |
| AT134 | ನಮಗೆ seven or eight lakh ಸಾಕಾಗುತ್ತೆ | ₹8,00,000 |
| AT135 | five to six lakh ಆದ್ರೆ ok sir | ₹6,00,000 |
| AT136 | ನಮಗೆ ನಾಲ್ಕು ಐದು ಲಕ್ಷ ಸಾಕಾಗುತ್ತೆ | ₹5,00,000 |
| AT137 | seven or eight lakh ಮಧ್ಯೆ ಬೇಕು madam | ₹8,00,000 |
| AT138 | ನಮಗೆ three to four lakh ಸಾಕಾಗುತ್ತೆ | ₹4,00,000 |
| AT139 | ಎಂಟು ಒಂಬತ್ತು ಲಕ್ಷ ಆದ್ರೆ ok sir | ₹9,00,000 |
| AT140 | ನಮಗೆ three or four lakh ಸಾಕಾಗುತ್ತೆ | ₹4,00,000 |

### Ten, eighteen, fifty-five

| ID | Say | Amount |
|---|---|---|
| AT168 | shop renovationಗೆ ಹದಿನೆಂಟು ಲಕ್ಷ ಆಗುತ್ತೆ | ₹18,00,000 |
| AT169 | ಒಟ್ಟು ಐವತ್ತೈದು ಲಕ್ಷ sanction ಆದ್ರೆ ಸಾಕು | ₹55,00,000 |
| AT171 | rent eighteen thousand ಕೊಡ್ತಾ ಇದ್ದೀನಿ | ₹18,000 |
| AT172 | ನಮಗೆ ಸುಮಾರು fifty five lakh ಬೇಕಾಗುತ್ತೆ madam | ₹55,00,000 |
| AT174 | ಮಗಳ educationಗೆ ಹದಿನೆಂಟು ಸಾವಿರ ಬೇಕು sir | ₹18,000 |
| AT175 | ನನಗೆ ಐವತ್ತೈದು ಸಾವಿರ loan ಬೇಕು | ₹55,000 |
| AT177 | ನಮಗೆ ಸುಮಾರು eighteen thousand ಬೇಕಾಗುತ್ತೆ madam | ₹18,000 |
| AT178 | down paymentಗೆ fifty five lakh ready ಇದೆ | ₹55,00,000 |
| AT180 | business expand ಮಾಡೋಕೆ ಹದಿನೆಂಟು ಸಾವಿರ ಬೇಕು | ₹18,000 |
| AT181 | rent ಐವತ್ತೈದು ಲಕ್ಷ ಕೊಡ್ತಾ ಇದ್ದೀನಿ | ₹55,00,000 |
| AT183 | car purchaseಗೆ eighteen lakh ಬೇಕಿತ್ತು | ₹18,00,000 |
| AT184 | rent fifty five thousand ಕೊಡ್ತಾ ಇದ್ದೀನಿ | ₹55,000 |
| AT186 | rent ಹದಿನೆಂಟು ಲಕ್ಷ ಕೊಡ್ತಾ ಇದ್ದೀನಿ | ₹18,00,000 |
| AT187 | down paymentಗೆ ಐವತ್ತೈದು ಲಕ್ಷ ready ಇದೆ | ₹55,00,000 |
| AT189 | gold loan ಮೇಲೆ eighteen thousand ಸಿಗುತ್ತಾ? | ₹18,000 |
| AT190 | business expand ಮಾಡೋಕೆ fifty five thousand ಬೇಕು | ₹55,000 |
| AT192 | EMI ಹದಿನೆಂಟು ಲಕ್ಷ ಒಳಗೆ ಇರಬೇಕು | ₹18,00,000 |
| AT193 | house constructionಗೆ ಐವತ್ತೈದು ಲಕ್ಷ ಸಾಕು | ₹55,00,000 |
| AT195 | down paymentಗೆ eighteen lakh ready ಇದೆ | ₹18,00,000 |
| AT196 | rent fifty five lakh ಕೊಡ್ತಾ ಇದ್ದೀನಿ | ₹55,00,000 |
| AT198 | ನಮ್ಮ monthly sales ಹದಿನೆಂಟು ಲಕ್ಷ ಇದೆ | ₹18,00,000 |
| AT199 | ನನ್ನ budget ಐವತ್ತೈದು ಲಕ್ಷ ಅಷ್ಟೇ | ₹55,00,000 |


## 4. Locked test sentences (AX)

### Lakh

| ID | Say | Amount |
|---|---|---|
| AX001 | house constructionಗೆ fourteen lakh ಸಾಕು | ₹14,00,000 |
| AX002 | shop renovationಗೆ ಐದು ಲಕ್ಷ ಆಗುತ್ತೆ | ₹5,00,000 |
| AX003 | loan amount ಎಪ್ಪತ್ತು lakh ಇರಲಿ sir | ₹70,00,000 |
| AX004 | please thirteen ಲಕ್ಷ ಗೆ apply ಮಾಡಿ | ₹13,00,000 |
| AX005 | ನಮಗೆ ಸುಮಾರು forty two lakh ಬೇಕಾಗುತ್ತೆ madam | ₹42,00,000 |
| AX006 | business expand ಮಾಡೋಕೆ ಇಪ್ಪತ್ತನಾಲ್ಕು ಲಕ್ಷ ಬೇಕು | ₹24,00,000 |
| AX007 | ನನ್ನ budget ಎಂಟು lakh ಅಷ್ಟೇ | ₹8,00,000 |
| AX008 | ಮಗಳ educationಗೆ sixteen ಲಕ್ಷ ಬೇಕು sir | ₹16,00,000 |
| AX009 | please sixty five lakhಗೆ apply ಮಾಡಿ | ₹65,00,000 |
| AX010 | shop renovationಗೆ ಎಂಟು ಲಕ್ಷ ಆಗುತ್ತೆ | ₹8,00,000 |
| AX011 | shop renovationಗೆ ಐದು lakh ಆಗುತ್ತೆ | ₹5,00,000 |
| AX012 | business expand ಮಾಡೋಕೆ twenty eight ಲಕ್ಷ ಬೇಕು | ₹28,00,000 |
| AX013 | house constructionಗೆ sixty five lakh ಸಾಕು | ₹65,00,000 |
| AX014 | ನಮಗೆ ಸುಮಾರು ಹದಿನಾರು ಲಕ್ಷ ಬೇಕಾಗುತ್ತೆ madam | ₹16,00,000 |

### Crore

| ID | Say | Amount |
|---|---|---|
| AX015 | house constructionಗೆ ಒಂದು ಕೋಟಿ ಸಾಕು | ₹1,00,00,000 |
| AX016 | shop renovationಗೆ five crore ಆಗುತ್ತೆ | ₹5,00,00,000 |
| AX017 | business expand ಮಾಡೋಕೆ ಐದು ಕೋಟಿ ಬೇಕು | ₹5,00,00,000 |
| AX018 | gold loan ಮೇಲೆ two crore ಸಿಗುತ್ತಾ? | ₹2,00,00,000 |
| AX019 | ಒಟ್ಟು ಐದು ಕೋಟಿ sanction ಆದ್ರೆ ಸಾಕು | ₹5,00,00,000 |
| AX020 | business expand ಮಾಡೋಕೆ two crore ಬೇಕು | ₹2,00,00,000 |
| AX021 | ನನಗೆ ಐದು ಕೋಟಿ loan ಬೇಕು | ₹5,00,00,000 |
| AX022 | loan amount two crore ಇರಲಿ sir | ₹2,00,00,000 |
| AX023 | ನನ್ನ budget ಒಂದು ಕೋಟಿ ಅಷ್ಟೇ | ₹1,00,00,000 |
| AX024 | ನಮಗೆ ಸುಮಾರು one crore ಬೇಕಾಗುತ್ತೆ madam | ₹1,00,00,000 |

### Thousand

| ID | Say | Amount |
|---|---|---|
| AX025 | rent ಇಪ್ಪತ್ತೆಂಟು ಸಾವಿರ ಕೊಡ್ತಾ ಇದ್ದೀನಿ | ₹28,000 |
| AX026 | rent twenty eight thousand ಕೊಡ್ತಾ ಇದ್ದೀನಿ | ₹28,000 |
| AX027 | ನಮ್ಮ monthly sales ನಲವತ್ತೆಂಟು ಸಾವಿರ ಇದೆ | ₹48,000 |
| AX028 | processing fee eighteen thousand ಆಗುತ್ತಾ? | ₹18,000 |
| AX029 | ನಮ್ಮ monthly sales ಮೂವತ್ತೆರಡು ಸಾವಿರ ಇದೆ | ₹32,000 |
| AX030 | processing fee eleven thousand ಆಗುತ್ತಾ? | ₹11,000 |
| AX031 | rent ಎಂಬತ್ತು ಸಾವಿರ ಕೊಡ್ತಾ ಇದ್ದೀನಿ | ₹80,000 |
| AX032 | ನಮ್ಮ monthly sales eighty thousand ಇದೆ | ₹80,000 |

### Compounds (lakh + thousand, crore + lakh)

| ID | Say | Amount |
|---|---|---|
| AX033 | ನಮಗೆ ಸುಮಾರು ಏಳು ಕೋಟಿ ಹತ್ತು ಲಕ್ಷ ಬೇಕಾಗುತ್ತೆ madam | ₹7,10,00,000 |
| AX034 | ನಮಗೆ ಸುಮಾರು seventy lakh twenty five thousand ಬೇಕಾಗುತ್ತೆ madam | ₹70,25,000 |
| AX035 | gold loan ಮೇಲೆ ಅರವತ್ತೈದು ಲಕ್ಷ ಎಪ್ಪತ್ತೈದು ಸಾವಿರ ಸಿಗುತ್ತಾ? | ₹65,75,000 |
| AX036 | house constructionಗೆ one crore seventy five lakh ಸಾಕು | ₹1,75,00,000 |
| AX037 | gold loan ಮೇಲೆ ತೊಂಬತ್ತು ಲಕ್ಷ ಇಪ್ಪತ್ತು ಸಾವಿರ ಸಿಗುತ್ತಾ? | ₹90,20,000 |
| AX038 | car purchaseಗೆ five lakh ten thousand ಬೇಕಿತ್ತು | ₹5,10,000 |
| AX039 | ನನಗೆ ಎರಡು ಕೋಟಿ ಇಪ್ಪತ್ತು ಲಕ್ಷ loan ಬೇಕು | ₹2,20,00,000 |
| AX040 | loan amount forty eight lakh twenty five thousand ಇರಲಿ sir | ₹48,25,000 |
| AX041 | ಒಟ್ಟು ಮೂವತ್ತಾರು ಲಕ್ಷ ಇಪ್ಪತ್ತೈದು ಸಾವಿರ sanction ಆದ್ರೆ ಸಾಕು | ₹36,25,000 |
| AX042 | ನನಗೆ two crore forty lakh loan ಬೇಕು | ₹2,40,00,000 |
| AX043 | loan amount ಹನ್ನೊಂದು ಲಕ್ಷ ಐವತ್ತು ಸಾವಿರ ಇರಲಿ sir | ₹11,50,000 |
| AX044 | please twenty two lakh sixty thousandಗೆ apply ಮಾಡಿ | ₹22,60,000 |
| AX045 | house constructionಗೆ ಒಂದು ಕೋಟಿ ಹತ್ತು ಲಕ್ಷ ಸಾಕು | ₹1,10,00,000 |

### Decimals and halves

| ID | Say | Amount |
|---|---|---|
| AX046 | ನಮಗೆ ಸುಮಾರು seven point five lakh ಬೇಕಾಗುತ್ತೆ madam | ₹7,50,000 |
| AX047 | shop renovationಗೆ ಮೂರೂವರೆ ಲಕ್ಷ ಆಗುತ್ತೆ | ₹3,50,000 |
| AX048 | ನನಗೆ eight and a half lakh loan ಬೇಕು | ₹8,50,000 |
| AX049 | car purchaseಗೆ ಎರಡೂವರೆ ಕೋಟಿ ಬೇಕಿತ್ತು | ₹2,50,00,000 |
| AX050 | loan amount nine point five crore ಇರಲಿ sir | ₹9,50,00,000 |
| AX051 | ಒಟ್ಟು five point five lakh sanction ಆದ್ರೆ ಸಾಕು | ₹5,50,000 |
| AX052 | car purchaseಗೆ ಎಂಟೂವರೆ ಲಕ್ಷ ಬೇಕಿತ್ತು | ₹8,50,000 |
| AX053 | ಒಟ್ಟು two and a half lakh sanction ಆದ್ರೆ ಸಾಕು | ₹2,50,000 |
| AX054 | car purchaseಗೆ ಮೂರೂವರೆ ಕೋಟಿ ಬೇಕಿತ್ತು | ₹3,50,00,000 |
| AX055 | ನಮಗೆ ಸುಮಾರು five point five crore ಬೇಕಾಗುತ್ತೆ madam | ₹5,50,00,000 |
| AX056 | loan amount one point five lakh ಇರಲಿ sir | ₹1,50,000 |
| AX057 | ನನ್ನ budget ಒಂಬತ್ತೂವರೆ ಲಕ್ಷ ಅಷ್ಟೇ | ₹9,50,000 |
| AX058 | ನನ್ನ budget two and a half lakh ಅಷ್ಟೇ | ₹2,50,000 |
| AX059 | loan amount ಎರಡೂವರೆ ಕೋಟಿ ಇರಲಿ sir | ₹2,50,00,000 |
| AX060 | please seven point five croreಗೆ apply ಮಾಡಿ | ₹7,50,00,000 |

### Ranges (expected value = the upper number)

| ID | Say | Amount |
|---|---|---|
| AX061 | ನಾಲ್ಕು ಐದು ಲಕ್ಷ ಆದ್ರೆ ok sir | ₹5,00,000 |
| AX062 | ಸುಮಾರು two or three lakh ಬೇಕಾಗಬಹುದು | ₹3,00,000 |
| AX063 | three to four lakh ಮಧ್ಯೆ ಬೇಕು madam | ₹4,00,000 |
| AX064 | ಸುಮಾರು ಏಳು ಎಂಟು ಲಕ್ಷ ಬೇಕಾಗಬಹುದು | ₹8,00,000 |
| AX065 | three or four lakh ಮಧ್ಯೆ ಬೇಕು madam | ₹4,00,000 |
| AX066 | ನಮಗೆ five to six lakh ಸಾಕಾಗುತ್ತೆ | ₹6,00,000 |
| AX067 | ಮೂರು ನಾಲ್ಕು ಲಕ್ಷ ಆದ್ರೆ ok sir | ₹4,00,000 |
| AX068 | four or five lakh ಆದ್ರೆ ok sir | ₹5,00,000 |
| AX069 | ನಮಗೆ six to seven lakh ಸಾಕಾಗುತ್ತೆ | ₹7,00,000 |
| AX070 | ಆರು ಏಳು ಲಕ್ಷ ಆದ್ರೆ ok sir | ₹7,00,000 |

### Corrections: "X ಅಲ್ಲ, Y" (expected value = Y)

| ID | Say | Amount |
|---|---|---|
| AX071 | sorry sir, ನಲವತ್ತೆಂಟು ಲಕ್ಷ ಅಲ್ಲ, ನಲವತ್ತೆರಡು ಲಕ್ಷ ಬೇಕು | ₹42,00,000 |
| AX072 | sorry sir, ninety lakh ಅಲ್ಲ, sixteen lakh ಬೇಕು | ₹16,00,000 |
| AX073 | sorry sir, ಇಪ್ಪತ್ತನಾಲ್ಕು ಲಕ್ಷ ಅಲ್ಲ, ನಲವತ್ತೆಂಟು ಲಕ್ಷ ಬೇಕು | ₹48,00,000 |
| AX074 | ಒಂದು ನಿಮಿಷ, twenty two lakh ಅಲ್ಲ, ninety lakh loan ಬೇಕು | ₹90,00,000 |
| AX075 | ಒಂದು ನಿಮಿಷ, ನಲವತ್ತೆಂಟು ಲಕ್ಷ ಅಲ್ಲ, ಎಂಟು ಲಕ್ಷ loan ಬೇಕು | ₹8,00,000 |
| AX076 | seventy lakh ಅಲ್ಲ madam, twenty eight lakh ಬರೆದುಕೊಳ್ಳಿ | ₹28,00,000 |
| AX077 | ಇಲ್ಲ ಇಲ್ಲ, ಇಪ್ಪತ್ತನಾಲ್ಕು ಲಕ್ಷ ಅಲ್ಲ, ಹದಿಮೂರು ಲಕ್ಷ ಇರಲಿ | ₹13,00,000 |
| AX078 | eleven lakh ಅಲ್ಲ madam, sixteen lakh ಬರೆದುಕೊಳ್ಳಿ | ₹16,00,000 |
| AX079 | sorry sir, ಮೂವತ್ತಾರು ಲಕ್ಷ ಅಲ್ಲ, ಎಂಟು ಲಕ್ಷ ಬೇಕು | ₹8,00,000 |
| AX080 | ಇಲ್ಲ ಇಲ್ಲ, eighty five lakh ಅಲ್ಲ, sixteen lakh ಇರಲಿ | ₹16,00,000 |
| AX081 | sorry sir, ಎಂಟು ಲಕ್ಷ ಅಲ್ಲ, ಎಂಬತ್ತೈದು ಲಕ್ಷ ಬೇಕು | ₹85,00,000 |
| AX082 | twenty eight lakh ಅಲ್ಲ madam, five lakh ಬರೆದುಕೊಳ್ಳಿ | ₹5,00,000 |
| AX083 | ಒಂದು ನಿಮಿಷ, ಎಪ್ಪತ್ತು ಲಕ್ಷ ಅಲ್ಲ, ಇಪ್ಪತ್ತನಾಲ್ಕು ಲಕ್ಷ loan ಬೇಕು | ₹24,00,000 |

### Ten, eighteen, fifty-five

| ID | Say | Amount |
|---|---|---|
| AX084 | EMI ಹತ್ತು ಸಾವಿರ ಒಳಗೆ ಇರಬೇಕು | ₹10,000 |
| AX085 | ಒಟ್ಟು ಹದಿನೆಂಟು ಸಾವಿರ sanction ಆದ್ರೆ ಸಾಕು | ₹18,000 |
| AX086 | ಮಗಳ educationಗೆ ಐವತ್ತೈದು ಸಾವಿರ ಬೇಕು sir | ₹55,000 |
| AX087 | house constructionಗೆ ten thousand ಸಾಕು | ₹10,000 |
| AX088 | ನನ್ನ budget eighteen lakh ಅಷ್ಟೇ | ₹18,00,000 |
| AX089 | please fifty five lakhಗೆ apply ಮಾಡಿ | ₹55,00,000 |
| AX090 | rent ಹತ್ತು ಸಾವಿರ ಕೊಡ್ತಾ ಇದ್ದೀನಿ | ₹10,000 |
| AX091 | gold loan ಮೇಲೆ ಹದಿನೆಂಟು ಸಾವಿರ ಸಿಗುತ್ತಾ? | ₹18,000 |
| AX092 | ನನ್ನ monthly salary ಐವತ್ತೈದು ಸಾವಿರ | ₹55,000 |
| AX093 | please ten lakhಗೆ apply ಮಾಡಿ | ₹10,00,000 |
| AX094 | ನಮ್ಮ monthly sales eighteen thousand ಇದೆ | ₹18,000 |
| AX095 | ನನ್ನ budget fifty five lakh ಅಷ್ಟೇ | ₹55,00,000 |
| AX096 | ನಮ್ಮ monthly sales ಹತ್ತು ಲಕ್ಷ ಇದೆ | ₹10,00,000 |
| AX097 | loan amount ಹದಿನೆಂಟು ಸಾವಿರ ಇರಲಿ sir | ₹18,000 |
| AX098 | ನನ್ನ monthly salary ಐವತ್ತೈದು ಲಕ್ಷ | ₹55,00,000 |
| AX099 | ನನ್ನ budget ten lakh ಅಷ್ಟೇ | ₹10,00,000 |
| AX100 | ನಮಗೆ eighteen lakh ತನಕ ಬೇಕಾಗುತ್ತೆ madam | ₹18,00,000 |

