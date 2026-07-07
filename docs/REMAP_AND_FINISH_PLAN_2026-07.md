# Remap & Finish Plan (2026-07-08). PLAN ONLY, pending sign-off.

**Inputs read end-to-end:** official ER PDF (26 defined tables + 2 referenced-but-undefined), official 16-slide PPTX template, all v0.1 code (generator, 11-table store, 13 templates, analytics, web, deploy runbook).
**Deadline:** submission 2026-07-26. **Budget:** 5-7 build sessions after sign-off.

---

## PAGE 1: VERDICT + PLAN SUMMARY

**Verdict: the remap is smaller than it looks, because of one architectural accident in our favor.** Analytics never queries the Data Store live; it runs on a SQLite snapshot pulled at warm-up (`catalyst_loader.py`). That snapshot is a natural adapter seam: the Data Store and generator move to the **official schema unchanged**, and a new ~200-line `schema_adapter.py` derives our existing logical tables (`fir`, `person_raw`, `master_*`) as SQLite views/tables at snapshot time. **All 13 verified templates, the trust/fairness/audit stack, the web console payloads, and the demo cache survive untouched.** The promised "column-map indirection" from docs/03 was never actually built (handlers bake v0.1 names into raw SQL), but the snapshot seam gives us the same outcome one layer down.

**The one real casualty is entity resolution.** The official `Accused` table is name + age + gender + PersonID(A1/A2 sort order) only. Our ER auto-merge structurally *requires* DOB or phone as the second strong key; under the official excerpt it can never auto-merge, and F1 0.978 dies. Recommended fallback (Part 1.4, R1): dual-mode ER that measures and *demos the delta* honestly. This converts the casualty into a Trust-Layer story.

**The three mandatory-path items** are (1) the remap, (2) live Catalyst deployment including the never-deployed Kannada AppSail service (least-known risk: deploy it first), (3) submission package in their template (video is **3 minutes**, not our scripted 6).

### Session budget

| # | Session | Content | Cut-line |
|---|---|---|---|
| S1 | Generator rewrite 1 | Official lookups + masters + Employee/Court/Unit roster, CrimeNo serial engine | MUST |
| S2 | Generator rewrite 2 | CaseMaster/Victim/Accused/Complainant/ActSection/Arrest/Chargesheet emission, dirtiness + gang preserved, ER truth preserved | MUST |
| S3 | Adapter + store | `schema_adapter.py` views, `catalyst_loader` TABLE_COLUMNS, datastore_schema.md + import script for ~30 tables, ER dual-mode run + honest numbers | MUST |
| S4 | New capabilities | Fairness-on-official-columns demo, disposal funnel (cstype A/B/C), CrimeNo lookup template, csdate-anchored clock; io_workload if time | MUST (io_workload = SHOULD) |
| S5 | Deploy | Kannada AppSail FIRST, Data Store import, analytics AppSail, gateway/APIG/web, crons, smoke checklist | MUST |
| S6 | UI revamp | Direction C (hybrid stage/dossier), ~1.5 sessions | Downgrade to Direction B (1.0) if slipping |
| S7 | Freeze support | Re-measure eval numbers, README rewrite, repo scrub, video/PPTX support | MUST (mostly human day) |

Total ≈ 6.5-7 sessions. **Drop order if over budget:** io_workload template → unit-hierarchy full drill → MO mining (keep template on simple keyword match) → UI C→B.

---

## PART 1: SCHEMA DELTA ANALYSIS

### 1.1 Full delta table

**Official = 26 defined tables.** Convention notes: official PKs are INT (`CaseMasterID`); business keys are structured VARCHARs (`CrimeNo`); the doc itself is inconsistent in places (flagged below).

#### Core: incident

