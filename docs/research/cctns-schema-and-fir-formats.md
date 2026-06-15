> **Research brief — generated 2026-06-16** via a 22-agent verified-research workflow (10 angles, 130 sources, each load-bearing claim adversarially fact-checked). A well-cited starting point, not gospel — confidence levels and gaps are flagged inline.

# CCTNS Data Schema & Indian Police Reporting Formats

## Executive summary

India's police reporting is not freeform: it is governed by statute and operationalized through the National Crime Records Bureau (NCRB) **Integrated Investigation Forms (IIF-I through IIF-VII)**, which are the *de facto* national schema digitized by the CCTNS Core Application Software (CAS) and deployed across all 16,276 police stations [1][6]. These forms — verified field-by-field directly from the primary NCRB PDF — are the single most important alignment target for a CCTNS-LIKE data model. They validate, almost one-to-one, the major design choices in Pratibimba Nyaya's `fir`, `fir_section`, `person_raw`, `canonical_entity`, and `master_crime_category` tables, and they expose two real-world canonical-person identifiers (Provisional/Regular criminal numbers) that are the operational analogue of our entity-resolution design. This report sets out the verified schema, the legal scaffolding (CrPC → BNSS transition), the NCRB crime taxonomy and its lossy Principal Offence Rule, the ICJS/CCTNS interoperability layer, and Karnataka-specific structure — then maps each to concrete remap and entity-resolution actions.

## The CCTNS schema: NCRB Integrated Investigation Forms (IIF-I to VII)

CCTNS CAS models the full case lifecycle on seven NCRB forms, designed in consultation with state police and digitized centrally [1][2]. Verified verbatim titles [1]:

- **IIF-I** — First Information Report (Under Section 154 Cr.P.C.)
- **IIF-II** — Crime Details Form
- **IIF-III** — Arrest/Court Surrender Form (separate form per accused)
- **IIF-IV** — Property Search & Seizure Form (u/s 51/102/165 Cr.P.C.)
- **IIF-V** — Final Form/Report (Under Section 173 Cr.P.C.) — i.e. the charge sheet
- **IIF-VI** — Court Disposal Form
- **IIF-VII** — Result of Appeal Form

A critical structural insight: the identifier line **District / P.S. / Year / FIR No. / Date** appears verbatim atop *all seven* forms [1]. This four-part composite key (district, station, year, FIR number) is the canonical cross-form join inside CCTNS — the anchor any remap adapter must target.

### IIF-I (FIR) fields — verified
Item 1: District/P.S./Year/FIR No./Date. Item 2: up to four Act+Sections rows — (i)(ii)(iii) structured Act+Sections plus (iv) "Other Acts & Sections" [1][7]. Item 3: Occurrence of offence (Day, Date from, Date to, Time Period, Time from, Time to); Information received at P.S. (Date, Time); General Diary Reference (Entry No., Time). Item 4: Type of Information (Written/Oral). Item 5: Place of Occurrence (Direction & distance from P.S., Beat No., Address, out-of-jurisdiction P.S./District). Item 6: Complainant/Informant (Name, Father's/Husband's Name, **Date/Year of Birth**, Nationality, Passport No.+Date/Place of Issue, Occupation, Address). Item 7: known/suspected/unknown accused, with a reusable physical-features attachment. Items 9–10: properties stolen + total value (two separate fields). Item 11: Inquest Report/U.D. case No. Item 12: First Information contents (narrative). Item 13: Action taken (a 4-option enum). Item 15: Date and time of despatch to court [1][2][7].

### Reusable physical-features descriptor block (item 7 attachment)
A 19-column descriptor recurs in IIF-I and IIF-III [1]: Sex, Date/Year of Birth, Build, Height (cms), Complexion, Identification Mark(s), Deformities/Peculiarities, Teeth, Hair, Eyes, Habit(s), Dress Habit(s), Place of [origin], Language/Dialect, Burn Mark, Leucoderma, Mole, Scar, Tattoo. The form explicitly marks these as **optional/sparse** ("entered only if complainant gives any one or more particulars") — important for treating them as low-reliability ER features [1].

