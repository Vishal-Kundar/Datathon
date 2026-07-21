"""
generator.py — dirty-by-design synthetic Karnataka crime data engine, OFFICIAL-SCHEMA edition.

Emits the official Police-FIR-System ER tables (Police_FIR_ER_Diagram.pdf, KSP Datathon 2026):
  CaseMaster, ComplainantDetails, Victim, Accused, ActSectionAssociation, ArrestSurrender,
  ChargesheetDetails, Act, Section, CrimeHeadActSection, CrimeHead, CrimeSubHead,
  CasteMaster, ReligionMaster, OccupationMaster, CaseStatusMaster, CaseCategory,
  GravityOffence, Court, District, State, Unit, UnitType, Rank, Designation, Employee

plus clearly-labeled supplemental tables (fields the analytics need that the released
excerpt does not define — see docs/REMAP_AND_FINISH_PLAN_2026-07.md):
  supp_gender          (GenderID lookup: referenced by the official doc, never defined)
  supp_unit_geo        (station coordinates: official Unit has no geo)
  supp_district_info   (region/range/centroid: official District has no geo)
  supp_socioeconomic   (per-district indicators: no official equivalent)
  supp_statute         (IPC<->BNS mapping + limitation days: no official equivalent)
  accused_extension    (father name/address/phone/dob: fields real CCTNS person records
                        carry that the released excerpt omits — the ER dual-mode table)
  supp_case_meta       (demo_tag / narrative_lang / provenance: demo plumbing)

and the derived/hidden layers:
  link_edge                  (truth-level network edges for graph analytics)
  _validation_entity_truth   (hidden ER ground truth: accused_master_id -> true person)

CrimeNo follows the official structured format exactly:
  1-digit CaseCategory code + 4-digit DistrictID + 4-digit UnitID (police station)
  + 4-digit year + 5-digit running serial, where the serial is maintained SEPARATELY
  per (police station, case category, year). CaseNo = last 9 digits.

Caste/religion/occupation are drawn INDEPENDENTLY of every crime attribute (plan R10):
the only lawful use of these columns downstream is the Fairness Guard's bias auditing.

Pure standard library. Deterministic given a seed.
"""

from __future__ import annotations
import csv
import hashlib
import json
import math
import os
import random
from collections import defaultdict
from datetime import datetime, timedelta

import reference_data as ref


# ----------------------------------------------------------------------------------
# CrimeNo: compose / parse / serial engine (official structured format)
# ----------------------------------------------------------------------------------
def compose_crime_no(cat_code: int, district_id: int, unit_id: int, year: int, serial: int) -> str:
    return f"{cat_code:01d}{district_id:04d}{unit_id:04d}{year:04d}{serial:05d}"


def parse_crime_no(crime_no: str) -> dict:
    if len(crime_no) != 18 or not crime_no.isdigit():
        raise ValueError(f"CrimeNo must be 18 digits, got {crime_no!r}")
    return {
        "case_category_code": int(crime_no[0]),
        "district_id": int(crime_no[1:5]),
        "unit_id": int(crime_no[5:9]),
        "year": int(crime_no[9:13]),
        "serial": int(crime_no[13:18]),
    }


class SerialEngine:
    """A separate running serial per (police station, case category, year) — official rule."""

    def __init__(self):
        self._counters = defaultdict(int)

    def next(self, unit_id: int, cat_code: int, year: int) -> int:
        key = (unit_id, cat_code, year)
        self._counters[key] += 1
        return self._counters[key]


# ----------------------------------------------------------------------------------
# Config (overridable from generate.py CLI) — same dirtiness knobs as v0.1
# ----------------------------------------------------------------------------------
class Config:
    def __init__(self, **kw):
        self.seed = kw.get("seed", 42)
        self.num_firs = kw.get("num_firs", 60_000)
        self.num_individuals = kw.get("num_individuals", 18_000)
        self.date_start = kw.get("date_start", datetime(2023, 1, 1))
        self.date_end = kw.get("date_end", datetime(2025, 12, 31))
        self.output_dir = kw.get("output_dir", os.path.join(os.path.dirname(__file__), "output"))
        # dirtiness knobs (the measurable mess that makes ER / data-quality real)
        self.p_name_variant = kw.get("p_name_variant", 0.45)
        self.p_missing_dob = kw.get("p_missing_dob", 0.28)      # in accused_extension
        self.p_missing_age = kw.get("p_missing_age", 0.10)      # AgeYear blank on Accused
        self.p_missing_latlng = kw.get("p_missing_latlng", 0.15)
        self.p_missing_address = kw.get("p_missing_address", 0.20)
        self.p_bad_ordering = kw.get("p_bad_ordering", 0.05)    # incident AFTER registration
        self.p_multi_offence = kw.get("p_multi_offence", 0.30)
        self.p_pii_leak = kw.get("p_pii_leak", 0.10)            # phone embedded in BriefFacts
        self.shared_phone_group_frac = kw.get("shared_phone_group_frac", 0.12)
        self.repeat_offender_frac = kw.get("repeat_offender_frac", 0.18)
        self.arrest_rate = kw.get("arrest_rate", 0.80)          # per accused on detected cases
        self.p_surrender = kw.get("p_surrender", 0.12)
        self.p_cs_late = kw.get("p_cs_late", 0.20)              # chargesheets filed past deadline
        self.p_police_victim = kw.get("p_police_victim", 0.01)
        self.p_proxy_complainant = kw.get("p_proxy_complainant", 0.15)  # relative files, not victim


# ----------------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------------
def _mask_phone(phone: str) -> str:
    return phone[:2] + "******" + phone[-2:] if phone else ""


def _jitter(lat: float, lng: float, km: float, rng: random.Random):
    dlat = (rng.uniform(-km, km)) / 111.0
    dlng = (rng.uniform(-km, km)) / (111.0 * max(0.2, math.cos(math.radians(lat))))
    return round(lat + dlat, 6), round(lng + dlng, 6)


def _weighted_choice(rng: random.Random, items, weights):
    return rng.choices(items, weights=weights, k=1)[0]