| v0.1 `fir` column | Official home | Status |
|---|---|---|
| fir_id | `CaseMaster.CrimeNo` (18-digit structured) + `CaseMasterID` (INT PK) + `CaseNo` (last 9 of CrimeNo) | RENAMED + new format |
| station_id | `CaseMaster.PoliceStationID` FK → Unit | RENAMED (INT) |
| district_id | **absent on CaseMaster** | DERIVED (via Unit.DistrictID, or digits 2-5 of CrimeNo) |
| registered_ts | `CrimeRegisteredDate` (**DATE, no time**) | MAPPED, granularity loss; `InfoReceivedPSDate` (DATETIME) is new |
| event_ts | `IncidentFromDate` / `IncidentToDate` (range) | MAPPED (from-date = event_ts), richer |
| category_id | `CrimeMajorHeadID`→CrimeHead + `CrimeMinorHeadID`→CrimeSubHead | SPLIT into 2-level taxonomy. NB: official `CaseCategory` = FIR/UDR/PAR/Zero-FIR (case *type*), a NEW concept, not our crime category |
| narrative_text | `BriefFacts` (Nvarchar max) | RENAMED |
| narrative_lang | none | DROPPED (derive in adapter if needed) |
| lat, lng | `latitude`, `longitude` | MAPPED (also 1:1 `Inv_OccuranceTime`, see R7) |
| place_text | none | DROPPED |
| mo_text | none | **DROPPED. Breaks `mo_across_jurisdictions`** (see R2) |
| status | `CaseStatusID` FK → CaseStatusMaster | MAPPED (lookup) |
| disposition | `ChargesheetDetails.cstype` A/B/C + `csdate` | MOVED + RICHER (A=chargesheet, B=false case, C=undetected) |
| source_batch / source_record_id | none | KEPT in supplemental (our provenance discipline) |
| data_quality_score | none | KEPT as derived (computed at snapshot) |
| demo_tag | none | KEPT in supplemental |
| (new) | `PolicePersonID` FK → Employee (registering officer), `GravityOffenceID`, `CourtID` | NEW, no v0.1 equivalent |

#### Core: sections

| v0.1 `fir_section` | Official `ActSectionAssociation` | Status |
|---|---|---|
| fir_id | CaseMasterID | RENAMED |
| section_id | ActID → `Act.ActCode` + SectionID → `Section.SectionCode` | SPLIT (act + section). NB: official declares ActID/SectionID as INT FKs pointing at VARCHAR PKs; we adopt the VARCHAR codes and flag the inconsistency |
| is_primary | ActOrderID / SectionOrderID | MAPPED (order 1 = primary) |

#### Core: persons. v0.1 `person_raw` (one table, `role` enum) splits into THREE role tables

| v0.1 `person_raw` column | Victim | Accused | ComplainantDetails |
|---|---|---|---|
| name | VictimName | AccusedName | ComplainantName |
| age_stated | AgeYear | AgeYear | AgeYear |
| gender | GenderID (lookup, **no master table defined**, R6) | GenderID | GenderID |
| dob | none | **none** | none |
| phone_masked | none | **none** | none |
| gov_id_masked | none | **none** | none |
| address_text | none | **none** | none |
| alias_text / name_translit | none | **none** | none |
| occupation | none | none | OccupationID FK → OccupationMaster |
| sensitive_attrs (quarantined json) | none | none | **CasteID FK → CasteMaster + ReligionID FK → ReligionMaster, first-class columns** |
| (new) | VictimPolice flag | PersonID ("A1,A2..." sort), + `ArrestSurrender` event table (date, type, place, IO, court, IsAccused, IsComplainantAccused) | (multiple complainants allowed per case) |

The Accused column poverty is the ER kill-shot (R1). The Complainant caste/religion columns are the Fairness Guard upgrade (Part 2.1).

#### Masters and lookups

| v0.1 | Official | Status |
|---|---|---|
| master_district (VARCHAR ids 'BLR-U', region, range, centroids) | `District` (INT id, name, StateID, Active) + `State` | MAPPED; **centroids DROPPED → supplemental** (maps need them); region/range dropped |
| master_police_station (lat/lng, strengths, jurisdiction) | `Unit` (TypeID→UnitType, ParentUnit self-ref, State/District FKs) | MAPPED; **lat/lng DROPPED → supplemental** (maps die without them); **strengths DROPPED → derive staffing = COUNT(Employee per Unit)**; UnitType (hierarchy) is NEW |
| master_crime_category (flat, 15) | `CrimeHead` (group) + `CrimeSubHead` (specific) + `CrimeHeadActSection` (head↔sections map) | SPLIT into 2-level + mapping table; is_heinous ≈ `GravityOffence` lookup |
| master_statute_section (IPC↔BNS map, limitation_days, cognizable) | `Act` + `Section` (flat, no mapping, no limitation) | MAPPED for act/section; **ipc/bns_equivalent + limitation_days + cognizable have NO official home → supplemental table** (feeds BNS assistant + BNSS clock) |
| master_socioeconomic | none | **NO equivalent → keep as supplemental**, rekeyed to official DistrictID |
| (none) | `Employee` (KGID, rank, designation, unit, DOB...), `Rank`, `Designation`, `Court`, `CaseCategory`, `GravityOffence`, `CaseStatusMaster`, `CasteMaster`, `ReligionMaster`, `OccupationMaster`, `UnitType` | ALL NEW; generator must produce every one |
| link_edge, canonical_entity, entity_alias, _validation_entity_truth | none | OURS (derived analytics layer), kept; edge derivation changes (R1) |
| (referenced, undefined) | `Inv_OccuranceTime` (1:1 CaseMaster), `inv_arrestsurrenderaccused` (junction) | Official doc defines neither's columns (R7) |

