#!/usr/bin/env python3
"""
test_official_schema.py — executable assertions for the official-schema generator.

Every claim the remap plan makes about the generated data is asserted here and FAILS LOUDLY
if untrue: CrimeNo format + per-(station,category,year) serial discipline, FK integrity across
all official tables, unit-hierarchy reachability, roster guarantees, chargesheet/status
consistency, ER-truth coverage, caste-independence (R10), and determinism.

Run:  python test_official_schema.py        (exit 0 = all green)
"""
from __future__ import annotations
import sys
from collections import defaultdict
from datetime import datetime

import reference_data as ref
from generator import Config, CrimeDataGenerator, compose_crime_no, parse_crime_no, SerialEngine

FAILURES = []


def check(cond, msg):
    if not cond:
        FAILURES.append(msg)
        print(f"  FAIL  {msg}")
    return cond


def section(name):
    print(f"\n== {name} ==")


# ------------------------------------------------------------------ unit tests: serial engine
section("SerialEngine + CrimeNo format")
eng = SerialEngine()
check(eng.next(6, 1, 2026) == 1, "first serial for a key must be 1")
check(eng.next(6, 1, 2026) == 2, "serial must increment within a key")
check(eng.next(6, 3, 2026) == 1, "different category = independent serial")
check(eng.next(7, 1, 2026) == 1, "different station = independent serial")
check(eng.next(6, 1, 2027) == 1, "different year = independent serial")

cn = compose_crime_no(1, 443, 6, 2026, 1)
check(cn == "104430006202600001", f"official PDF example must reproduce exactly, got {cn}")
p = parse_crime_no(cn)
check(p == {"case_category_code": 1, "district_id": 443, "unit_id": 6, "year": 2026,
            "serial": 1}, f"parse round-trip failed: {p}")
try:
    parse_crime_no("12345")
    check(False, "parse_crime_no must reject a short string")
except ValueError:
    pass

# ------------------------------------------------------------------ full small generation
section("Generation (2,500 cases, seed 7)")
cfg = Config(seed=7, num_firs=2500, num_individuals=1500)
gen = CrimeDataGenerator(cfg)
t = gen.generate()

cases = t["CaseMaster"]
check(len(cases) == 2500, f"expected 2500 CaseMaster rows, got {len(cases)}")

units = {u["UnitID"]: u for u in t["Unit"]}
stations = {u["UnitID"]: u for u in t["Unit"] if u["TypeID"] == 5}
employees = {e["EmployeeID"]: e for e in t["Employee"]}
courts = {c["CourtID"] for c in t["Court"]}
subheads = {s["CrimeSubHeadID"]: s for s in t["CrimeSubHead"]}
heads = {h["CrimeHeadID"] for h in t["CrimeHead"]}
statuses = {s["CaseStatusID"] for s in t["CaseStatusMaster"]}
cat_codes = {c["CaseCategoryID"] for c in t["CaseCategory"]}
sections_set = {(s["ActCode"], str(s["SectionCode"])) for s in t["Section"]}
districts = {d["DistrictID"] for d in t["District"]}

# ------------------------------------------------------------------ CrimeNo discipline
section("CrimeNo discipline over generated cases")
seen_crimeno = set()
serial_seq = defaultdict(list)
ok_fmt = ok_parse = ok_caseno = True
for c in cases:
    cn = c["CrimeNo"]
    ok_fmt &= (len(cn) == 18 and cn.isdigit())
    pp = parse_crime_no(cn)
    st = units[c["PoliceStationID"]]
    ok_parse &= (pp["unit_id"] == c["PoliceStationID"]
                 and pp["district_id"] == st["DistrictID"]
                 and pp["case_category_code"] == c["CaseCategoryID"]
                 and pp["year"] == int(c["CrimeRegisteredDate"][:4]))
    ok_caseno &= (c["CaseNo"] == cn[-9:])
    seen_crimeno.add(cn)
    serial_seq[(pp["unit_id"], pp["case_category_code"], pp["year"])].append(pp["serial"])