def _d(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d")


def _dt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


class CrimeDataGenerator:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.rng = random.Random(cfg.seed)
        self.serials = SerialEngine()
        # output tables (official names + supp_* + derived)
        self.t = defaultdict(list)
        # working state
        self.individuals = []            # hidden truth population (offender pool)
        self.victims = []                # mostly-unique victim/complainant pool
        self._vic_seq = 0
        self.ind_by_id = {}
        self.phone_pool = {}             # phone -> [tid] (shared-phone groups)
        self.fir_offenders = defaultdict(list)   # CaseMasterID -> [tid]
        self.tid_to_firs = defaultdict(list)
        self._gang_tids = []
        # id sequences
        self._seq = defaultdict(int)
        # per-case quality tracking (summary only; downstream DQ is derived by the adapter)
        self._case_quality = []

    def _next(self, name: str) -> int:
        self._seq[name] += 1
        return self._seq[name]

    # ==============================================================================
    # MASTERS (S1): official lookups + unit hierarchy + employees + courts
    # ==============================================================================
    def build_masters(self):
        rng = self.rng
        # --- State / District ---
        self.t["State"].append({"StateID": ref.STATE_ID, "StateName": ref.STATE_NAME,
                                "NationalityID": ref.NATIONALITY_ID, "Active": "1"})
        for row in ref.DISTRICTS:
            legacy, name = row[0], row[1]
            did = ref.DISTRICT_IDS[legacy]
            self.t["District"].append({"DistrictID": did, "DistrictName": name,
                                       "StateID": ref.STATE_ID, "Active": "1"})
            self.t["supp_district_info"].append({
                "DistrictID": did, "LegacyID": legacy, "Region": row[2],
                "PoliceRange": row[2] + " Range",
                "centroid_lat": row[3], "centroid_lng": row[4]})
            self.t["supp_socioeconomic"].append({
                "DistrictID": did, "population": row[5], "area_sq_km": row[6],
                "urbanization_pct": row[7], "literacy_pct": row[8],
                "per_capita_income_idx": row[9], "youth_unemployment_pct": row[10],
                "population_year": 2011})

        # --- simple lookups ---
        for tid_, name, cds, hier in ref.UNIT_TYPES:
            self.t["UnitType"].append({"UnitTypeID": tid_, "UnitTypeName": name,
                                       "CityDistState": cds, "Hierarchy": hier, "Active": "1"})
        for rid, name, hier in ref.RANKS:
            self.t["Rank"].append({"RankID": rid, "RankName": name, "Hierarchy": hier, "Active": "1"})
        for did_, name, order in ref.DESIGNATIONS:
            self.t["Designation"].append({"DesignationID": did_, "DesignationName": name,
                                          "Active": "1", "SortOrder": order})
        for cid, name in ref.CASE_CATEGORIES:
            self.t["CaseCategory"].append({"CaseCategoryID": cid, "LookupValue": name})
        for gid, name in ref.GRAVITY_OFFENCES:
            self.t["GravityOffence"].append({"GravityOffenceID": gid, "LookupValue": name})
        for sid, name in ref.CASE_STATUSES:
            self.t["CaseStatusMaster"].append({"CaseStatusID": sid, "CaseStatusName": name})
        for gid, name in ref.GENDERS:
            self.t["supp_gender"].append({"GenderID": gid, "GenderName": name})
        for cid, name in ref.CASTES:
            self.t["CasteMaster"].append({"caste_master_id": cid, "caste_master_name": name})
        for rid, name in ref.RELIGIONS:
            self.t["ReligionMaster"].append({"ReligionID": rid, "ReligionName": name})
        for oid, name in ref.OCCUPATIONS:
            self.t["OccupationMaster"].append({"OccupationID": oid, "OccupationName": name})

        # --- crime taxonomy ---
        for hid, name in ref.CRIME_HEADS:
            self.t["CrimeHead"].append({"CrimeHeadID": hid, "CrimeGroupName": name, "Active": "1"})
        for legacy, (shid, hid, name, seq) in ref.CRIME_SUBHEADS.items():
            self.t["CrimeSubHead"].append({"CrimeSubHeadID": shid, "CrimeHeadID": hid,
                                           "CrimeHeadName": name, "SeqID": seq})

        # --- acts / sections / statute supplement ---
        for act_code, desc, short in ref.ACTS:
            self.t["Act"].append({"ActCode": act_code, "ActDescription": desc,
                                  "ShortName": short, "Active": "1"})
        seen_sections = set()

        def add_section(act, code, title):
            if (act, code) in seen_sections:
                return
            seen_sections.add((act, code))
            self.t["Section"].append({"ActCode": act, "SectionCode": code,
                                      "SectionDescription": title, "Active": "1"})

        for key, (statute, code, title, ipc_eq, bns_eq, cog, lim) in ref.STATUTE_SECTIONS.items():
            add_section(statute, code, title)
            self.t["supp_statute"].append({
                "section_id": key, "ActCode": statute, "SectionCode": code, "statute": statute,
                "code": code, "title": title, "ipc_equivalent": ipc_eq, "bns_equivalent": bns_eq,
                "cognizable": "TRUE" if cog else "FALSE",
                "limitation_days": lim if lim is not None else ""})
            if bns_eq and bns_eq != "—":
                bns_code = bns_eq.replace("BNS-", "")
                add_section("BNS", bns_code, title)
                self.t["supp_statute"].append({
                    "section_id": bns_eq, "ActCode": "BNS", "SectionCode": bns_code,
                    "statute": "BNS", "code": bns_code, "title": title,
                    "ipc_equivalent": code, "bns_equivalent": bns_eq,
                    "cognizable": "TRUE" if cog else "FALSE",
                    "limitation_days": lim if lim is not None else ""})

        seen_chas = set()
        for legacy_cat, (shid, hid, _name, _seq) in ref.CRIME_SUBHEADS.items():
            cat = self._category_by_id(legacy_cat)
            for sec_key in cat[7]:
                statute, code = ref.STATUTE_SECTIONS[sec_key][0], ref.STATUTE_SECTIONS[sec_key][1]
                if (hid, statute, code) in seen_chas:
                    continue
                seen_chas.add((hid, statute, code))
                self.t["CrimeHeadActSection"].append({"CrimeHeadID": hid, "ActCode": statute,
                                                      "SectionCode": code})

        # --- unit hierarchy: HQ -> district unit (DPO/Commissionerate) -> circle -> station ---
        uid = 0

        def add_unit(name, type_id, parent, district_id):
            nonlocal uid
            uid += 1
            self.t["Unit"].append({"UnitID": uid, "UnitName": name, "TypeID": type_id,
                                   "ParentUnit": parent, "NationalityID": ref.NATIONALITY_ID,
                                   "StateID": ref.STATE_ID, "DistrictID": district_id, "Active": "1"})
            return uid

        hq_id = add_unit("Karnataka State Police Headquarters", 1, "", ref.DISTRICT_IDS["BLR-U"])
        self._stations_by_district = defaultdict(list)
        self._all_stations = []
        for row in ref.DISTRICTS:
            legacy, dname, _div, dlat, dlng = row[0], row[1], row[2], row[3], row[4]
            did = ref.DISTRICT_IDS[legacy]
            is_comm = legacy in ref.COMMISSIONERATE_DISTRICTS
            dunit_name = (f"{dname} City Commissionerate" if is_comm
                          else f"{dname} District Police Office")
            dunit = add_unit(dunit_name, 2 if is_comm else 3, hq_id, did)
            stations = ref.STATIONS.get(legacy)
            if not stations:
                stations = [(tmpl.format(name=dname), jt) for tmpl, jt in ref.DEFAULT_STATION_TYPES]
            # circles of ~3 stations under the district unit
            for ci in range(0, len(stations), 3):
                circle = add_unit(f"{dname} Circle {ci // 3 + 1}", 4, dunit, did)
                for sname, jt in stations[ci:ci + 3]:
                    ps = add_unit(f"{sname} Police Station", 5, circle, did)
                    slat, slng = _jitter(dlat, dlng, 8.0, rng)
                    st = {"unit_id": ps, "name": sname, "district_id": did, "legacy": legacy,
                          "lat": slat, "lng": slng, "jurisdiction_type": jt}
                    self._stations_by_district[legacy].append(st)
                    self._all_stations.append(st)
                    self.t["supp_unit_geo"].append({"UnitID": ps, "lat": slat, "lng": slng,
                                                    "jurisdiction_type": jt})

        # --- courts (per district: Sessions + JMFC) ---
        self._court_by_district = {}
        for row in ref.DISTRICTS:
            legacy, dname = row[0], row[1]
            did = ref.DISTRICT_IDS[legacy]
            cid = self._next("court")
            self.t["Court"].append({"CourtID": cid,
                                    "CourtName": f"Principal District & Sessions Court, {dname}",
                                    "DistrictID": did, "StateID": ref.STATE_ID, "Active": "1"})
            self._court_by_district[did] = cid
            cid2 = self._next("court")
            self.t["Court"].append({"CourtID": cid2, "CourtName": f"JMFC Court, {dname}",
                                    "DistrictID": did, "StateID": ref.STATE_ID, "Active": "1"})

        # --- employees (roster per unit; indexes for SHO/IO/writer used by case emission) ---
        self._sho, self._ios, self._writer = {}, defaultdict(list), {}
        self._emp_by_id = {}

        def add_employee(unit_id, district_id, rank_id, desig_id):
            eid = self._next("employee")
            gender = 1 if rng.random() < 0.88 else 2
            self._drawing_gender = "M" if gender == 1 else "F"
            (first, _fk), (sur, _sk) = self._draw_name_tuple(1)  # roster names: majority pool
            age = rng.randint(25, 56)
            dob = datetime(2026, 1, 1) - timedelta(days=age * 365 + rng.randint(0, 364))
            appt = dob + timedelta(days=rng.randint(21, 30) * 365)
            emp = {"EmployeeID": eid, "DistrictID": district_id, "UnitID": unit_id,
                   "RankID": rank_id, "DesignationID": desig_id, "KGID": f"K{eid:07d}",
                   "FirstName": f"{first} {sur}", "EmployeeDOB": _d(dob), "GenderID": gender,
                   "BloodGroupID": rng.randint(1, 8),
                   "PhysicallyChallenged": "1" if rng.random() < 0.02 else "0",
                   "AppointmentDate": _d(appt)}
            self.t["Employee"].append(emp)
            self._emp_by_id[eid] = emp
            return eid

        for u in self.t["Unit"]:
            uid_, tid_, did_ = u["UnitID"], u["TypeID"], u["DistrictID"]
            if tid_ == 1:                                   # HQ
                add_employee(uid_, did_, 1, 1)
                for _ in range(4):
                    add_employee(uid_, did_, rng.randint(3, 5), 6)
            elif tid_ in (2, 3):                            # district unit
                add_employee(uid_, did_, 2, 2)
                for _ in range(rng.randint(4, 6)):
                    add_employee(uid_, did_, rng.randint(5, 7), 6)
            elif tid_ == 4:                                 # circle
                add_employee(uid_, did_, 4, 3)
                for _ in range(2):
                    add_employee(uid_, did_, rng.randint(6, 7), 6)
            else:                                           # police station
                legacy = next(r[0] for r in ref.DISTRICTS if ref.DISTRICT_IDS[r[0]] == did_)
                sho_rank = 4 if legacy in ref.COMMISSIONERATE_DISTRICTS else 5
                self._sho[uid_] = add_employee(uid_, did_, sho_rank, 4)
                for _ in range(rng.randint(2, 4)):
                    self._ios[uid_].append(add_employee(uid_, did_, rng.randint(5, 6), 5))
                self._writer[uid_] = add_employee(uid_, did_, rng.randint(6, 7), 6)
                for _ in range(rng.randint(3, 6)):
                    add_employee(uid_, did_, rng.randint(7, 8), 7)

        # index helpers reused by emission
        self._district_rows = ref.DISTRICTS
        self._socio = {r[0]: {"urbanization_pct": r[7], "population": r[5]} for r in ref.DISTRICTS}

    # ==============================================================================
    # TRUE POPULATION (caste/religion/occupation independent of everything — R10)
    # ==============================================================================
    def _draw_name_tuple(self, religion_id):
        """Name pools keyed to religion for surface realism only; never crime-correlated."""
        rng = self.rng
        if religion_id == 2 and rng.random() < 0.9:
            male, female, sur = ref.MALE_FIRST_OTHER[:4], ref.FEMALE_FIRST_OTHER[:3], ref.SURNAMES_OTHER[:3]
        elif religion_id == 3 and rng.random() < 0.9:
            male, female, sur = ref.MALE_FIRST_OTHER[4:], ref.FEMALE_FIRST_OTHER[3:], ref.SURNAMES_OTHER[3:]
        else:
            male, female, sur = ref.MALE_FIRST, ref.FEMALE_FIRST, ref.SURNAMES
        first = rng.choice(male if getattr(self, "_drawing_gender", "M") == "M" else female)
        return first, rng.choice(sur)

    def _make_person(self, tid, is_repeat):
        rng = self.rng
        gender = "M" if rng.random() < 0.78 else "F"
        self._drawing_gender = gender
        religion_id = _weighted_choice(rng, [r[0] for r in ref.RELIGIONS], ref.RELIGION_WEIGHTS)
        caste_id = _weighted_choice(rng, [c[0] for c in ref.CASTES], ref.CASTE_WEIGHTS)
        occupation_id = rng.randint(1, len(ref.OCCUPATIONS))
        (first_rom, first_kn), (sur_rom, sur_kn) = self._draw_name_tuple(religion_id)
        age = rng.randint(18, 62)
        dob = datetime(2025, 1, 1) - timedelta(days=age * 365 + rng.randint(0, 364))
        father_first = rng.choice(ref.MALE_FIRST if religion_id not in (2, 3)
                                  else ref.MALE_FIRST_OTHER)[0]
        return {
            "tid": tid, "first_rom": first_rom, "sur_rom": sur_rom,
            "first_kn": first_kn, "sur_kn": sur_kn, "gender": gender, "dob": dob,
            "home": rng.choice(ref.DISTRICTS)[0],
            "phone": "9" + "".join(rng.choice("0123456789") for _ in range(9)),
            "father_name": f"{father_first} {sur_rom}",
            "is_repeat": is_repeat,
            "caste_id": caste_id, "religion_id": religion_id, "occupation_id": occupation_id,
        }

    def build_individuals(self):
        cfg = self.cfg
        for i in range(cfg.num_individuals):
            ind = self._make_person(f"TID{i+1:06d}", self.rng.random() < cfg.repeat_offender_frac)
            self.individuals.append(ind)
            self.ind_by_id[ind["tid"]] = ind
        # shared phones: cluster a fraction into phone-sharing groups (families/gangs)
        n_shared = int(len(self.individuals) * cfg.shared_phone_group_frac)
        shared = self.rng.sample(self.individuals, n_shared)
        while shared:
            group = shared[:self.rng.randint(2, 4)]
            shared = shared[len(group):]
            common = group[0]["phone"]
            for m in group:
                m["phone"] = common
            self.phone_pool[common] = [m["tid"] for m in group]

    def _get_victim_tid(self):
        if self.victims and self.rng.random() < 0.08:
            return self.rng.choice(self.victims)["tid"]
        self._vic_seq += 1
        ind = self._make_person(f"VIC{self._vic_seq:06d}", False)
        ind["gender"] = "M" if self.rng.random() < 0.5 else "F"
        self.victims.append(ind)
        self.ind_by_id[ind["tid"]] = ind
        return ind["tid"]

    # ==============================================================================
    # PLANTED GANG (dense demo network with a clear kingpin)
    # ==============================================================================
    def build_gang_scenario(self):
        rng = self.rng
        blr = self._stations_by_district["BLR-U"]
        gang, kingpin = [], None
        for k in range(10):
            ind = self.individuals[rng.randrange(len(self.individuals))]
            ind["home"] = "BLR-U"
            ind["is_repeat"] = True
            ind["gang"] = "Koramangala chain gang"
            gang.append(ind["tid"])
            if k == 0:
                kingpin = ind["tid"]
        self._gang_tids, self._gang_kingpin = gang, kingpin
        self._gang_phone = self.ind_by_id[kingpin]["phone"]
        for tid in gang[1:4]:
            self.ind_by_id[tid]["phone"] = self._gang_phone
        self.phone_pool.setdefault(self._gang_phone, [])
        self.phone_pool[self._gang_phone] = list(set(self.phone_pool[self._gang_phone] + gang[:4]))
        self._gang_kinship = [(gang[1], gang[2]), (gang[4], gang[5])]
        spree_station = rng.choice(blr)
        base = datetime(2025, 6, 1)
        for _ in range(22):
            members = [kingpin] if rng.random() < 0.8 else []
            members += rng.sample([t for t in gang if t != kingpin], rng.randint(1, 2))
            members = list(dict.fromkeys(members))
            ev = base + timedelta(days=rng.randint(0, 75), hours=rng.randint(19, 23))
            self._emit_case(category_id="CAT-CHAIN", legacy_district="BLR-U",
                            station=spree_station, event_ts=ev, offenders=members,
                            force_detected=True, tag="GANG-SPREE")

    # ==============================================================================
    # CASE EMISSION (official CaseMaster + children)
    # ==============================================================================
    def _pick_district_for(self, cat):
        urban_bias = cat[6]
        rows, weights = [], []
        for r in self._district_rows:
            legacy = r[0]
            urb = self._socio[legacy]["urbanization_pct"] / 100.0
            pop = self._socio[legacy]["population"]
            tilt = 0.3 + urban_bias * urb + (1 - urban_bias) * (1 - urb)
            rows.append(legacy)
            weights.append(pop * tilt)
        return _weighted_choice(self.rng, rows, weights)

    def _event_time(self, cat):
        cfg = self.cfg
        night = cat[4]
        span = (cfg.date_end - cfg.date_start).days
        d = cfg.date_start + timedelta(days=self.rng.randint(0, span))
        if cat[5] > 1.0 and self.rng.random() < (1 - 1.0 / cat[5]):
            mo, ds, de, _lbl = self.rng.choice(ref.FESTIVAL_WINDOWS)
            yr = self.rng.choice([cfg.date_start.year, cfg.date_start.year + 1, cfg.date_end.year])
            try:
                d = datetime(yr, mo, self.rng.randint(ds, de))
            except ValueError:
                pass
        hour = self.rng.choice(list(range(18, 24)) + list(range(0, 5))) \
            if self.rng.random() < night else self.rng.randint(5, 17)
        return d.replace(hour=hour, minute=self.rng.randint(0, 59), second=0)

    def _category_by_id(self, cid):
        for c in ref.CRIME_CATEGORIES:
            if c[0] == cid:
                return c
        return None

    def _fill_narrative(self, cat_id, victim_name, accused_name, place, ev, extra):
        tmpl_set = ref.NARRATIVE_TEMPLATES.get(cat_id, ref.NARRATIVE_TEMPLATES["_default"])
        lang = "kn" if self.rng.random() < 0.35 else "en"
        pool = tmpl_set.get(lang) or tmpl_set["en"]
        tmpl = self.rng.choice(pool)
        fields = {
            "victim": victim_name, "accused": accused_name, "place": place,
            "time": ev.strftime("%H:%M"), "date": ev.strftime("%d-%m-%Y"),
            "age": extra.get("age", self.rng.randint(20, 60)),
            "gender": extra.get("gender", "M"),
            "grams": self.rng.choice([8, 12, 15, 20, 24, 30]),
            "amount": self.rng.choice([15000, 25000, 40000, 75000, 120000, 250000]),
            "vehicle": self.rng.choice(ref.VEHICLES),
            "weapon": self.rng.choice(ref.WEAPONS),
            "direction": self.rng.choice(ref.DIRECTIONS),
            "festival": self.rng.choice([f[3] for f in ref.FESTIVAL_WINDOWS]),
        }
        try:
            text = tmpl.format(**fields)
        except (KeyError, IndexError):
            text = tmpl
        # MO lives INSIDE the narrative (the official schema has no MO column; the
        # analytics adapter mines it back out — plan R2)
        mo = self._mo_text(cat_id)
        if mo and self.rng.random() < 0.85:
            text += f" Modus operandi: {mo}."
        if self.rng.random() < self.cfg.p_pii_leak:
            text += f" Contact mobile: {extra.get('victim_phone', '9' + '8' * 9)}."
        return text, ("mixed" if lang == "kn" and "en" in tmpl else lang)

    def _mo_text(self, cat_id):
        return {
            "CAT-CHAIN": "two-wheeler borne, targets lone pedestrians wearing gold, snatch-and-ride",
            "CAT-BURGL": "targets locked houses during festival travel, entry via rear door",
            "CAT-MVTHEFT": "master-key / lever on parked two-wheelers near markets",
            "CAT-FRAUD": "OTP / impersonation of bank or delivery agent",
            "CAT-ROB": "armed, intercepts on isolated stretch after dark",
            "CAT-NDPS": "peddling near transport hubs",
        }.get(cat_id, "")

    def _drifted_name(self, ind):
        """Reappearing person sometimes spelled differently — the ER noise engine."""
        first, sur = ind["first_rom"], ind["sur_rom"]
        if self.rng.random() < self.cfg.p_name_variant and first in ref.TRANSLIT_VARIANTS:
            first = self.rng.choice(ref.TRANSLIT_VARIANTS[first])
        if self.rng.random() < self.cfg.p_name_variant * 0.5 and sur in ref.TRANSLIT_VARIANTS:
            sur = self.rng.choice(ref.TRANSLIT_VARIANTS[sur])
        return f"{first} {sur}"

    def _gender_id(self, g):
        return {"M": 1, "F": 2}.get(g, 3)

    def _emit_case(self, category_id, legacy_district=None, station=None, event_ts=None,
                   offenders=None, force_detected=False, tag=""):
        cfg, rng = self.cfg, self.rng
        cat = self._category_by_id(category_id)
        if legacy_district is None:
            legacy_district = self._pick_district_for(cat)
        if station is None:
            station = rng.choice(self._stations_by_district[legacy_district])
        if event_ts is None:
            event_ts = self._event_time(cat)
        district_id = station["district_id"]
        unit_id = station["unit_id"]

        # case category (FIR/UDR/PAR/Zero FIR); UDR/PAR carry no accused
        cat_code = _weighted_choice(rng, list(ref.CASE_CATEGORY_WEIGHTS),
                                    list(ref.CASE_CATEGORY_WEIGHTS.values()))
        if force_detected:
            cat_code = 1

        # reporting delay + deliberate bad ordering (incident recorded AFTER registration)
        delay_days = rng.choice([0, 0, 0, 1, 1, 2, 3, 7, 15])
        registered = event_ts + timedelta(days=delay_days, hours=rng.randint(0, 12))
        bad_order = rng.random() < cfg.p_bad_ordering
        if bad_order:
            registered = event_ts - timedelta(days=rng.randint(1, 5))
        reg_year = registered.year

        serial = self.serials.next(unit_id, cat_code, reg_year)
        crime_no = compose_crime_no(cat_code, district_id, unit_id, reg_year, serial)
        cm_id = self._next("case")

        # location (Zero FIR: incident occurred in ANOTHER district's jurisdiction)
        geo_station = station
        if cat_code == 8:
            other = rng.choice([s for s in self._all_stations
                                if s["district_id"] != district_id])
            geo_station = other
        if rng.random() < cfg.p_missing_latlng:
            lat, lng = "", ""
        else:
            lat, lng = _jitter(geo_station["lat"], geo_station["lng"], 3.0, rng)

        # offenders / victim identities
        if offenders is None:
            if cat_code in (3, 4):          # UDR / PAR: no accused
                offenders = []
            else:
                offenders = []
                n_off = rng.choices([0, 1, 1, 2, 3], weights=[3, 5, 4, 2, 1])[0]
                for _ in range(n_off):
                    pool = [i for i in self.individuals if i["is_repeat"]]
                    if pool and rng.random() < 0.55:
                        offenders.append(rng.choice(pool)["tid"])
                    else:
                        offenders.append(rng.choice(self.individuals)["tid"])
                offenders = list(dict.fromkeys(offenders))

        victim_tid = self._get_victim_tid()
        victim = self.ind_by_id[victim_tid]
        accused_name = ""
        if offenders:
            a = self.ind_by_id[offenders[0]]
            accused_name = f"{a['first_rom']} {a['sur_rom']}"
        narrative, nlang = self._fill_narrative(
            category_id, f"{victim['first_rom']} {victim['sur_rom']}", accused_name,
            station["name"], event_ts,
            {"age": 2025 - victim["dob"].year, "gender": victim["gender"],
             "victim_phone": victim["phone"]})

        # status (official CaseStatusMaster ids); no-accused cases can't be chargesheeted
        if force_detected:
            status = 2
        else:
            status = _weighted_choice(rng, list(ref.CASE_STATUS_WEIGHTS),
                                      list(ref.CASE_STATUS_WEIGHTS.values()))
            if not offenders and status in (2, 4):
                status = 3
        court_id = self._court_by_district[district_id] if status in (2, 4) else ""

        incident_to = event_ts + timedelta(hours=rng.randint(0, 5))
        info_received = registered - timedelta(hours=rng.randint(0, 6)) \
            if not bad_order else registered

        shid, hid = ref.CRIME_SUBHEADS[category_id][0], ref.CRIME_SUBHEADS[category_id][1]
        self.t["CaseMaster"].append({
            "CaseMasterID": cm_id, "CrimeNo": crime_no, "CaseNo": f"{reg_year}{serial:05d}",
            "CrimeRegisteredDate": _d(registered),
            "PolicePersonID": self._writer[unit_id], "PoliceStationID": unit_id,
            "CaseCategoryID": cat_code, "GravityOffenceID": 1 if cat[3] else 2,
            "CrimeMajorHeadID": hid, "CrimeMinorHeadID": shid,
            "CaseStatusID": status, "CourtID": court_id,
            "IncidentFromDate": _dt(event_ts), "IncidentToDate": _dt(incident_to),
            "InfoReceivedPSDate": _dt(info_received),
            "latitude": lat, "longitude": lng, "BriefFacts": narrative,
        })
        self.t["supp_case_meta"].append({
            "CaseMasterID": cm_id, "demo_tag": tag, "narrative_lang": nlang,
            "source_batch": "SYN-2026-07", "source_record_id": crime_no})

        # sections cited
        secs = list(cat[7])
        if rng.random() < cfg.p_multi_offence:
            extra = rng.choice(["IPC-504", "IPC-506", "IPC-323"])
            if extra not in secs:
                secs.append(extra)
        act_order, seen_acts = {}, []
        for j, sec_key in enumerate(secs):
            statute, code = ref.STATUTE_SECTIONS[sec_key][0], ref.STATUTE_SECTIONS[sec_key][1]
            if statute not in act_order:
                seen_acts.append(statute)
                act_order[statute] = len(seen_acts)
            self.t["ActSectionAssociation"].append({
                "CaseMasterID": cm_id, "ActID": statute, "SectionID": code,
                "ActOrderID": act_order[statute], "SectionOrderID": j + 1})

        # complainant (NDPS/suo-motu: the SHO; else the victim, or a relative proxy)
        if category_id == "CAT-NDPS":
            sho = self._emp_by_id[self._sho[unit_id]]
            self.t["ComplainantDetails"].append({
                "ComplainantID": self._next("complainant"), "CaseMasterID": cm_id,
                "ComplainantName": sho["FirstName"],
                "AgeYear": 2026 - int(sho["EmployeeDOB"][:4]),
                "OccupationID": 9, "ReligionID": _weighted_choice(
                    rng, [r[0] for r in ref.RELIGIONS], ref.RELIGION_WEIGHTS),
                "CasteID": _weighted_choice(rng, [c[0] for c in ref.CASTES], ref.CASTE_WEIGHTS),
                "GenderID": sho["GenderID"]})
        else:
            comp = victim
            if rng.random() < cfg.p_proxy_complainant:
                comp = self.ind_by_id[self._get_victim_tid()]
            self.t["ComplainantDetails"].append({
                "ComplainantID": self._next("complainant"), "CaseMasterID": cm_id,
                "ComplainantName": f"{comp['first_rom']} {comp['sur_rom']}",
                "AgeYear": 2025 - comp["dob"].year,
                "OccupationID": comp["occupation_id"], "ReligionID": comp["religion_id"],
                "CasteID": comp["caste_id"], "GenderID": self._gender_id(comp["gender"])})
            # victim row (suo-motu NDPS has none)
            self.t["Victim"].append({
                "VictimMasterID": self._next("victim"), "CaseMasterID": cm_id,
                "VictimName": f"{victim['first_rom']} {victim['sur_rom']}",
                "AgeYear": 2025 - victim["dob"].year,
                "GenderID": self._gender_id(victim["gender"]),
                "VictimPolice": "1" if rng.random() < cfg.p_police_victim else "0"})

        # accused rows + extension + hidden ER truth
        accused_ids = []
        for k, otid in enumerate(offenders):
            ind = self.ind_by_id[otid]
            am_id = self._next("accused")
            accused_ids.append(am_id)
            age = 2025 - ind["dob"].year + rng.choice([0, 0, 0, 1, -1])
            self.t["Accused"].append({
                "AccusedMasterID": am_id, "CaseMasterID": cm_id,
                "AccusedName": self._drifted_name(ind),
                "AgeYear": "" if rng.random() < cfg.p_missing_age else age,
                "GenderID": self._gender_id(ind["gender"]), "PersonID": f"A{k+1}"})
            self.t["accused_extension"].append({
                "AccusedMasterID": am_id,
                "FatherName": ind["father_name"],
                "AddressText": "" if rng.random() < cfg.p_missing_address else
                f"{rng.randint(1, 200)}, {rng.choice(['1st', '2nd', '3rd'])} Cross, {ind['home']}",
                "PhoneMasked": _mask_phone(ind["phone"]),
                "DOB": "" if rng.random() < cfg.p_missing_dob else _d(ind["dob"])})
            self.t["_validation_entity_truth"].append({
                "accused_master_id": am_id, "true_individual_id": otid,
                "phone_masked": _mask_phone(ind["phone"])})
            self.fir_offenders[cm_id].append(otid)
            self.tid_to_firs[otid].append(cm_id)

        # arrests / surrenders (detected cases)
        if status in (2, 4):
            for am_id, otid in zip(accused_ids, offenders):
                if rng.random() > cfg.arrest_rate:
                    continue
                arrest_date = registered + timedelta(days=rng.randint(1, 45))
                arr_district = district_id
                if rng.random() < 0.08:
                    arr_district = ref.DISTRICT_IDS[rng.choice(ref.DISTRICTS)[0]]
                self.t["ArrestSurrender"].append({
                    "ArrestSurrenderID": self._next("arrest"), "CaseMasterID": cm_id,
                    "ArrestSurrenderTypeID": 2 if rng.random() < cfg.p_surrender else 1,
                    "ArrestSurrenderDate": _d(arrest_date),
                    "ArrestSurrenderStateId": ref.STATE_ID,
                    "ArrestSurrenderDistrictId": arr_district,
                    "PoliceStationID": unit_id,
                    "IOID": rng.choice(self._ios[unit_id]),
                    "CourtID": self._court_by_district[district_id],
                    "AccusedMasterID": am_id,
                    "IsAccused": "1",
                    "IsComplainantAccused": "1" if rng.random() < 0.005 else "0"})

        # chargesheet / final report (cstype A / B / C)
        if status in (2, 3, 4, 5):
            lims = [ref.STATUTE_SECTIONS[s][6] for s in secs
                    if ref.STATUTE_SECTIONS[s][6] is not None]
            limit_days = max(lims) if lims else 60
            if status in (2, 4):
                cstype = "A"
                factor = rng.uniform(1.0, 1.35) if rng.random() < cfg.p_cs_late \
                    else rng.uniform(0.5, 0.98)
                cs_date = registered + timedelta(days=int(limit_days * factor))
            elif status == 5:
                cstype = "B"
                cs_date = registered + timedelta(days=rng.randint(30, 90))
            else:
                cstype = "C"
                cs_date = registered + timedelta(days=rng.randint(60, 180))
            self.t["ChargesheetDetails"].append({
                "CSID": self._next("cs"), "CaseMasterID": cm_id,
                "csdate": _dt(cs_date.replace(hour=rng.randint(10, 17), minute=0, second=0)),
                "cstype": cstype,
                "PolicePersonID": rng.choice(self._ios[unit_id])})

        # per-case quality (summary only; runtime DQ is derived by the analytics adapter)
        q = 1.0
        if lat == "":
            q -= 0.15
        if bad_order:
            q -= 0.25
        if not offenders and status == 3:
            q -= 0.05
        self._case_quality.append(max(0.2, q))
        return cm_id

    # ==============================================================================
    # LINK EDGES (truth-level network; shared_phone edges exist only via the
    # accused_extension signal — the adapter's official-only mode filters them out)
    # ==============================================================================
    def build_link_edges(self):
        eid = 0
        seen = {}

        def add(a, b, etype, fir=None):
            nonlocal eid
            if a == b:
                return
            key = (min(a, b), max(a, b), etype)
            if key in seen:
                row = seen[key]
                row["weight"] += 1
                if fir and fir not in row["_firs"]:
                    row["_firs"].append(fir)
                return
            eid += 1
            seen[key] = {"id": f"E{eid:06d}", "src_canonical_id": a, "dst_canonical_id": b,
                         "edge_type": etype, "weight": 1, "_firs": [fir] if fir else []}

        for cm_id, offs in self.fir_offenders.items():
            for i in range(len(offs)):
                for j in range(i + 1, len(offs)):
                    add(offs[i], offs[j], "co_accused", cm_id)
        for phone, tids in self.phone_pool.items():
            for i in range(len(tids)):
                for j in range(i + 1, len(tids)):
                    add(tids[i], tids[j], "shared_phone")
        by_sm = defaultdict(list)
        for c in self.t["CaseMaster"]:
            ym = c["IncidentFromDate"][:7]
            for otid in self.fir_offenders.get(c["CaseMasterID"], []):
                by_sm[(c["PoliceStationID"], ym)].append(otid)
        for _bucket, tids in by_sm.items():
            tids = list(dict.fromkeys(tids))[:25]
            for i in range(len(tids)):
                for j in range(i + 1, len(tids)):
                    add(tids[i], tids[j], "co_location")
        for a, b in getattr(self, "_gang_kinship", []):
            add(a, b, "kinship")

        for row in seen.values():
            if row["edge_type"] == "co_location" and row["weight"] < 2:
                continue
            row["evidence_fir_ids"] = json.dumps(row.pop("_firs"))
            row["first_seen_ts"] = ""
            row["last_seen_ts"] = ""
            self.t["link_edge"].append(row)

    # ==============================================================================
    # ORCHESTRATION / OUTPUT
    # ==============================================================================
    def generate(self):
        self.build_masters()
        self.build_individuals()
        self.build_gang_scenario()
        remaining = max(0, self.cfg.num_firs - len(self.t["CaseMaster"]))
        cats = [c[0] for c in ref.CRIME_CATEGORIES]
        freq = {
            "CAT-CHAIN": 1.4, "CAT-BURGL": 1.1, "CAT-THEFT": 1.6, "CAT-MVTHEFT": 1.2,
            "CAT-ROB": 0.7, "CAT-FRAUD": 1.3, "CAT-CYBER": 0.9, "CAT-HURT": 1.5,
            "CAT-MURDER": 0.25, "CAT-ATTMUR": 0.3, "CAT-NDPS": 0.6, "CAT-WOMEN": 0.8,
            "CAT-DOWRY": 0.4, "CAT-MISSING": 0.5, "CAT-INTIM": 0.7,
        }
        cat_weights = [freq.get(c, 0.5) for c in cats]
        for _ in range(remaining):
            self._emit_case(category_id=_weighted_choice(self.rng, cats, cat_weights))
        self.build_link_edges()
        return self.t

    FIELDNAMES = {
        "State": ["StateID", "StateName", "NationalityID", "Active"],
        "District": ["DistrictID", "DistrictName", "StateID", "Active"],
        "UnitType": ["UnitTypeID", "UnitTypeName", "CityDistState", "Hierarchy", "Active"],
        "Unit": ["UnitID", "UnitName", "TypeID", "ParentUnit", "NationalityID",
                 "StateID", "DistrictID", "Active"],
        "Rank": ["RankID", "RankName", "Hierarchy", "Active"],
        "Designation": ["DesignationID", "DesignationName", "Active", "SortOrder"],
        "Employee": ["EmployeeID", "DistrictID", "UnitID", "RankID", "DesignationID", "KGID",
                     "FirstName", "EmployeeDOB", "GenderID", "BloodGroupID",
                     "PhysicallyChallenged", "AppointmentDate"],
        "Court": ["CourtID", "CourtName", "DistrictID", "StateID", "Active"],
        "CaseCategory": ["CaseCategoryID", "LookupValue"],
        "GravityOffence": ["GravityOffenceID", "LookupValue"],
        "CaseStatusMaster": ["CaseStatusID", "CaseStatusName"],
        "CasteMaster": ["caste_master_id", "caste_master_name"],
        "ReligionMaster": ["ReligionID", "ReligionName"],
        "OccupationMaster": ["OccupationID", "OccupationName"],
        "CrimeHead": ["CrimeHeadID", "CrimeGroupName", "Active"],
        "CrimeSubHead": ["CrimeSubHeadID", "CrimeHeadID", "CrimeHeadName", "SeqID"],
        "Act": ["ActCode", "ActDescription", "ShortName", "Active"],
        "Section": ["ActCode", "SectionCode", "SectionDescription", "Active"],
        "CrimeHeadActSection": ["CrimeHeadID", "ActCode", "SectionCode"],
        "CaseMaster": ["CaseMasterID", "CrimeNo", "CaseNo", "CrimeRegisteredDate",
                       "PolicePersonID", "PoliceStationID", "CaseCategoryID", "GravityOffenceID",
                       "CrimeMajorHeadID", "CrimeMinorHeadID", "CaseStatusID", "CourtID",
                       "IncidentFromDate", "IncidentToDate", "InfoReceivedPSDate",
                       "latitude", "longitude", "BriefFacts"],
        "ComplainantDetails": ["ComplainantID", "CaseMasterID", "ComplainantName", "AgeYear",
                               "OccupationID", "ReligionID", "CasteID", "GenderID"],
        "Victim": ["VictimMasterID", "CaseMasterID", "VictimName", "AgeYear",
                   "GenderID", "VictimPolice"],
        "Accused": ["AccusedMasterID", "CaseMasterID", "AccusedName", "AgeYear",
                    "GenderID", "PersonID"],
        "ActSectionAssociation": ["CaseMasterID", "ActID", "SectionID",
                                  "ActOrderID", "SectionOrderID"],
        "ArrestSurrender": ["ArrestSurrenderID", "CaseMasterID", "ArrestSurrenderTypeID",
                            "ArrestSurrenderDate", "ArrestSurrenderStateId",
                            "ArrestSurrenderDistrictId", "PoliceStationID", "IOID", "CourtID",
                            "AccusedMasterID", "IsAccused", "IsComplainantAccused"],
        "ChargesheetDetails": ["CSID", "CaseMasterID", "csdate", "cstype", "PolicePersonID"],
        "supp_gender": ["GenderID", "GenderName"],
        "supp_unit_geo": ["UnitID", "lat", "lng", "jurisdiction_type"],
        "supp_district_info": ["DistrictID", "LegacyID", "Region", "PoliceRange",
                               "centroid_lat", "centroid_lng"],
        "supp_socioeconomic": ["DistrictID", "population", "area_sq_km", "urbanization_pct",
                               "literacy_pct", "per_capita_income_idx",
                               "youth_unemployment_pct", "population_year"],
        "supp_statute": ["section_id", "ActCode", "SectionCode", "statute", "code", "title",
                         "ipc_equivalent", "bns_equivalent", "cognizable", "limitation_days"],
        "accused_extension": ["AccusedMasterID", "FatherName", "AddressText",
                              "PhoneMasked", "DOB"],
        "supp_case_meta": ["CaseMasterID", "demo_tag", "narrative_lang",
                           "source_batch", "source_record_id"],
        "link_edge": ["id", "src_canonical_id", "dst_canonical_id", "edge_type", "weight",
                      "evidence_fir_ids", "first_seen_ts", "last_seen_ts"],
        "_validation_entity_truth": ["accused_master_id", "true_individual_id", "phone_masked"],
    }

    def write(self):
        os.makedirs(self.cfg.output_dir, exist_ok=True)
        for table, rows in self.t.items():
            path = os.path.join(self.cfg.output_dir, f"{table}.csv")
            fn = self.FIELDNAMES.get(table) or (list(rows[0].keys()) if rows else [])
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)
        self._write_summary()

    def _write_summary(self):
        cases = self.t["CaseMaster"]
        by_cat = defaultdict(int)
        by_dist = defaultdict(int)
        by_status = defaultdict(int)
        subhead_name = {v[0]: v[2] for v in ref.CRIME_SUBHEADS.values()}
        status_name = dict(ref.CASE_STATUSES)
        unit_district = {u["UnitID"]: u["DistrictID"] for u in self.t["Unit"]}
        legacy_of = {d["DistrictID"]: d["LegacyID"] for d in self.t["supp_district_info"]}
        for r in cases:
            by_cat[subhead_name[r["CrimeMinorHeadID"]]] += 1
            by_dist[legacy_of[unit_district[r["PoliceStationID"]]]] += 1
            by_status[status_name[r["CaseStatusID"]]] += 1
        dq = sum(self._case_quality) / max(1, len(self._case_quality))
        accused_rows = len(self.t["Accused"])
        distinct_tids = len(set(t["true_individual_id"]
                                for t in self.t["_validation_entity_truth"]))
        summary = {
            "seed": self.cfg.seed,
            "schema": "official-KSP-ER-2026-07",
            "counts": {t: len(rows) for t, rows in sorted(self.t.items())},
            "fir_by_category": dict(by_cat),
            "fir_by_district": dict(by_dist),
            "fir_by_status": dict(by_status),
            "avg_fir_data_quality": round(dq, 3),
            "distinct_true_individuals_referenced": distinct_tids,
            "person_raw_records": accused_rows,
            "duplicate_person_records (ER target)": accused_rows - distinct_tids,
            "gang_scenario": {
                "kingpin_tid": getattr(self, "_gang_kingpin", None),
                "members": getattr(self, "_gang_tids", []),
                "shared_phone_masked": _mask_phone(getattr(self, "_gang_phone", "")),
            },
        }
        with open(os.path.join(self.cfg.output_dir, "summary.json"), "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        return summary