**Data Store table count: ~26 official + ~6 supplemental/derived ≈ 32** (vs 11 today). All under the ZCQL 20-column SELECT cap (CaseMaster widest at 17 + 4 system = 21, so explicit column lists remain mandatory; already our pattern).

### 1.2 Blast radius (every file, and the per-template proof)

Under the recommended adapter strategy (1.3), the blast is concentrated in the data layer:

| File | Impact |
|---|---|
| `data-generator/generator.py` (585) | **REWRITE** (the single biggest item): emit ~26 official tables; CrimeNo serial engine keyed (station, category, year); Employee roster + IO assignment; ChargesheetDetails with A/B/C + csdate; ArrestSurrender; complainant caste/religion/occupation; keep dirtiness knobs, planted gang, ER ground truth |
| `data-generator/reference_data.py` (284) | EXTEND: 4-digit district/unit INT ids, unit hierarchy + UnitType, ranks/designations, caste/religion/occupation masters (neutral priors, R10), courts, CrimeHead/SubHead taxonomy, CaseCategory + Gravity lookups |
| `services/analytics/schema_adapter.py` | **NEW (~200 lines)**: SQLite views/CTAS deriving `fir`, `fir_section`, `person_raw` (UNION of 3 role tables), `master_*` from official tables + supplementals; computes data_quality_score + district_id; MO extraction (R2) |
| `services/analytics/catalyst_loader.py` | REWRITE `TABLE_COLUMNS` for ~32 tables; call adapter after snapshot |
| `services/analytics/db.py` | Update QUERYABLE_TABLES + type affinities; local path calls the same adapter |
| `deploy/datastore_schema.md`, `import_datastore.sh`, `export_er_csv.py` | REGENERATE for ~32 tables |
| `services/analytics/entity_resolution.py` | Dual-mode feature sets + re-tuned merge rules + two eval runs (R1) |
| `services/analytics/officer_workflow.py` | Small: clock reads adapter view + supplemental limitation days; NEW csdate comparison (filed late/on-time); co-accused via Accused |
| `services/analytics/fairness.py` | Small: sensitive dims align to CasteMaster/ReligionMaster names; suppression now fires on real columns |
| `services/analytics/query_engine.py` | 2 handler touches (see proof below); +2-3 new handlers (Part 2) |
| `nl-routing/templates.json` + eval set | Slot vocab updates (category = CrimeHead/SubHead names); +2-3 new templates + eval Qs; re-run QuickML eval for honest post-remap numbers |
| `services/analytics/build_demo_cache.py` | Re-run (mechanical) |
| `web/` | Near-zero under adapter (payload shapes unchanged); CrimeNo shows up as the id for free; UI revamp is a separate track (Part 3) |
| `functions/gateway`, `services/kannada` | Untouched by remap |
| `trust.py`, `audit.py`, `pipeline.py`, `network.py`, `hotspots.py`, `trends.py`, `socioeconomic.py`, `textmatch.py` | **Untouched** (they read the logical views) |

**Per-template proof ("assume every one is touched; prove otherwise")** — 13 current templates:

| Template | Verdict under adapter | Why |
|---|---|---|
| crime_count | UNTOUCHED | reads `fir` view (count/filters) |
| hotspot_by_area_time | UNTOUCHED | lat/lng on CaseMaster; district via view |
| crime_trend_over_time | UNTOUCHED | event_ts := IncidentFromDate in view |
| emerging_trend_alert | UNTOUCHED | same series, same math |
| top_sections_by_station | UNTOUCHED | `fir_section` + `master_statute_section` views (Act+Section+supplemental map) |
| victim_offender_demographics | HANDLER TWEAK (small) | roles come from 3-table UNION view; occupation exists only for complainants; GenderID decoded in view. Age uses AgeYear directly |
| station_resource_load | UNTOUCHED (view does the work) | view exposes `current_strength` := COUNT(Employee WHERE UnitID=unit); handler unchanged |
| socio_economic_correlation | UNTOUCHED | supplemental socio table rekeyed in view |
| co_offender_network | UNTOUCHED handler; EDGE REBUILD upstream | link_edge derivation changes: co-accused (same CaseMaster) + co-arrest (ArrestSurrender) + co-location stay; **shared_phone edges die** in official-only mode (R1) |
| mo_across_jurisdictions | ADAPTER WORK (R2) | no mo_text; view derives it by mining BriefFacts |
| repeat_offender_profile | UNTOUCHED | person_raw view roles |
| bns_section_lookup | UNTOUCHED | statute view includes supplemental IPC↔BNS map |
| OUT_OF_SCOPE | UNTOUCHED | n/a |