### IIF-II (Crime Details) — crime taxonomy and victim entity
Item 4 "Type of crime": **(i) Major Head (ii) Minor Head (iii) Method(s)** [up to 3, the structured modus-operandi field], plus Conveyance(s) used, Character assumed, Language/Dialect used, Special feature 1–3, Type of place of occurrence, Type of property stolen [1][6]. Item 5 is a NCRB-native **victim table** (Name, Father's/Husband's Name, DOB, Sex, Nationality, Religion, SC/ST/OBC, Occupation, Address, Injury Grievous/Simple, Means of causing injury) — confirming victims are first-class entities in CCTNS and that SC/ST/OBC is carried natively at victim level [1].

### IIF-III/V — the canonical-person identifiers
IIF-III uses an alphanumeric accused code (A1–A9 for the first nine persons, B1 for the tenth, etc.), captures **First Alias / Second Alias**, full identity (name, father/husband, Voter ID, Passport, Religion, Caste/Tribe, SC/ST/OBC, permanent + present address), a fingerprints-taken flag, and eight police-record flags (dangerous, jumped bail, generally armed, operates with accomplices, known/listed criminal, recidivist, likely to jump bail, wanted elsewhere) [1]. IIF-V (and IIF-VI/VII) carry two recurring identifiers per accused: a **"Provisional criminal No."** and a **"Regular criminal No. (if known)"** [1]. These are the real-world analogue of a canonical-entity ID with aliases attached — though it must be flagged that the retrieved sources prove these fields *exist and recur*, **not** that they function as a documented national cross-FIR de-duplication key; that interpretation is a reasonable inference, not a sourced fact [1]. IIF-V also enumerates a disposition type (Charge Sheet / Not charge-sheeted for want of evidence / FR True Undetected / Untraced / offence abated / Unoccurred) and per-accused status (Forwarded / Bailed by police / Bailed by court / Judicial custody / Absconding / Proclaimed offender) — useful enums [1].

## Legal scaffolding and the CrPC → BNSS transition

FIR registration was Section 154 CrPC, now **Section 173 BNSS** (effective 1 July 2024) [the new criminal laws — BNS/BNSS/BSA — apply to proceedings on or after that date, while older FIRs retain IPC/CrPC] [9][12]. BNSS s.173 newly permits **electronic FIR** (signed within 3 days), gives statutory recognition to **Zero FIR**, and allows an optional **preliminary enquiry** (s.173(3), to be completed within 14 days) for offences punishable 3-to-under-7 years [8][9]. The charge sheet moved from CrPC s.173(2) to **BNSS s.193(3)**, which adds two mandatory items: **"the sequence of custody in case of electronic device"** (digital chain of custody) and attachment of the woman's medical-examination report in sexual-offence cases, plus a duty to update the informant/victim within 90 days [10][11]. *Dablu Kujur v. State of Jharkhand* (12 Mar 2024) reinforced strict charge-sheet compliance, requiring s.161 witness statements and s.169 compliance where evidence is deficient [13].

Key CrPC→BNSS mappings: 154→173, 161→180, 167→187, 173→193, 174→194 [9][14]. Note the **statute-number trap**: "173" is the *final report* in CrPC but *FIR registration* in BNSS — and IIF-V is still titled "under Section 173 Cr.P.C." because the form template predates BNSS [1][9]. The **General/Station Diary** is a separate statutory register under **Section 44, Police Act 1861**, recording the gist of every FIR plus arrests, complainants, offences, property/weapons seized, and witnesses examined — which is why IIF-I carries a dedicated GD Reference field [4][5].

## NCRB crime taxonomy and the Principal Offence Rule

NCRB classifies all cognizable crime into two buckets — **IPC (now BNS)** and **Special & Local Laws (SLL)** — with IPC heads: Crimes Against Body, Against Property, Against Public Order, Economic Crimes, Against Women, Against Children, Other IPC [16]. "Rate of Crime" is per lakh (100,000) population [16]. The **Principal Offence Rule (POR)** counts only the single most heinous offence per FIR for statistics, so a murder+rape+robbery FIR is booked only as murder — systematically discarding lesser offences [17][18]. The citable magnitude: **1,551 rape/gangrape-with-murder cases over 2017–2022** were counted as murder and excluded from headline rape totals (~258/year) [19]. This is the concrete, documented cost of lossy single-offence counting — and the direct justification for keeping *all* sections per FIR. (Note: the term "burking of crime" should be attributed to CHRI/ORF, not MoSPI [17][19].)