check(ok_fmt, "every CrimeNo must be 18 digits")
check(ok_parse, "CrimeNo components must match the case's station/district/category/reg-year")
check(ok_caseno, "CaseNo must equal the last 9 digits of CrimeNo")
check(len(seen_crimeno) == len(cases), "CrimeNo must be globally unique")
bad_serial = [k for k, v in serial_seq.items() if sorted(v) != list(range(1, len(v) + 1))]
check(not bad_serial,
      f"serials must be contiguous 1..n per (station,category,year); broken keys: {bad_serial[:3]}")

# ------------------------------------------------------------------ FK integrity
section("FK integrity")
ok = True
for c in cases:
    ok &= c["PoliceStationID"] in stations
    ok &= c["PolicePersonID"] in employees
    ok &= employees[c["PolicePersonID"]]["UnitID"] == c["PoliceStationID"]
    ok &= c["CrimeMinorHeadID"] in subheads
    ok &= c["CrimeMajorHeadID"] in heads
    ok &= subheads[c["CrimeMinorHeadID"]]["CrimeHeadID"] == c["CrimeMajorHeadID"]
    ok &= c["CaseStatusID"] in statuses
    ok &= c["CaseCategoryID"] in cat_codes
    ok &= (c["CourtID"] == "" or c["CourtID"] in courts)
check(ok, "CaseMaster FKs (station/officer/heads/status/category/court) must all resolve")

case_ids = {c["CaseMasterID"] for c in cases}
for child, fk in [("ComplainantDetails", "CaseMasterID"), ("Victim", "CaseMasterID"),
                  ("Accused", "CaseMasterID"), ("ActSectionAssociation", "CaseMasterID"),
                  ("ArrestSurrender", "CaseMasterID"), ("ChargesheetDetails", "CaseMasterID"),
                  ("supp_case_meta", "CaseMasterID")]:
    bad = [r for r in t[child] if r[fk] not in case_ids]
    check(not bad, f"{child}.{fk} must resolve for every row ({len(bad)} orphans)")

bad_asa = [r for r in t["ActSectionAssociation"]
           if (r["ActID"], str(r["SectionID"])) not in sections_set]
check(not bad_asa, f"every ActSectionAssociation must cite a real Act/Section ({len(bad_asa)} bad)")

bad_emp = [e for e in employees.values()
           if e["UnitID"] not in units or e["DistrictID"] not in districts]
check(not bad_emp, "every Employee unit/district must resolve")

# ------------------------------------------------------------------ unit hierarchy
section("Unit hierarchy")
ok = True
for u in units.values():
    if u["ParentUnit"] == "":
        ok &= (u["TypeID"] == 1)      # only HQ is a root
        continue
    ok &= u["ParentUnit"] in units
check(ok, "every non-HQ Unit must have a resolving ParentUnit; only HQ is root")
ok_reach = True
for u in stations.values():
    seen, cur = set(), u
    while cur["ParentUnit"] != "":
        if cur["UnitID"] in seen:
            ok_reach = False
            break
        seen.add(cur["UnitID"])
        cur = units[cur["ParentUnit"]]
    ok_reach &= (cur["TypeID"] == 1)
check(ok_reach, "every station must reach HQ through the ParentUnit chain (no cycles)")

desig_of = {e["EmployeeID"]: e["DesignationID"] for e in employees.values()}
by_unit = defaultdict(list)
for e in employees.values():
    by_unit[e["UnitID"]].append(e["EmployeeID"])
missing_roster = [uid for uid in stations
                  if 4 not in {desig_of[e] for e in by_unit[uid]}
                  or 5 not in {desig_of[e] for e in by_unit[uid]}]
check(not missing_roster, f"every station needs >=1 SHO and >=1 IO ({len(missing_roster)} lack)")

