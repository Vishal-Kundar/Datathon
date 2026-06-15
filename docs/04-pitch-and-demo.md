# Pratibimba Nyaya — Pitch, Verified Results & Demo Script

**Team Aurora · KSP Datathon 2026 · PS2 (AI-Driven Crime Analytics) + conversational layer**

---

## 1. The pitch in three sentences

Karnataka's crime records are dirty, siloed, and Excel-bound, and the AI tools competitors will
demo either *confidently make things up* (the documented ~10% text-to-SQL accuracy on real schemas)
or amplify the bias that got PredPol and ShotSpotter shut down. **Pratibimba Nyaya** is a
Catalyst-native crime-intelligence platform that **never gives a silent wrong answer** — its LLM can
only *pick* from verified analytics templates (it cannot author a query), every answer ships with its
query + source rows + confidence + caveats + a tamper-evident audit reference, and it works
end-to-end in **Kannada**. It serves the SCRB analyst *and* the front-line investigator (a chargesheet
co-pilot that cuts paperwork), with a Fairness Guard that turns the brief's own predictive-risk ask
into a legally-defensible feature.

## 2. Why we win (the differentiators competitors won't have)

1. **Trust Layer on every answer** — verifiable by construction; the antidote to the field's #1
   failure mode (wrong queries that run clean and lie).
2. **Template-anchored NL** — the LLM classifies into ~13 verified templates + fills typed slots; it
   is *structurally incapable* of authoring a bad query.
3. **Working Kannada, end-to-end** — self-hosted AI4Bharat models on Catalyst CPU (most teams skip or
   fake this); UP's CrimeGPT is Hindi lookup-only, TSCOP has no NL.
4. **Officer-burden hero workflow** — a chargesheet co-pilot (canonical accused → prior record →
   co-accused → BNS sections → BNSS limitation clock). Answers the "just another dashboard" objection.
5. **Responsible prediction** — a Fairness Guard that base-rate-normalizes, frames output as
   reported-not-occurred, and *suppresses* caste/religion profiling. The brief asks for prediction;
   we make it defensible.
6. **Dirty-data mastery** — entity resolution over deliberately messy data with a measured accuracy.
7. **100% Catalyst-native** — every component maps to a real Catalyst service within its documented
   limits; the self-hosted Kannada stack on a GPU-less platform is a genuine technical moat.
8. **Court-aware** — hash-chained audit + a BSA §63(4) certificate scaffold (honest: provenance that
   *assists* a certificate, not standalone evidence).

## 3. Verified results (measured on the 60k synthetic dataset — reproducible)

| Capability | Result | How to reproduce |
|---|---|---|
| Entity resolution | **precision 0.957 · recall 0.9995 · F1 0.978**; 694-pair human-review queue | `python3 services/analytics/entity_resolution.py` |
| Criminal network | planted kingpin = **rank #1** by weighted degree; eigenvector isolates the gang | `python3 services/analytics/network.py` |
| Hotspots | DBSCAN recovers the gang-spree cluster; per-capita reorders raw counts | `python3 services/analytics/hotspots.py` |
| NL routing — **real Qwen 2.5 14B on Catalyst QuickML** | **97.6% routing** (EN 96.8% · KN 100%) · 83.6% slot recall · **100% OOS refusal** · confidence calibrated (0.88 correct vs ~0 wrong) on the 41-Q bilingual eval | `python3 nl-routing/run_eval.py --client quickml --url <…>/llm/chat --org <org> --client-id <id> --client-secret <secret>` |
| Emerging trends | red-zone z-score alerts (e.g. Hassan cyber z=3.7) | `python3 services/analytics/trends.py` |
| Fairness Guard | **suppresses** caste/religion breakdowns; flags skew | `python3 services/analytics/pipeline.py` |
| Audit trail | SHA-256 chain `verify()` → intact / tampering-detected | in pipeline demo |
| Web console | `npm run build` ✓ (591 modules) | `cd web && npm run build` |

> Real Qwen routing is now measured (97.6% above, against Qwen 2.5 14B on Catalyst QuickML, IN DC,
> 2026-06-15). Kannada CPU latency and per-hardware figures still come from running
> `services/kannada/benchmark.py` on AppSail. Note KN routing here is raw (no translation step) —
> production routes Kannada through IndicTrans2 first, so the live KN number should track EN.

## 4. The ~6-minute demo script (fail-safe)

> Pre-flight: warm AppSail (run `/warmup` on each Kannada service + a `/health` ping), tether a phone
> hotspot, open the console with **DEMO MODE** available (cached) as the panic path.

1. **(0:00) The problem** — "CCTNS data is dirty and siloed; tools that guess get officers in trouble."
   One line, with the CAG/PredPol facts.
2. **(0:45) Ask, in Kannada (voice)** — speak *"show chain-snatching hotspots in Mysuru last quarter."*
   Transcript-confirm chip → map lights up. **Point at the Trust panel**: the exact query, source
   rows, confidence, and the "reflects REPORTED crime, not where crime occurs" caveat.
   *(If venue voice is slow: the headline question is the pre-cached path; then run ONE live typed
   Kannada question as proof it's real.)*
3. **(1:45) It refuses to guess** — ask *"show crime in Bangalore"* → it asks City/Urban/Rural. "It
   would rather ask than lie."
4. **(2:30) Criminal network** — *"show the network around this gang"* → Cytoscape graph with the
   kingpin highlighted (centrality). "Entity resolution found one real person behind many dirty records
   — F1 0.978."
5. **(3:30) The officer's day** — Chargesheet Co-pilot for a repeat offender: prior record, co-accused,
   IPC→BNS sections, and the **limitation clock** ("20 days to file"). "This is what an IO opens at 11pm."
6. **(4:30) Responsibility** — ask for a caste breakdown → **Fairness Guard suppresses it** on screen.
   Then show the **audit trail: CHAIN INTACT**. "We thought about the harms and the chain of custody."
7. **(5:30) Close** — "Multilingual, verifiable, court-aware, 100% on Catalyst. The SP gets analytics,
   the IO gets time back, and it never lies."

**Panic path:** if anything stalls >8s, switch to the DEMO MODE tab (fully cached, zero network) and
finish the exact same story. A pre-recorded backup video is the final fallback.

## 5. Ethics & law (built in, not bolted on)
Decision-support, not automated decision-making. Spatial output = reported, not occurred. Entity
merges never auto-populate an individual accusatory view without human confirmation (DPDP §8). Sensitive
attributes are excluded from scoring and *suppressed* in breakdowns. Audit is tamper-*evident* and
*assists* a BSA §63(4) certificate (human Part-A/Part-B signatures required) — never claimed as
standalone evidence. Prototype uses synthetic data; real CCTNS/ICJS integration occurs under State
authorisation, in the State's environment.

## 6. What's real today vs. next
**Real & verified:** data generator, analytics brain (ER/network/hotspots/trends/socio/resource),
template-anchored NL + Trust + Fairness + Audit, chargesheet co-pilot, web console (builds), demo mode.
**Wired, needs Catalyst hardware:** Kannada models on AppSail (run `benchmark.py` for latency), Qwen
routing accuracy (run `run_eval.py` on QuickML), Data Store via a ZCQL adapter (swap `db.DataStore`).