## ICJS / CCTNS interoperability

CCTNS is the police pillar of the **Inter-operable Criminal Justice System (ICJS)**, linking Police (CCTNS), e-Courts, e-Prisons, e-Prosecution, and e-Forensics under the "ONE DATA ONCE ENTRY" principle [20][21]. The technical exchange layer is **NAPIX** (NIC API eXchange Platform), through which ICJS and eCourts publish REST APIs [22]. The CCTNS Model RFP mandates open standards: SOAP and HTTP/HTTPS, Web Services, W3C, **BioAPI 2.0 (ISO/IEC 19784-1)**, IAFIS for fingerprints, RSA signatures, PKCS encryption [23]. The Digital Police Portal (launched 21 Aug 2017) exposes 11 searches / 44 reports, with national search parameters including **Person Name, Person+Relative Name, Person+Act/Section, free-text, and exact search on FIR No./Mobile/Email** — directly relevant as ER blocking keys [24]. CAS deployment (as of 1 July 2021): 16,276 PS (100%), 97% connectivity, ~28 crore records, CAS(State) 5.0 [6][24].

## Karnataka specifics

KSP runs **FIR Search** (filters: District, Police Station, FIR Number, Year 2016–2026; the District dropdown lists ~38 *units* including non-geographic ones like CID, Coastal Security Police, Karnataka Railways, ISD) [10-KSP], the **e-Lost Report** app (data "registered at the State Crimes Record Bureau, Bengaluru" — confirming SCRB as central custodian), and the Citizen Centric Portal [25]. KSP structure: **906 police stations, 7 ranges, 32 police districts + 6 city commissionerates, 230 circles**; the Crime & Technical Services wing houses SCRB, the Fingerprint Bureau, and FSL [26][27]. CCTNS exposes a native **Person Matching / Property Matching** module under Search & Query [28].

## Confidence & gaps

- **High confidence (primary-verified verbatim):** all IIF-I/II/III/V field lists and titles, the composite key, the physical-features block, Provisional/Regular criminal numbers, the legal section mappings, POR mechanics and the 1,551 figure, ICJS/NAPIX/RFP standards, KSP structure [1][16][19][22][23][26].
- **Unverified / contested:** The machine-readable CCTNS **internal data dictionary** (actual DB table/column names, datatypes, and the **Major Head/Minor Head code-master value lists**) is **not public** — internal identifiers must be treated as unknown until an official Standard Data Definition is obtained. That Major/Minor Head code table is the single highest-value missing artifact for a 1:1 `master_crime_category` population.
- **Inference, not fact:** that Provisional/Regular criminal numbers serve as a *national de-duplication key* — present as "analogous to," not "is."
- **Do not assert:** that CCTNS Person Matching is "exact-match only / no fuzzy or transliteration" — the cited source does not support it. Reframe as: *CCTNS's matching algorithm is not publicly documented as Indic-phonetic/transliteration-aware, which is the gap we address.*
- **Stale-data caveat:** the 16,276 PS / 28-crore / 70%→85% figures are point-in-time (2021); cite "as of 2021."
- **Source-attribution fixes:** the "22 May 2010 Wipro contract" date traces to MHA/IIPA material, not the cited Wipro release; "19 June 2009 CCEA date" needs re-sourcing; deployment-stat citations dated 2018 must be re-pointed to the correct 2021 MHA brief.

## Apply to Pratibimba Nyaya

**Remap adapter — exact field remappings (`docs/03-data-model.md`):**

