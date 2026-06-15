> **Research brief — generated 2026-06-16** via a 22-agent verified-research workflow (10 angles, 130 sources, each load-bearing claim adversarially fact-checked). A well-cited starting point, not gospel — confidence levels and gaps are flagged inline.

# Entity Resolution Techniques for Dirty (Police) Data

## Executive summary

Entity resolution (ER) — deciding when two records describe the same real person — is the analytical core of Pratibimba Nyaya: it is what lets one offender's many `person_raw` rows collapse into a single `canonical_entity`. The canonical literature strongly **validates** the project's current design instincts: transliteration-normalized Jaro-Winkler over English Soundex, multi-pass blocking, a deterministic strong-key core inside a fuzzy outer layer, phone-as-suggestion-only, reversible merges, and a human-review queue all map cleanly onto established record-linkage theory [1][3][11]. The measured pairwise F1 of 0.978 is, in headline terms, competitive with state-of-the-art deep matchers on *clean structured* benchmarks (Ditto reaches 98.99 on DBLP-ACM) [13], and the literature is explicit that deep learning offers **almost no gain** on clean structured records with strong keys like name+DOB — it only wins decisively on textual/dirty data [14][15]. That is the central justification for staying rules+similarity on a CCTNS-like schema.

Three concrete gaps remain, all defensible to fix: (1) the ad-hoc thresholds and "≥2 strong keys" rule should be re-derived as **Fellegi-Sunter match weights** with frequency adjustment; (2) the union-find clustering risks **over-merge** ("cluster collapse") and needs a guard plus a cluster-level metric; (3) the **pairwise-only** evaluation overstates quality and should be supplemented with B-cubed. This report sets out the theory, the dirty-data realities, the tooling landscape, and a specific action list.

## 1. The probabilistic foundation: Fellegi-Sunter

The canonical probabilistic framework is the Fellegi-Sunter (FS) model, which scores each record pair using three parameters: **λ** (prior probability a random pair matches), **m** = P(observed field agreement | the pair is a true match), and **u** = P(observed agreement | the pair is a non-match) [1][16]. Each field contributes an additive log-likelihood weight — agreement weight = log₂(m/u), disagreement weight = log₂((1−m)/(1−u)) — and the total pair weight is their sum plus a prior term log₂(λ/(1−λ)) [1][2]. Weights convert directly to probabilities: weight 0 → 50%, +4 → ~95%, +7 → ~99% via Pr(match)=2^w/(1+2^w) [1].

This matters for Pratibimba Nyaya because the current `_score` function is, in effect, a **hand-tuned deterministic FS**: the "≥2 strong keys" count is a coarse, unweighted substitute for an additive weight sum. Reframing it as FS gives three things the heuristic lacks:

- **A principled threshold derivation.** FS uses *two* thresholds — above an upper cutoff T_μ a pair is auto-linked, below a lower cutoff T_λ it is a non-link, and the band between is a **clerical-review region** [4]. This is *exactly* the project's auto-merge / human-review / no-merge split, but with a textbook justification rather than magic numbers. Thresholds are chosen by plotting the match-weight histogram, which is expected to be **bimodal**, and placing the cutoff in the trough between the match and non-match peaks [5]. The project can present NAME_STRONG/NAME_AUTO/REVIEW_LOW as exactly this histogram trough.
- **The rigorous reason phones are weak.** The **u-probability** captures chance agreement: high-cardinality fields (DOB, ~10,000+ distinct values) get low u and strong weight, while low-cardinality or widely-shared fields get high u and weak weight [9][12]. A shared phone in India is high-u and therefore inherently low-weight — this is the *derivation* of "suggestion-only," not just an intuition [12]. Adopting FS would let phone contribute a small principled positive weight instead of a hard binary flag.
- **Parameter estimation without labels.** m and u can be estimated unsupervised via **Expectation-Maximization** (treating match status as a latent variable) [6][16]. Because the project has 60k synthetic FIRs *with ground truth*, it can instead estimate m/u **supervised** — a stronger, more defensible path than EM.

**Frequency-based weighting** (Winkler) is the single highest-value technique the code lacks: agreement on a rare value is far less likely by chance than agreement on a common one, so a rare surname should outweigh a common one [7][8]. This directly addresses precision on India's skewed name distribution — matching "Manjunath" or "Gowda" should count for less than a rare name. **Caveat (contested):** the claim that frequency weighting yields the *largest* gains on poorly-discriminating fields is directionally supported but not guaranteed; Winkler/Yancey note situations where relative frequency does *not* improve matching [8]. Treat any F1 lift as a hypothesis requiring an ablation, not a sourced fact.