geo_units = {g["UnitID"] for g in t["supp_unit_geo"]}
check(geo_units == set(stations), "supp_unit_geo must cover exactly the police stations")

# ------------------------------------------------------------------ status / chargesheet / arrest consistency
section("Status, chargesheet, arrest consistency")
cs_by_case = {r["CaseMasterID"]: r for r in t["ChargesheetDetails"]}
ok_map = {"A": {2, 4}, "B": {5}, "C": {3}}
bad_cs = []
for c in cases:
    cs = cs_by_case.get(c["CaseMasterID"])
    if c["CaseStatusID"] == 1:
        if cs:
            bad_cs.append((c["CaseMasterID"], "UI case has a chargesheet"))
    else:
        if not cs:
            bad_cs.append((c["CaseMasterID"], "closed case lacks a final report"))
        elif c["CaseStatusID"] not in ok_map[cs["cstype"]]:
            bad_cs.append((c["CaseMasterID"], f"cstype {cs['cstype']} vs status {c['CaseStatusID']}"))
check(not bad_cs, f"cstype A/B/C must match CaseStatus ({bad_cs[:3]})")

case_by_id = {c["CaseMasterID"]: c for c in cases}
bad_arrest = []
accused_ids = {a["AccusedMasterID"] for a in t["Accused"]}
for a in t["ArrestSurrender"]:
    c = case_by_id[a["CaseMasterID"]]
    if a["ArrestSurrenderDate"] < c["CrimeRegisteredDate"]:
        bad_arrest.append((a["ArrestSurrenderID"], "arrest before registration"))
    if a["IOID"] not in employees or desig_of[a["IOID"]] != 5:
        bad_arrest.append((a["ArrestSurrenderID"], "IOID must be an Investigating Officer"))
    if a["AccusedMasterID"] not in accused_ids:
        bad_arrest.append((a["ArrestSurrenderID"], "orphan AccusedMasterID"))
check(not bad_arrest, f"arrest rows must be consistent ({bad_arrest[:3]})")

# every detected (A) case with accused must have at least one arrest attempt possible;
# spot-check: late chargesheets exist (the demo needs OVERDUE rows) and on-time ones too
lims = []
for cs in t["ChargesheetDetails"]:
    if cs["cstype"] != "A":
        continue
    c = case_by_id[cs["CaseMasterID"]]
    reg = datetime.strptime(c["CrimeRegisteredDate"], "%Y-%m-%d")
    filed = datetime.strptime(cs["csdate"][:10], "%Y-%m-%d")
    lims.append((filed - reg).days)
check(lims and max(lims) > 90, "some chargesheets must be filed late (demo needs OVERDUE)")
check(lims and min(lims) < 60, "some chargesheets must be filed on time")

# ------------------------------------------------------------------ persons + ER truth
section("Persons, extension, ER truth")
truth = {r["accused_master_id"]: r["true_individual_id"] for r in t["_validation_entity_truth"]}
check(set(truth) == accused_ids, "ER truth must cover exactly the Accused rows")
ext_ids = {r["AccusedMasterID"] for r in t["accused_extension"]}
check(ext_ids == accused_ids, "accused_extension must cover exactly the Accused rows")
dupes = len(t["Accused"]) - len(set(truth.values()))
check(dupes > 100, f"repeat offenders must create an ER dedup target (got {dupes})")

missing_dob = sum(1 for r in t["accused_extension"] if not r["DOB"]) / max(1, len(ext_ids))
check(0.15 < missing_dob < 0.45, f"DOB missingness should be near the 0.28 knob (got {missing_dob:.2f})")

names = defaultdict(set)
for a in t["Accused"]:
    names[truth[a["AccusedMasterID"]]].add(a["AccusedName"])
drifted = sum(1 for v in names.values() if len(v) > 1)
check(drifted > 20, f"name drift must occur for repeat offenders (got {drifted} drifted persons)")