Net: 11 of 13 untouched, 1 small tweak, 1 adapter-fed. That is the entire payoff of the strategy choice.

### 1.3 Remap strategy: recommendation

**Recommended: (b) Official-schema store + adapter at the snapshot seam.**
Generator emits official shape → Data Store holds official shape (judge-visible, claim is real) → snapshot pulls official tables → `schema_adapter.py` derives the logical tables the verified engine already runs on. Trust panel gains one "schema lineage" line per answer (e.g. `fir ← CaseMaster ⨝ Unit ⨝ CrimeSubHead`), which turns the adapter into a demo asset instead of a secret.

| Option | Cost | Risk | Why / why not |
|---|---|---|---|
| (a) Big-bang rewrite of every handler to official names | ~3 sessions | HIGH: every SQL string, test, chart key and the demo cache shifts; regression surface = the whole verified engine 18 days out | Only benefit is provenance strings showing official table names; the lineage line buys that for 1% of the cost |
| **(b) Adapter at snapshot (recommended)** | **~1 session adapter + generator cost (shared by all options)** | LOW: verified engine runs byte-identical on adapted views; failures localize to the adapter | Deployed Data Store is genuinely official-schema; templates/tests/UI survive |
| (c) Regenerate-only (generator emits both shapes; analytics keeps reading v0.1 CSVs) | ~1.5 sessions | MEDIUM + a credibility hole | The deployed official tables would never actually feed analytics; dual artifacts drift. Reject |

### 1.4 Risk register