## 2. Name matching for Indic data

Christen's authoritative ICDM survey (~20 techniques, four large name datasets) concludes verbatim that "**pattern matching clearly outperform phonetic encoding techniques**" and that "there is no single best name matching technique" — the type of data must drive the choice [3]. Soundex is "based on English language pronunciation," and "most techniques... have been developed mainly with English in mind" [3]. This squarely validates the project's translit-normalized Jaro-Winkler choice and its rejection of English Soundex. (Note: `entity_resolution.py` line 22 imports `soundex` but never uses it as a merge/blocking key — the design is safe, but the dead import should be removed for cleanliness.)

The romanization problem the code normalizes is real and quantified: Google's Dakshina dataset covers 12 South Asian languages including Kannada, and single-word Latin→native transliteration is **hard** — one spoken Kannada name has many valid romanizations [4-name]. *(Correction folded in: the earlier "WER ~58%" figure was wrong — that ~58% is word-level **accuracy**, i.e. WER ~34-42%; and the language set includes Sinhala, not Nepali.)* The qualitative point stands regardless.

The Jaro-Winkler parameterization the code relies on is standard and correct: sim = Jaro + L·p·(1−Jaro), prefix length L capped at 4, prefix scale p=0.1 (≤0.25), window = ⌊max(|s1|,|s2|)/2⌋−1 [11]. Christen's caution that the *simple* Phonex beat the more complex Phonix/Double-Metaphone "despite their larger number of transformation rules" [3] is a warning against over-engineering the regex translit table.

**Concrete Indic upgrades:** (a) **AI4Bharat IndicXlit** (Aksharantar, EMNLP-Findings 2023; 11M params, 21 languages, "improves accuracy by 15% on the Dakshina test set," pip `ai4bharat-transliteration`) can replace hand-written translit rules to canonicalize Kannada romanizations [IX]. (b) **libindic-soundex / indic-soundex** are pip-installable Indic phonetic encoders that handle aspirated consonants (bh/dh/gh), compounds (ksh/gy), v/w and f/ph, and cross-script comparison — usable purely as a **blocking signal**, never a precision claim (they publish no accuracy evaluation) [LS]. (c) A documented **landmine**: in Karnataka/Tamil Nadu many people have no fixed surname and use a father's-name *initial* (e.g. "H. D. Kumaraswamy", where H=village, D=father) [FS]. The code's first-token/last-token `_split_name` and 4-char surname blocking key (`ns[:4]`) **mis-handle initials and patronymics** — a real, citable weakness to fix or caveat.

## 3. Blocking: efficiency without silently capping recall

The canonical pipeline is **Blocking → Matching → Clustering** [12]. Without blocking, comparisons grow as n(n−1)/2 — Splink notes 1M records would need ~500 billion comparisons [Sp-block]. The project's `_blocking_keys` (norm-prefix canopy + phone canopy, compare if *any* key is shared) is a discrete-key instance of **canopy clustering** (McCallum et al., two thresholds t1≥t2) [Can].

Blocking quality must be reported with the **standard triad**: Reduction Ratio (efficiency), Pairs Completeness (= blocking **recall**), and Pairs Quality (= blocking precision) [10]. The project currently reports only final F1 and comparison count; it should report **Pairs Completeness** to *prove* its blocking did not silently cap recall — this is the single number that retires the "did your blocker throw away true matches?" objection.