1. **Composite key.** Make `(master_district, master_station, year, fir_no)` the canonical join key for the CCTNS adapter — it is the verbatim identifier line on all seven IIF forms [1]. Carry `fir.date` separately.
2. **`fir_section` (one-to-many) is correct.** IIF-I item 2 has 3 structured Act+Sections rows + 1 "Other Acts & Sections" row; remap to ordered slots `1,2,3` plus an `other_acts` free row, with `is_primary` set on the highest-punishment section [1][7].
3. **`person_raw`.** Map complainant block fields directly: name, father/husband name, **dob_year_or_date** (NCRB stores "Date/Year of Birth" — your name+DOB strong-key matcher must accept **year-only DOB** as a valid weaker key), nationality, passport, occupation, address [1]. Model **victims** (IIF-II item 5) and **accused** (IIF-III) as `person_raw` rows too; add `sc_st_obc` as a native field (carried at victim level by NCRB, so no state extension needed) [1].
4. **`canonical_entity` / `entity_alias`.** Mirror CCTNS by storing `provisional_criminal_no` and `regular_criminal_no` as external-ID columns on `canonical_entity`, and map IIF-III **First Alias/Second Alias** into `entity_alias` [1]. In the pitch, frame these as "the CCTNS-native analogue of our canonical-entity design" — not as a proven national key.
5. **`master_crime_category` (two-level).** IIF-II's **Major Head / Minor Head** is verbatim two-level — keep the group/category split and add a `method`/`mo_text` field for the structured modus-operandi (up to 3 Methods) [1]. Flag the missing Major/Minor **code master** as the artifact to request from SCRB.
6. **`master_statute_section`.** Build the IPC↔BNS / CrPC↔BNSS dual-statute mapping table now; ingest must tag each section's regime by FIR date (pre/post 1 July 2024) and avoid conflating "s.173 CrPC final report" with "s.173 BNSS FIR" [9][12].
7. **New structured fields to add:** GD Reference (entry no. + time), Action-taken enum, Beat No. + direction/distance-from-PS, IIF-V disposition enum and per-accused status enum, and BNSS s.193(3)'s **electronic-device chain-of-custody** field [1][10]. Allow `master_district` to hold non-geographic **units** (CID/Railways/Coastal/ISD), distinct from geographic districts [25].

**Entity resolution (`services/analytics/entity_resolution.py`):**

8. **Validate blocking keys against the deployed baseline.** CCTNS national search blocks on Name, Name+Relative, Act/Section, and exact FIR No./Mobile/Email [24]. Your canopy keys (norm-prefix + phone) align; **add father/husband-name as a blocking/scoring signal** (it is a first-class NCRB field on complainant, victim, and accused) — high value in India where given names repeat.
9. **Position fuzzy matching honestly.** Do not claim CCTNS is exact-match-only. Claim: CCTNS exposes a native Person Matching module whose algorithm is **not publicly documented as Indic-phonetic/transliteration-aware** — our Jaro-Winkler + transliteration is the documented improvement [28].
10. **Treat physical-features as low-reliability features.** The 19-column descriptor is explicitly sparse/optional on the form — use it only as weak corroboration, never as a strong/auto-merge key [1].
11. **DOB handling.** Since NCRB stores year-only DOB frequently, your strong-key auto-merge (≥2 strong keys) should count year-DOB+name as a *partial* strong key, not equal to full-date-DOB+name — add a graded DOB-match weight.
12. **Pitfalls to avoid:** (a) phone-as-suggestion-only is correct and now externally justified (shared phones common in India) — keep it; (b) do not over-trust caste/religion fields as identity keys; (c) report ER metrics beyond F1 — add **pairwise precision/recall, cluster-level (B-cubed) F1, and a measured false-merge rate** on the human-review queue, since auto-merge errors in a policing context are high-cost. Frame the `is_primary` multi-section retention as the documented fix for NCRB's POR data loss (the 1,551-case figure is your concrete, citable magnitude) [17][19].

## Sources

