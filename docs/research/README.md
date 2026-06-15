# Research briefs

Verified, cited research feeding the Pratibimba Nyaya data model and entity-resolution engine.
Generated 2026-06-16 via a multi-agent research workflow (per-claim adversarial fact-check; 130 sources).

| Brief | Feeds | Headline takeaways |
|---|---|---|
| [CCTNS schema & Indian police reporting formats](cctns-schema-and-fir-formats.md) | `docs/03-data-model.md` remap; pitch | The real CCTNS schema = NCRB **Integrated Investigation Forms IIF-I…VII**; composite key **District/PS/Year/FIR-No** on all forms; **Major Head / Minor Head** crime taxonomy; **Provisional/Regular criminal No.** ≈ our canonical-entity; CrPC→BNSS (§154→§173, charge sheet §173(2)→§193(3) + e-device chain-of-custody); **Principal Offence Rule** undercount (1,551 rape-murder cases mis-counted) justifies our keep-all-sections design. |
| [Entity resolution for dirty (police) data](entity-resolution-dirty-data.md) | `services/analytics/entity_resolution.py`; metrics | Our design (translit Jaro-Winkler over Soundex, multi-pass blocking, strong-key core, phone-as-suggestion, reversible + human review) is **validated** by the literature. Concrete upgrades: re-derive thresholds as **Fellegi-Sunter weights** + **frequency weighting**; guard **union-find over-merge** ("black hole" clusters); report **Pairs Completeness** + **B-cubed** (not just pairwise F1); **IndicXlit** for translit; fix South-Indian initials/patronymics; DPDP **§8(3)** accuracy duty (§17 exempts police → enforce by design). Deep/LLM matchers give ~no gain on clean structured data → rules win here. |

Each brief ends with an **"Apply to Pratibimba Nyaya"** section of concrete, file-level actions.