A documented vulnerability: a fixed **norm-prefix** block (`nf[:4]+ns[:4]`) is sensitive to first-character drift. The textbook robustness fix is the **Sorted Neighbourhood Method** (sort by a key, slide a window) or multiple sort keys, which tolerate first-character errors a prefix block cannot [Bin]. (This rationale is the project's own analysis, not a verbatim survey quote.) If recall on heavily-drifted names ever becomes a concern, **DeepBlocker** (self-supervised, top-K nearest-neighbour on embeddings, no labels) is the embedding-based alternative [DB].

## 4. The over-merge pitfall and clustering

The project clusters via **union-find / connected components** — the textbook transitive-closure step [12]. This is also its single biggest theoretical risk. The literature documents that naive connected-components closure "increases recall, but is rather sensitive to noise, with false positives having a significant impact on precision, leading to entity clusters that are dominated by non-matching descriptions" [End-to-End survey]. The informal name is **"black hole" / cluster-collapse entities**: one bad name+DOB collision chains unrelated FIRs into a single giant false entity [Kardes]. *(Citation hygiene: attribute "black hole entities" to Kardes et al., not the Science Advances survey; the mechanism is verbatim-confirmed in the Christophides End-to-End survey.)*

In an **accusatory law-enforcement context** this is the most consequential failure mode: a false merge attaches one person's criminal history to another. The code is **not fully unbounded** — it already has a 1500-row mega-block cap, requires ≥2 strong keys, and gates review on phone — but it has **no cluster-level repair**. Defensible mitigations: a cluster-growth guard / reject merges that bridge dissimilar records; **correlation clustering** (maximize intra-cluster links + inter-cluster non-links; NP-hard, approximated) [Bin]; **Markov clustering**; or a post-hoc repair pass [End-to-End].

## 5. Dirty-data realities of administrative/police records

Probabilistic linkage beats deterministic precisely because administrative data is error-prone: deterministic methods are "prone to missed-matches, as any recording errors or missing values can prevent a set of identifiers from agreeing," whereas probabilistic methods "are arguably more suited to linkage of error-prone administrative data" [6PMC]. This vindicates the design's tolerance for **missing DOB** — a missing field should *down-weight*, not silently disqualify, a match.

Hard error figures (UK NHS, directional analogues for India): identifier errors/missing values occurred in **0.11%** of records for sex+DOB combined but **53%** for postcode/address [5PMC]. Errors also **cluster** — DOB errors co-occur with sex errors (p=0.021) and vary by sex/age/ethnicity — violating FS's conditional-independence assumption and introducing **selection bias** [5PMC]. Two distinct people commonly share an address or phone (high-u), which is the rigorous reason a shared phone alone cannot auto-merge. Address itself should use **token/inverse-frequency weighting** (rare house numbers strong, common city names weak) and n-gram blocking on least-common bigrams, never exact-match joins [Addr]. Indian **pin-codes are too coarse to block on** (median ~90 km², up to ~1M households) [Pin].

India's own **CAG CCTNS audits** document exactly this mess — legacy CIPA/CCIS migration "incomplete and incorrect," out-of-order events, and 5,566 missing-children complaints lacking mandatory FIRs [CAG]. *(These specifics are from the **Odisha** CCTNS audit; cite that, not the Assam report.)* This grounds the project's "dirty data is a first-class citizen" narrative in a primary government source.

## 6. Privacy, fairness, and the accusatory context

The **DPDP Act 2023** imposes accuracy duties: Section 8(3) requires a fiduciary to **"ensure its completeness, accuracy and consistency"** where data is used to make a decision affecting the person — a *stronger* hook than the GDPR-style "reasonable efforts" phrasing, and a direct mandate for the reversible, correctable `canonical_entity`/`entity_alias` layer [DPDP-8]. Critically, Section 17 **exempts** State/law-enforcement processing from much of the Act [DPDP-17] — meaning statutory guardrails are *weaker* for police use, so accuracy, reversibility, and audit must be enforced **voluntarily by design**. Identity-matching errors have documented **disparate impact**: Gender Shades reported misclassification up to 34.7% for darker-skinned women vs ≤0.8% for lighter-skinned men [GS], and most known wrongful facial-recognition arrests have been of Black people [ACLU] — evidence that false matches fall hardest on marginalized groups, supporting a Fairness Guard that **quarantines caste/community attributes from scoring**.

## 7. Modern ML/LLM ER — and why rules win here

DeepMatcher (SIGMOD 2018) found deep learning does **not** outperform classic learning-based EM on *structured* data, while beating it by up to ~32 F1 on *dirty* data [15]. Ditto confirms: +0.54 F1 over DeepMatcher on clean DBLP-ACM but +31.89 on dirty Walmart-Amazon [13]. Fine-tuned PLM matchers **collapse on unseen entities** (Ditto drops 36-56% F1), while GPT-4 zero-shot stays robust [LLM]. The defensible strategic position: stay rules+similarity for the structured CCTNS-like schema, and reserve an **LLM (Qwen on QuickML) for the mid-confidence review queue only** — with the explicit caveat that Qwen 2.5's EM accuracy is unbenchmarked and likely below GPT-4. **Active learning** (e.g. transfer + active learning reaching ~97.7 F1 on DBLP-ACM with an order-of-magnitude fewer labels) is the literature-backed way to shrink the human-review queue [DTAL].

## Confidence & gaps

- **High confidence:** FS formulas and weight↔probability anchors [1][2]; two-threshold/clerical-review rule (cite Fellegi-Sunter 1969, *not* the NCBI single-cutoff source) [4]; Jaro-Winkler parameterization [11]; blocking-metric triad [10]; over-merge mechanism [End-to-End]; pairwise-F1 bias [16]; DeepMatcher structured-vs-dirty result [15]; DPDP §8(3)/§17 [DPDP].
- **Contested / hypothesis-only:** the *magnitude* of any F1 gain from frequency weighting on Indian names — directional only; needs an ablation [8].
- **Unverifiable here:** exact numeric m/u worked examples from the Census PDFs (binary, not extractable); exact Kannada CER from Dakshina; **no published Indian/CCTNS ER F1 benchmark exists**, so 0.978 cannot be compared to any real-Indian baseline; no primary Indian statistic on how often phones are shared.
- **Citation hygiene to honor in the pitch:** "black hole" → Kardes et al.; B-cubed four-constraints → Amigo et al. 2009; "VI is a special case of GMD" → Menestrina/Whang 2010; phonetic-algorithm comparison → SciTePress, not the indic-soundex page.

## Apply to Pratibimba Nyaya

**Entity resolution (`entity_resolution.py`):**
1. **Re-derive thresholds as FS weights.** Estimate per-field m/u **supervised** from the 60k labelled synthetic FIRs; replace the `strong>=2` rule in `_score` with an additive log₂(m/u) weight sum and a two-threshold (auto / review / reject) cut. Keep the existing values but present NAME_STRONG/NAME_AUTO/REVIEW_LOW as the bimodal-histogram trough [1][2][4][5].
2. **Add frequency weighting** for `name`/`name_translit`: down-weight common Karnataka surnames, up-weight rare ones; this is the principled basis for phone-as-suggestion (high-u) and likely the biggest precision win — but ablate it, don't assume it [7][8][12].
3. **Guard against over-merge:** add a cluster-growth cap or a post-hoc repair pass to the union-find step, and reject merges that bridge dissimilar records [Kardes][Bin].
4. **Fix `_split_name`/`_blocking_keys`** for South-Indian initials/patronymics; add a **Sorted-Neighbourhood** or multi-key block to survive first-char drift in the `nf[:4]+ns[:4]` prefix key [FS][Bin].
5. **Adopt IndicXlit** to canonicalize `name_translit`; optionally add **libindic-soundex** as an additional *blocking* signal only. Remove the unused `soundex` import [3][IX][LS].

**Metrics to add (`evaluate()`):** report **Pairs Completeness** (blocking recall) [10] and a **cluster-level B-cubed** alongside the existing pairwise F1 — pairwise F1 is biased toward large clusters and does not prove cluster coherence [10][16].

**Data-model / CCTNS remap (`docs/03-data-model.md`):** the adapter should map official CCTNS columns onto the logical fields the ER pipeline already uses — `person_raw.name`/`name_translit` (keep a separate **father's-name** field, standard on Indian forms, rather than forcing it into surname), `dob` (treat as MAR/optional, never disqualifying), `alias_text`, `phone_masked` (high-u, suggestion-only), with `entity_alias.match_keys`/`match_method` recording which weighted keys fired. Validate against an actual NCRB CCTNS CAS data dictionary when released — none was findable in open sources, so the remap accuracy remains a caveat.

**Pitfalls to avoid in the pitch:** do not present 0.978 as comparable to Western benchmarks (different data, pairwise-only); do not claim frequency weighting *will* lift F1 (hypothesis); cite §8(3) "completeness, accuracy and consistency" (stronger than "reasonable efforts"); attribute "black hole," Gender Shades, and the Odisha CCTNS audit to their correct sources.

## Sources

[1] The Fellegi-Sunter Model — Splink documentation (UK Ministry of Justice) — https://moj-analytical-services.github.io/splink/topic_guides/theory/fellegi_sunter.html
[2] Winkler, W.E. (1993), Matching and Record Linkage — U.S. Census Bureau RR93-8 — https://www.census.gov/content/dam/Census/library/working-papers/1993/adrm/rr93-8.pdf
[4] An Application of the Fellegi-Sunter Model — U.S. Census Bureau RR91-9 — https://www.census.gov/content/dam/Census/library/working-papers/1991/adrm/rr91-9.pdf
[5] An Overview of Record Linkage Methods — NCBI Bookshelf — https://www.ncbi.nlm.nih.gov/books/NBK253312/
[6] Winkler frequency-based matching / EM (RR93-8, above) [7][8] — http://www.asasrms.org/Proceedings/papers/1989_144.pdf
[3] Christen (2006), A Comparison of Personal Name Matching: Techniques and Practical Issues (ANU TR-CS-06-02) — https://users.cecs.anu.edu.au/~Peter.Christen/publications/tr-cs-06-02.pdf
[10] Papadakis et al., A Survey of Blocking and Filtering Techniques for ER — https://arxiv.org/pdf/1905.06167
[11] Jaro–Winkler distance — Wikipedia — https://en.wikipedia.org/wiki/Jaro%E2%80%93Winkler_distance
[12][Bin] Binette & Steorts, (Almost) All of Entity Resolution — https://arxiv.org/pdf/2008.04443
[16] A Practitioner's Guide to Evaluating Entity Resolution Results — https://arxiv.org/pdf/1509.04238
[End-to-End] Christophides et al., An Overview of End-to-End ER for Big Data — https://arxiv.org/pdf/1905.06397
[Kardes] Kardes et al., Graph-based Approaches for Organization Entity Resolution in MapReduce — https://www.cse.unr.edu/~hkardes/pdfs/organizationEntityResolution.pdf
[Can] Canopy clustering algorithm (McCallum, Nigam, Ungar KDD 2000) — Wikipedia — https://en.wikipedia.org/wiki/Canopy_clustering_algorithm
[Sp-block] Splink — Blocking rules — https://moj-analytical-services.github.io/splink/topic_guides/blocking/blocking_rules.html
[TF] Splink — Term-frequency adjustments — https://moj-analytical-services.github.io/splink/topic_guides/comparisons/term-frequency.html
[4-name] Roark et al. (2020), Dakshina Dataset (LREC) — https://arxiv.org/pdf/2007.01176
[IX] Madhani et al. (2023), Aksharantar / IndicXlit (EMNLP Findings) — https://aclanthology.org/2023.findings-emnlp.4/ ; https://github.com/AI4Bharat/IndicXlit
[LS] libindic/soundex — https://github.com/libindic/soundex ; indic-soundex (PyPI) — https://libraries.io/pypi/indic-soundex
[FS] FamilySearch — India Naming Customs — https://www.familysearch.org/en/wiki/India_Naming_Customs
[13] Li et al., Ditto: Deep Entity Matching with Pre-Trained LMs (VLDB 2020) — https://ar5iv.labs.arxiv.org/html/2004.00584
[15] Mudgal et al., Deep Learning for Entity Matching (DeepMatcher, SIGMOD 2018) — https://pages.cs.wisc.edu/~anhai/papers1/deepmatcher-sigmod18.pdf
[LLM] Peeters, Steiner, Bizer, Entity Matching using LLMs (EDBT 2025) — https://arxiv.org/html/2310.11244
[DTAL] Kasai et al., Low-resource Deep ER with Transfer and Active Learning (ACL 2019) — https://aclanthology.org/P19-1586/
[DB] Thirumuruganathan et al., DeepBlocker (VLDB 2021) — https://github.com/qcri/DeepBlocker
[6PMC] Harron et al., Challenges in administrative data linkage for research — https://pmc.ncbi.nlm.nih.gov/articles/PMC6187070/
[5PMC] Harron et al., Utilising identifier error variation in linkage of large administrative data — https://pmc.ncbi.nlm.nih.gov/articles/PMC5297137/
[Addr] Linacre, Building Accurate Address Matching Systems — https://www.robinlinacre.com/address_matching/
[Pin] Rustogi, Learning to Decode Unstructured Indian Addresses — https://medium.com/@kabirrustogi/learning-to-decode-unstructured-indian-addresses-c80ffcda2e84
[DPDP-8][DPDP-17][DPDP] Digital Personal Data Protection Act 2023, §8(3) & §17 — https://www.dpdpa.com/dpdpa2023/chapter-4/section17.html ; https://indiankanoon.org/doc/186118625/
[GS] Buolamwini & Gebru, Gender Shades (2018) — https://proceedings.mlr.press/v81/buolamwini18a.html
[ACLU] More than a Dozen Wrongful Arrests Due to Police Reliance on Facial Recognition — https://www.aclu.org/news/privacy-technology/more-than-a-dozen-wrongful-arrests-due-to-police-reliance-on-facial-recognition-technology
[CAG] Odisha CCTNS performance audit — Comptroller and Auditor General of India (audit report 12/2023) — https://cag.gov.in/