[1] NCRB Integrated Investigation Forms (I.I.F.-I to VII) — primary form/field source (PDF) — https://shillongpolice.gov.in/Police_Acts_Manual/07_Integrated_Investigation_Forms_NCRB_I.I.F._ITOVII.pdf
[2] CCTNS Core Application Software (CAS) — MHA/NCRB (via Puducherry Police) — https://police.py.gov.in/CCTNS%20CAS%20-%20MHA.pdf
[4] Section 44, Police Act 1861 — Indian Kanoon (General/Station Diary) — https://indiankanoon.org/doc/1113009/
[5] General Diary u/s 44 Police Act 1861 and its difference with FIR — Advocatetanmoy — https://advocatetanmoy.com/general-diary-difference-with-fir/
[6] Digital Police Portal — About Us (NCRB/MHA): CAS State 5.0, 16,276 PS, ~28 crore records — https://digitalpolice.gov.in/DigitalPolice/AboutUs
[7] CCTNS Integrated Form IF1 (FIR) — Puducherry Police form PDF — https://police.py.gov.in/Police%20manual/Forms%20pdf/FORM%20IF%201.pdf
[8] Difference between FIR registration u/s 154 CrPC and u/s 173 BNSS — Drishti Judiciary — https://www.drishtijudiciary.com/to-the-point/bharatiya-nagarik-suraksha-sanhita-&-code-of-criminal-procedure/difference-between-fir-registration-provisions-us-154-crpc-&-us-173-bnss
[9] BNSS comparative provisions — PIB (Govt of India) — https://static.pib.gov.in/WriteReadData/specificdocs/documents/2024/may/doc2024522337501.pdf
[10] Chain of custody under S.193(3) BNSS (electronic device sequence of custody) — LiveLaw — https://www.livelaw.in/articles/chain-of-custody-under-section-193-bnss-explained-519454
[11] BNSS Section 193 bare text — Indian Kanoon — https://indiankanoon.org/doc/166275157/
[12] New criminal laws come into force (1 July 2024) — Drishti IAS — https://www.drishtiias.com/daily-updates/daily-news-analysis/new-criminal-laws-come-into-force
[13] Dablu Kujur v. State of Jharkhand (12 Mar 2024) — Indian Kanoon — https://indiankanoon.org/doc/101705556/
[14] CrPC to BNSS section mapping table — Vakeel360 — https://vakeel360.com/crpc-to-bnss
[16] MoSPI Statistical Year Book India, Ch. 37: Crime Statistics (NCRB definitions, crime heads, IPC/SLL) — https://www.mospi.gov.in/sites/default/files/Statistical_year_book_india_chapters/Crime.pdf
[17] ORF — NCRB's Crime Data Needs a Comprehensive Overhaul (Principal Offence Rule) — https://www.orfonline.org/expert-speak/ncrb-s-crime-data-needs-a-comprehensive-overhaul
[18] ORF — Crime in India: A Critical Review of Data Collection and Analysis — https://www.orfonline.org/research/crime-in-india-a-critical-review-of-data-collection-and-analysis
[19] CHRI — Rape and Rape/Gangrape with Murder in India (Part 1): principal-offence undercounting (1,551 cases) — https://www.humanrightsinitiative.org/download/CHRI-NCRBData-RapeStats-Analysis-Part1-Sep24.pdf
[20] MHA — Inter-Operable Criminal Justice System (ICJS) — https://www.mha.gov.in/en/commoncontent/inter-operable-criminal-justice-system-icjs
[21] eCommittee, Supreme Court of India — ICJS project page — https://ecommitteesci.gov.in/project/inter-operable-criminal-justice-system-icjs/
[22] NAPIX — NIC API eXchange Platform — https://napix.gov.in/
[23] CCTNS Model RFP for SI — Scope of Work Vol.1 (standards table, CAS services) — https://police.py.gov.in/cctns%20with%20link%20adds/Model%20RFP%20for%20SI%20-%20Scope%20of%20Work%20v13%20-%20Vol%201.pdf
[24] PIB (mirror) — CCTNS Digital Police Portal (11 searches/44 reports, search params) — https://pibindia.wordpress.com/2017/10/06/cctns-digital-police-portal/
[25] Karnataka online FIR / e-Lost report (SCRB Bengaluru registration; categories & fields) — https://www.karnataka.com/govt/online-fir-bangalore-and-e-lost-report-app/
[26] Wikipedia — Karnataka State Police (org structure, ranges, stations, SCRB) — https://en.wikipedia.org/wiki/Karnataka_State_Police
[27] KSP district/commissionerate map — https://ksp.karnataka.gov.in/kspmap/en
[28] Delhi Police CCTNS CAS module/topic list (Person/Property Matching, Citizen Services) — https://training.delhipolice.gov.in/PDF/PublicData/EVENTS_20200122170647266.pdf
[KSP] KSP FIR Search portal (district/station/FIR No/year filters) — https://ksp.karnataka.gov.in/firsearch/en