comp_ids = {r["CaseMasterID"] for r in t["ComplainantDetails"]}
check(comp_ids == case_ids, "every case must have a complainant")
ndps_ids = {c["CaseMasterID"] for c in cases if subheads[c["CrimeMinorHeadID"]]["CrimeHeadName"] == "NDPS / drugs"}
victim_ids = {r["CaseMasterID"] for r in t["Victim"]}
check(not (ndps_ids & victim_ids), "NDPS (suo-motu) cases must have no Victim row")
check(victim_ids == case_ids - ndps_ids, "every non-NDPS case must have a Victim row")

ok_gender = all(r["GenderID"] in (1, 2, 3) for r in t["Accused"]) and \
    all(r["GenderID"] in (1, 2, 3) for r in t["ComplainantDetails"])
check(ok_gender, "GenderID must be 1/2/3 everywhere")

# ------------------------------------------------------------------ R10: caste independence
section("R10 caste/religion independence (no planted correlation)")
caste_of_tid = {}
for ind in gen.individuals:
    caste_of_tid[ind["tid"]] = ind["caste_id"]
repeat = [i for i in gen.individuals if i["is_repeat"]]
overall_sc = sum(1 for i in gen.individuals if i["caste_id"] == 3) / len(gen.individuals)
repeat_sc = sum(1 for i in repeat if i["caste_id"] == 3) / max(1, len(repeat))
check(abs(overall_sc - repeat_sc) < 0.08,
      f"caste share must not differ between repeat offenders and population "
      f"({overall_sc:.3f} vs {repeat_sc:.3f})")

# ------------------------------------------------------------------ gang + zero FIR + meta
section("Gang scenario, Zero FIR, meta")
kp = gen._gang_kingpin
kp_rows = sum(1 for a in t["Accused"] if truth[a["AccusedMasterID"]] == kp)
check(kp_rows >= 15, f"kingpin must appear in >=15 accused rows (got {kp_rows})")
spree = [m for m in t["supp_case_meta"] if m["demo_tag"] == "GANG-SPREE"]
check(len(spree) == 22, f"22 gang-spree cases expected (got {len(spree)})")
zf = [c for c in cases if c["CaseCategoryID"] == 8]
check(len(zf) > 0, "some Zero FIRs must exist")
edge_types = {e["edge_type"] for e in t["link_edge"]}
check({"co_accused", "shared_phone", "co_location", "kinship"} <= edge_types,
      f"all four edge types must exist (got {edge_types})")
langs = {m["narrative_lang"] for m in t["supp_case_meta"]}
check("kn" in langs or "mixed" in langs, "Kannada/Kanglish narratives must exist")
mo_cases = sum(1 for c in cases if "Modus operandi:" in c["BriefFacts"])
check(mo_cases > 200, f"MO must be minable from BriefFacts (got {mo_cases} cases)")
pii = sum(1 for c in cases if "Contact mobile:" in c["BriefFacts"])
check(pii > 50, f"PII leaks must exist for the redaction demo (got {pii})")

# ------------------------------------------------------------------ determinism
section("Determinism (same seed = identical output)")
g1 = CrimeDataGenerator(Config(seed=11, num_firs=300, num_individuals=400)).generate()
g2 = CrimeDataGenerator(Config(seed=11, num_firs=300, num_individuals=400)).generate()
check([c["CrimeNo"] for c in g1["CaseMaster"]] == [c["CrimeNo"] for c in g2["CaseMaster"]],
      "same seed must produce identical CrimeNo sequences")
check(len(g1["Accused"]) == len(g2["Accused"]), "same seed must produce identical accused counts")

# ------------------------------------------------------------------ verdict
print(f"\n{'=' * 60}")
if FAILURES:
    print(f"RESULT: {len(FAILURES)} FAILURE(S)")
    sys.exit(1)
print("RESULT: ALL ASSERTIONS PASSED")
sys.exit(0)