| # | Risk | Sev | Mitigation |
|---|---|---|---|
| R1 | **ER signal collapse.** Official Accused = name/age/gender only. Our auto-merge requires ≥2 strong keys (name + DOB) or very-high name + gender + (phone or DOB). Both second keys are gone: F1 0.978 is unreproducible on the official excerpt, shared_phone network edges die, canonical identity in the co-pilot weakens | **CRITICAL** | **Dual-mode ER.** Mode A "official-excerpt-only": name+age+gender (+ Indic normalization), strict thresholds, measure and publish the honest (much lower) number. Mode B "CCTNS-realistic": supplemental `accused_extension` table (AccusedMasterID, father_name, address, phone_masked, dob) clearly labeled as fields real CCTNS person records carry that the released excerpt omits (our own research brief `docs/research/cctns-schema-and-fir-formats.md` documents this). Demo the DELTA on stage: "on the excerpt alone, safe auto-merge collapses; with fields CCTNS actually captures, F1 0.978. Data completeness is a policy lever." Honest, and it feeds the Trust-Layer brand. Needs sign-off (Q2) |
| R2 | `mo_text` has no official home; MO template breaks | MEDIUM | Generator writes MO phrasing naturally inside BriefFacts (it already writes narrative); adapter mines it back out (keyword/pattern pass at snapshot). Template survives, and "MO mined from narrative" is more impressive than a column read. Fallback: retire the template (12 verified > 13 with one broken) |
| R3 | Official Unit/District carry **no coordinates**; every map dies | HIGH (trivial fix) | Supplemental geo table (UnitID→lat/lng, DistrictID→centroid), clearly marked. No way around it; the official schema simply has no geo for units |
| R4 | No staffing columns on Unit | LOW | Staffing := COUNT(Employee) per Unit (Employee table is official). Resource template survives via the view |
| R5 | CrimeRegisteredDate is DATE (no time) | LOW | BNSS clock is day-granularity anyway. InfoReceivedPSDate keeps a DATETIME if needed |
| R6 | GenderID has **no master table** in the official doc | LOW | Ship our own 3-row lookup (M/F/T per the doc's own text), marked as an assumption |
| R7 | `Inv_OccuranceTime` and `inv_arrestsurrenderaccused` are referenced in the relationship matrix but never column-defined; Inv_OccuranceTime looks redundant (CaseMaster already has incident dates + lat/long) | LOW | Skip both; note the gap in the PPTX/README ("implemented to the released definitions"). Optionally ask organizers (Q7) |
| R8 | ActID/SectionID typed INT but point at VARCHAR PKs (doc inconsistency) | LOW | Adopt VARCHAR ActCode/SectionCode as the join keys; note it |
| R9 | Snapshot warm-up grows: ~32 tables, ~450k rows, ≈1,500 paged ZCQL calls (vs ~640 today) → warm-up maybe 4-8 min | MEDIUM | Keep-warm cron already planned (every 4 min); warm-up happens once per instance; DATA_SOURCE=sqlite baked image remains the demo-day fallback; measure in S5 |
| R10 | Generating caste/religion data is itself ethically loaded | MEDIUM | Generator draws caste/religion INDEPENDENT of crime attributes (neutral priors, zero planted correlation) and documents that in the generator README. The Fairness Guard demo needs the attribute to exist, not to correlate. Any observed skew in demos is then reporting-volume only |
| R11 | Timeline: remap + first-ever cloud deploy + UI revamp + video inside 18 days / 5-7 sessions | HIGH | Deploy Kannada FIRST (least-known); freeze dates (Part 4.3); drop order pre-agreed (Page 1) |

---

## PART 2: NEW CAPABILITIES THE OFFICIAL SCHEMA ENABLES

Ranked against the 18-day wall. **MUST = in the build. SHOULD = if S4 has room. WON'T = named and cut.**

### MUST

**2.1 Fairness Guard, upgraded to headline feature.**
What: ComplainantDetails carries CasteID + ReligionID as first-class FK columns. The demo changes from "we quarantined a synthetic json column" to "**the official data model itself contains caste and religion; here is the platform refusing to profile on them.**" Live moments: (i) ask a caste-breakdown question in Kannada → suppression card with the plain-language reason + audit entry marked `fairness_action=suppressed`; (ii) hotspot answer showing raw-vs-per-capita reordering (base-rate normalization). Why judges care: it is the sharpest differentiator we own, it is now anchored in *their* schema, and every competitor with text-to-SQL will happily GROUP BY CasteID if asked. Cost: **~0.25 session** (fairness dims already wired; generator emits the columns; one demo-cache entry + one eval question EN/KN). Cut-line: never.

**2.2 Chargesheet / disposal analytics (cstype A/B/C).**
What: new template `disposal_funnel`: registered → chargesheeted (A) vs false-case (B) vs undetected (C), per district/station/crime-head/period, with rate views (chargesheet rate, false-case rate). Plus the co-pilot's BNSS clock anchors on real `csdate` (filed on-time/late vs the limitation deadline, not just a countdown). Why judges care: disposal rate is an actual KSP/SCRB KPI; A/B/C is their own vocabulary; no other analytics view we have speaks "outcome". Cost: **~0.5 session** (adapter exposes ChargesheetDetails; 1 handler + template + eval Qs; funnel renders on the existing ECharts path). Cut-line: keep the funnel, drop per-officer splits (see 2.5).

**2.3 Structured CrimeNo intelligence.**
What: (i) generator maintains genuine per-(station, category, year) serial counters so every CrimeNo validates; (ii) parser utility (category/district/station/year straight from the number); (iii) new template `fir_lookup`: "show me FIR 10443000620260000 1" → the exact case card with provenance. Why judges care: their own ID format resolving live is instant credibility; makes NL answers spot-checkable ("show me the FIR" is the natural follow-up to any count). Cost: **~0.25 session**. Cut-line: never (generator part is mandatory anyway).

### SHOULD

**2.4 Unit hierarchy roll-ups.** ParentUnit + UnitType.Hierarchy enable station → circle/SDPO → district → state drill everywhere. Today we already do station↔district; the adapter can materialize a unit-closure table cheaply. Proposal: wire ONE surface (hotspot drilldown gains a "level" step) rather than "everywhere". Cost: ~0.5 session. Judges care mildly (matches their org chart); cut first if S4 overruns.

**2.5 IO workload views.** Employee + CaseMaster.PolicePersonID + ArrestSurrender.IOID + ChargesheetDetails.PolicePersonID = caseload per IO, open-case ageing, chargesheets filed. Framed strictly as **workload support** (aggregate, no ranking language, no outcome-rate-per-officer). Ethics stance stands: officer *scoring* invites the same fairness critique we aim at others. New template `io_workload` behind the individual-impact firewall (human-confirm gate). Cost: ~0.5 session. Demo value: real ("SHO sees who is drowning"), but below 2.1-2.3.

### WON'T (named, with the trigger that would revive them)

- **Arrest/surrender analytics** (arrest lag, surrender mix): real data exists but low demo yield. Revive if a judge question bank suggests it.
- **Court-stage analytics**: CourtID exists but no hearing/disposal-in-court events in the schema; nothing to analyze.
- **Gravity-based prioritization**: a WHERE clause, not a feature.
- **`inv_arrestsurrenderaccused` junction semantics**: undefined in the doc (R7).
- **QuickML RAG over SOP PDFs, SmartBrowz court-PDF export**: from the old plan's leftovers; they compete with mandatory-path sessions and neither is needed by the 3-minute video. PII redaction survives only as the cheap regex pass over BriefFacts leaks (the generator plants them; ~30 lines, part of S4 if time, else cut).
- **Template count 13→30**: replaced by honesty. Post-plan catalog lands at **16-17 verified templates** (13 + disposal_funnel + fir_lookup + io_workload?). The README's "~25-30" claim gets corrected; "every template verified" beats "thirty templates" (Q5).

---

## PART 3: UI REVAMP (boss verdict: current UI is boring)

Current state, honestly assessed: clean light SaaS panel (Inter, one blue accent, three tabs, cards). Competent, forgettable, reads "admin template", the Trust Layer is a paragraph inside a card rather than the product's face, and nothing on screen says Kannada or police.

Shared constraints for all directions: Trust Layer becomes *visible identity*; bilingual identity is loud (self-hosted **Noto Sans Kannada** woff2, no CDN, verify glyph rendering in the header/answer/map contexts); motion only where it carries meaning and always behind `prefers-reduced-motion`; must read on a washed-out venue projector AND in a compressed screen-recording.

### Direction A: "Command Post" (full dark ops console)
Layout: full-bleed dark MapLibre canvas IS the app; left icon rail (Ask / Co-pilot / Audit / Alerts); answers slide in as a right drawer; top edge runs a live FIR ticker (synthetic feed replay: "20:14 · Zero FIR · Hubballi · snatching"). Palette: deep navy `#0B1220`, steel panels `#141D2E`, KSP gold accent, signal red/amber for hotspots and alerts. Type: IBM Plex Sans + Plex Mono for queries/hashes + Noto Sans Kannada. Hero screen: statewide dark map, red-zone pulses, a floating Ask bar bottom-center ("ಕೇಳಿ / Ask the record"). Screenshot-that-wins: Karnataka at night, three pulsing hotspots, a suppression card glowing violet with the shield icon, CHAIN INTACT badge in the corner.
Cost: **~2 sessions** (layout rebuild + dark basemap + ticker + all component re-skins). Risks: dark UIs wash out worst on cheap projectors; dense dark panels photograph muddy in a compressed video; biggest rebuild of the three.

### Direction B: "State Briefing" (light, editorial, confident; the cheap strong option)
Keep the light architecture, replace the personality: warm paper canvas, ink text, one authoritative accent (deep indigo or KSP maroon), display serif (Fraunces/Source Serif) for answer headlines with Noto Sans Kannada pairing, and the Trust Layer redesigned as an **evidence receipt**: a stamped-document-styled ledger column (query in mono, source rows, a confidence meter drawn like a rubber stamp, audit hash as a perforated tear-line footer). Bilingual wordmark ಪ್ರತಿಬಿಂಬ ನ್ಯಾಯ large in the header. Hero: the answer as a typed official brief. Screenshot-that-wins: a Kannada question answered as a stamped brief with the receipt column.
Cost: **~1 session** (restyle + one new component). Risks: may still read "light dashboard" to a boss who wants drama; least map-forward.

### Direction C: "Control Room Hybrid" (RECOMMENDED)
The thesis: **the state is dark; the verified answer is printed light.** Left ~60% is a dark stage (map, network graph, FIR ticker, alert pulses); right side docks light "dossier" cards (answers, co-pilot packet, audit) styled like printed briefs. The contrast is the identity and it solves the projector problem: everything that must be *read* sits on light cards; everything that must *impress* sits on the dark stage. Every answer card opens with a **verification strip**, the brand element: `template · exact-query chip · n=rows · confidence bar · audit#hash`, then the schema-lineage line from Part 1.3. Kannada toggle in the header switches the whole chrome (buttons, labels), not just answers. Motion: map pulse on new alerts + ticker only, both reduced-motion-aware. Hero: Ask in Kannada → stage lights the Mysuru map, dossier card slides in with the receipt strip. Screenshot-that-wins: kingpin network glowing on the dark stage; light dossier reading "1 person, 14 records, ER F1 0.978"; violet suppression shield on the adjacent card.
Cost: **~1.5 sessions** (stage/dock layout + card system + strip component + dark map style; charts/graph libs already themed per-component). Risk: two visual grammars must be disciplined or it looks like two apps; the strip component is the glue.

**Recommendation: C.** It gives the boss the control-room drama, keeps judge-readable light surfaces, and makes the Trust Layer the literal face of every answer. Fallback under schedule pressure: B (1 session) delivers the receipt identity without the stage.

---

## PART 4: DEPLOYMENT + SUBMISSION COMPLIANCE

### 4.1 Catalyst deploy plan (order = risk order)

0. Pre-flight: credits claimed, payment method set (first Dev→Prod grants the $250 wallet), `catalyst login` on IN DC, gh/repo hygiene.
1. **Kannada AppSail first** (never deployed = least-known; now mandatory-path). Build lean per-role images per `services/kannada/README.md` ([mt,ner] then [asr], [tts]); deploy [mt,ner] and run `benchmark.py` against the live host. **Decision gate (pre-agreed, Q4):** if the live voice round-trip blows the demo budget, live path = typed Kannada (MT is fast), voice = pre-cached flourish in the video. AppSail caps respected: 4 services total (analytics, kn-mt-ner, kn-asr, kn-tts) under the 5-service cap, each ≤2048 MB, models baked, lazy-load in background thread.
2. Data Store: create ~32 tables per the regenerated `datastore_schema.md`; `--production` imports (dev cap is 5k rows); verify CaseMaster ≈ 60k, person tables ≈ their counts, spot-check a CrimeNo parse.
3. Analytics AppSail: cross-build amd64, deploy, `DATA_SOURCE=datastore`; watch first warm-up (R9: expect minutes; capture the timing for the perf slide). Flip QuickML env (`QWEN_URL`, org, self-client creds) → `/health` shows `router:"qwen"`.
4. Gateway function + APIG rule (`/api/* → gateway`), web client build with `VITE_API_BASE`, deploy client. Keep-warm crons per AppSail service (4-min cadence), re-created in Production after promotion (prod resource creation is read-only; configure in Dev, promote).
5. Re-run measured numbers against the LIVE stack: `run_eval.py` (QuickML routing, post-remap templates), `benchmark.py` (Kannada latencies), ER both modes; these feed the PPTX performance slide and README.

**Smoke-test checklist (every judge-facing path):** /health ready on all 4 services after cold start; /ask EN and KN typed; voice round-trip (or its fallback); disambiguation ("show crime in Bangalore"); suppression (caste breakdown ask); co-pilot with CrimeNo + csdate clock; audit CHAIN INTACT; a cold-start after 10 idle minutes (does keep-warm actually hold it); the web app from a phone on mobile data (judges will).

**Demo-day fallback story:** DEMO MODE (cached, network-optional) is rebuilt post-remap and rehearsed; the baked-SQLite analytics image (`DATA_SOURCE=sqlite`) exists as the deep fallback if Data Store snapshotting misbehaves live; pre-recorded video is the last resort. Panic path stays "if anything stalls >8s, switch tabs, same story."

### 4.2 Submission checklist (mapped to slide 13 + guidelines)

- **Public GitHub repo.** Scrub before flipping public: (i) secrets grep (no tokens are committed today; re-verify), (ii) RUNBOOK carries the real Catalyst project ID + org ID: harmless-looking but decide deliberately (Q6), (iii) competitive-tone pass: README/pitch say "every other team will demo a chatbot that lies"; fine for an internal doc, sharp-elbowed if judges read the repo. Recommend one tone pass on README + docs/04 (keep the substance, drop the trash talk), (iv) REPO_REPORT.md (internal artifact) removed, (v) the official PDF/PPTX inputs stay OUT of the repo (their confidential marking) unless organizers say otherwise.
- **README rewrite for judges:** what it is (3 lines), deployed link first, quickstart, architecture diagram, verified-numbers table (post-remap honest numbers incl. both ER modes), template catalog count corrected, ethics stance.
- **Demo video: 3 minutes** (slide 13 says so; our current script is ~6). Cut plan: 0:00 problem (20s) → 0:20 Kannada ask, voice or typed, map + Trust receipt visible (40s) → 1:00 it refuses to guess: disambiguation (15s) → 1:15 network + ER delta line (30s) → 1:45 co-pilot: CrimeNo, priors, BNSS clock on csdate (30s) → 2:15 **Fairness suppression on the official caste column + CHAIN INTACT** (30s) → 2:45 close: "official schema, live on Catalyst, never a silent wrong answer" (15s). Record against the DEPLOYED link, not localhost.
- **PPTX in their 16-slide template** (do not restyle their skeleton): 1 team/PS · 2 solution brief · 3 opportunities/differentiators/USP (trust layer, Kannada, fairness-on-their-schema) · 4 feature list (by PS2 family + officer workflow) · 5 process flow (question → route → verify → fairness → trust → audit) · 6 wireframes = new UI screenshots · 7 architecture (the README diagram, redrawn clean) · 8 technologies · 9 **Catalyst services enumerated**: Data Store, AppSail ×4, Serverless Functions, API Gateway, Web Client Hosting, QuickML, Cron, Authentication · 10 cost estimate: wallet/credit math per service (optional but we have real numbers) · 11 snapshots · 12 performance/benchmark: routing % (live QuickML), ER dual-mode table, Kannada latencies, warm-up + cold-start timings · 13 the three links · 14 future: RAG/SOP assistant, court-PDF, real CCTNS integration under State authorisation.
- **All links verified accessible** from incognito + a non-team network + a phone before submission. Disqualification is explicit on this.

### 4.3 Backwards timeline from Jul 26

| Date | Milestone |
|---|---|
| Jul 8-9 | Sign-off on this plan → S1-S2 (generator + reference data) |
| Jul 10-12 | S3 adapter + store + ER dual-mode; S4 new capabilities |
| Jul 13-15 | S5 full Catalyst deploy (Kannada first); measured numbers captured |
| Jul 16-18 | S6 UI revamp (direction locked at sign-off) |
| Jul 19-20 | Buffer + demo-cache rebuild + rehearsal against live stack |
| **Jul 21** | **Deploy-complete freeze** (no schema/feature changes after) |
| Jul 22 | Video day (3-min cut) + PPTX filled |
| **Jul 23** | **Internal freeze: full submission package assembled, repo public, links tested** |
| Jul 24-25 | Slack for re-shoots/fixes; submit HERE, not on the 26th |
| Jul 26 | Official deadline (buffer only) |

Fits 5-7 sessions **only if** the drop order (Page 1) is exercised without debate when a session overruns. The two schedule killers to watch: Kannada AppSail surprises (that is why it deploys first) and UI scope creep (that is why the C→B downgrade is pre-priced).

---

## SIGN-OFF QUESTIONS

1. **Remap strategy:** approve option (b), official-schema Data Store + `schema_adapter.py` at the snapshot seam, with the "schema lineage" line added to the Trust panel? (Alternative (a) big-bang rewrite is priced at ~3 sessions + high regression risk.)
2. **ER fallback:** approve dual-mode ER: honest low number on the official excerpt + supplemental `accused_extension` (father name/address/phone/dob, labeled as real-CCTNS fields the excerpt omits) restoring F1 0.978, with the delta demoed on stage? Or official-excerpt-only (accepting a weak ER story)?
3. **UI direction:** C (dark stage / light dossier, ~1.5 sessions) recommended. A (full dark, ~2), B (editorial light, ~1). Pick one; C auto-downgrades to B if the schedule slips (pre-approve that too?).
4. **Kannada voice fallback:** pre-approve the decision gate: if live AppSail voice round-trip is over budget, demo-live = typed Kannada, voice = pre-cached in video?
5. **Template honesty:** freeze the catalog at ~16-17 verified templates and correct the README's "~25-30" claim?
6. **Public repo scrub:** approve the tone pass on README/docs (drop the "other teams lie" framing), removal of internal artifacts, and confirm whether the Catalyst project/org IDs in RUNBOOK.md may stay public or get scrubbed?
7. **Organizer questions:** want me to draft a short query to organizers about the two undefined tables (`Inv_OccuranceTime`, `inv_arrestsurrenderaccused`) and whether official master data (districts/units/heads) will be provided, or do we ship on documented assumptions (R6-R8)?
8. **Budget:** confirm the ~6.5-7 session plan with the stated drop order (io_workload → hierarchy drill → MO mining simplification → UI C→B)?
