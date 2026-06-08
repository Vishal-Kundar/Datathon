"""
generator.py — the dirty-by-design synthetic Karnataka crime data engine.

Produces tables matching docs/03-data-model.md:
  master_district, master_police_station, master_crime_category,
  master_statute_section, master_socioeconomic,
  fir, fir_section, person_raw, link_edge,
  plus _validation_entity_truth (hidden ground truth for measuring entity resolution).

Pure standard library (no third-party deps) so it runs anywhere, including offline.
Deterministic given a seed.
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
# Config (overridable from generate.py CLI)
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
        self.p_name_variant = kw.get("p_name_variant", 0.45)   # reappearing person spelled differently
        self.p_missing_dob = kw.get("p_missing_dob", 0.28)
        self.p_missing_latlng = kw.get("p_missing_latlng", 0.15)
        self.p_missing_address = kw.get("p_missing_address", 0.20)
        self.p_bad_ordering = kw.get("p_bad_ordering", 0.05)   # event_ts after registered_ts etc.
        self.p_multi_offence = kw.get("p_multi_offence", 0.30)
        self.p_pii_leak = kw.get("p_pii_leak", 0.10)           # phone/name embedded in narrative (redaction demo)
        self.shared_phone_group_frac = kw.get("shared_phone_group_frac", 0.12)
        self.repeat_offender_frac = kw.get("repeat_offender_frac", 0.18)


# ----------------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------------
def _sha(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()

def _mask_phone(phone: str) -> str:
    return phone[:2] + "******" + phone[-2:] if phone else ""

def _jitter(lat: float, lng: float, km: float, rng: random.Random):
    # ~111 km per degree latitude; longitude scaled by cos(lat)
    dlat = (rng.uniform(-km, km)) / 111.0
    dlng = (rng.uniform(-km, km)) / (111.0 * max(0.2, math.cos(math.radians(lat))))
    return round(lat + dlat, 6), round(lng + dlng, 6)

def _weighted_choice(rng: random.Random, items, weights):
    return rng.choices(items, weights=weights, k=1)[0]


class CrimeDataGenerator:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.rng = random.Random(cfg.seed)
        # output tables
        self.t = defaultdict(list)
        # working state
        self.individuals = []          # hidden truth population (offender/criminal pool)
        self.victims = []              # mostly-unique victim/complainant pool
        self._vic_seq = 0
        self.ind_by_id = {}
        self.phone_pool = {}           # phone -> list of tids (to create shared phones)
        self.raw_to_true = {}          # raw_person_id -> true individual id (ER ground truth)
        self.fir_offenders = defaultdict(list)   # fir_id -> [tid]
        self.tid_to_firs = defaultdict(list)     # tid -> [fir_id]
        self._raw_seq = 0
        self._gang_tids = []

    # ---- masters -----------------------------------------------------------------
    def build_masters(self):
        for (did, name, div, lat, lng, pop, area, urb, lit, pci, yu) in ref.DISTRICTS:
            self.t["master_district"].append({
                "district_id": did, "name": name, "region": div,
                "police_range": div + " Range", "centroid_lat": lat, "centroid_lng": lng,
            })
            self.t["master_socioeconomic"].append({
                "district_id": did, "population": pop, "area_sq_km": area,
                "urbanization_pct": urb, "literacy_pct": lit,
                "per_capita_income_idx": pci, "youth_unemployment_pct": yu,
                "population_year": 2011,
            })
        # stations
        for (did, name, div, lat, lng, *_rest) in ref.DISTRICTS:
            stations = ref.STATIONS.get(did)
            if not stations:
                stations = [(tmpl.format(name=name), jt) for tmpl, jt in ref.DEFAULT_STATION_TYPES]
            for i, (sname, jt) in enumerate(stations):
                slat, slng = _jitter(lat, lng, 8.0, self.rng)
                sanc = self.rng.randint(40, 180)
                self.t["master_police_station"].append({
                    "station_id": f"{did}-PS{i+1:02d}", "name": sname, "district_id": did,
                    "lat": slat, "lng": slng, "jurisdiction_type": jt,
                    "sanctioned_strength": sanc,
                    "current_strength": int(sanc * self.rng.uniform(0.62, 0.95)),
                })
        # crime categories
        for (cid, name, group, heinous, night, fest, urban, sections) in ref.CRIME_CATEGORIES:
            self.t["master_crime_category"].append({
                "category_id": cid, "name": name, "group": group, "is_heinous": heinous,
            })
        # statute sections
        for code, (statute, c, title, ipc_eq, bns_eq, cog, lim) in ref.STATUTE_SECTIONS.items():
            self.t["master_statute_section"].append({
                "section_id": code, "statute": statute, "code": c, "title": title,
                "ipc_equivalent": ipc_eq, "bns_equivalent": bns_eq,
                "cognizable": cog, "limitation_days": lim if lim is not None else "",
            })
        # index helpers
        self._stations_by_district = defaultdict(list)
        for s in self.t["master_police_station"]:
            self._stations_by_district[s["district_id"]].append(s)
        self._district_rows = self.t["master_district"]
        self._socio = {r["district_id"]: r for r in self.t["master_socioeconomic"]}

    # ---- true population ---------------------------------------------------------
    def _make_name(self, gender):
        first = self.rng.choice(ref.MALE_FIRST if gender == "M" else ref.FEMALE_FIRST)
        sur = self.rng.choice(ref.SURNAMES)
        return first, sur

    def build_individuals(self):
        cfg = self.cfg
        for i in range(cfg.num_individuals):
            tid = f"TID{i+1:06d}"
            gender = "M" if self.rng.random() < 0.78 else "F"   # offenders skew male
            (first_rom, first_kn), (sur_rom, sur_kn) = self._make_name(gender)
            age = self.rng.randint(18, 62)
            dob = datetime(2025, 1, 1) - timedelta(days=age * 365 + self.rng.randint(0, 364))
            home = self.rng.choice(self._district_rows)["district_id"]
            phone = "9" + "".join(self.rng.choice("0123456789") for _ in range(9))
            ind = {
                "tid": tid, "first_rom": first_rom, "first_kn": first_kn,
                "sur_rom": sur_rom, "sur_kn": sur_kn, "gender": gender,
                "dob": dob, "home": home, "phone": phone,
                "is_repeat": self.rng.random() < cfg.repeat_offender_frac,
                "sensitive": self.rng.choice(["GEN", "OBC", "SC", "ST", "MIN"]),
            }
            self.individuals.append(ind)
            self.ind_by_id[tid] = ind

        # shared phones: cluster a fraction of individuals into phone-sharing groups
        n_shared = int(len(self.individuals) * cfg.shared_phone_group_frac)
        shared = self.rng.sample(self.individuals, n_shared)
        g = 0
        while shared:
            group = shared[:self.rng.randint(2, 4)]
            shared = shared[len(group):]
            common_phone = group[0]["phone"]
            for m in group:
                m["phone"] = common_phone
            self.phone_pool[common_phone] = [m["tid"] for m in group]
            g += 1

    def _get_victim_tid(self):
        """Victims/complainants are MOSTLY UNIQUE (a person is rarely a repeat victim),
        unlike offenders — so they are not part of the entity-resolution dedup target."""
        if self.victims and self.rng.random() < 0.08:   # occasional serial victim / repeat complainant
            return self.rng.choice(self.victims)["tid"]
        self._vic_seq += 1
        tid = f"VIC{self._vic_seq:06d}"
        gender = "M" if self.rng.random() < 0.5 else "F"
        (fr, fk), (sr, sk) = self._make_name(gender)
        age = self.rng.randint(18, 75)
        dob = datetime(2025, 1, 1) - timedelta(days=age * 365 + self.rng.randint(0, 364))
        phone = "9" + "".join(self.rng.choice("0123456789") for _ in range(9))
        ind = {"tid": tid, "first_rom": fr, "first_kn": fk, "sur_rom": sr, "sur_kn": sk,
               "gender": gender, "dob": dob,
               "home": self.rng.choice(self._district_rows)["district_id"],
               "phone": phone, "is_repeat": False,
               "sensitive": self.rng.choice(["GEN", "OBC", "SC", "ST", "MIN"])}
        self.victims.append(ind)
        self.ind_by_id[tid] = ind
        return tid

    # ---- planted gang scenario (dense demo network with a clear kingpin) ---------
    def build_gang_scenario(self):
        """A 10-person chain-snatching gang in Bengaluru Urban with a clear central node."""
        blr_stations = self._stations_by_district["BLR-U"]
        gang = []
        kingpin = None
        for k in range(10):
            ind = self.individuals[self.rng.randrange(len(self.individuals))]
            ind["home"] = "BLR-U"
            ind["is_repeat"] = True
            ind["gang"] = "Koramangala chain gang"
            gang.append(ind["tid"])
            if k == 0:
                kingpin = ind["tid"]
                ind["role_in_gang"] = "kingpin"
        self._gang_tids = gang
        self._gang_kingpin = kingpin
        self._gang_phone = self.ind_by_id[kingpin]["phone"]
        # a subset share the kingpin's phone (a planted strong-but-careful signal)
        for tid in gang[1:4]:
            self.ind_by_id[tid]["phone"] = self._gang_phone
        self.phone_pool.setdefault(self._gang_phone, [])
        self.phone_pool[self._gang_phone] = list(set(self.phone_pool[self._gang_phone] + gang[:4]))
        # kinship edges (two pairs are brothers) — planted for the kinship edge type
        self._gang_kinship = [(gang[1], gang[2]), (gang[4], gang[5])]
        # spree of chain-snatching FIRs tied to the gang (kingpin appears in most → high centrality)
        spree_station = self.rng.choice(blr_stations)
        base = datetime(2025, 6, 1)
        for s in range(22):
            members = [kingpin] if self.rng.random() < 0.8 else []
            members += self.rng.sample([t for t in gang if t != kingpin], self.rng.randint(1, 2))
            members = list(dict.fromkeys(members))
            ev = base + timedelta(days=self.rng.randint(0, 75), hours=self.rng.randint(19, 23))
            self._emit_fir(category_id="CAT-CHAIN", district_id="BLR-U",
                           station=spree_station, event_ts=ev, offenders=members,
                           force_detected=True, tag="GANG-SPREE")

    # ---- FIR emission ------------------------------------------------------------
    def _pick_district_for(self, cat):
        urban_bias = cat[6]
        rows, weights = [], []
        for r in self._district_rows:
            did = r["district_id"]
            urb = self._socio[did]["urbanization_pct"] / 100.0
            pop = self._socio[did]["population"]
            tilt = 0.3 + urban_bias * urb + (1 - urban_bias) * (1 - urb)
            rows.append(did)
            weights.append(pop * tilt)
        return _weighted_choice(self.rng, rows, weights)

    def _event_time(self, cat):
        cfg = self.cfg
        night = cat[4]
        span = (cfg.date_end - cfg.date_start).days
        day = self.rng.randint(0, span)
        d = cfg.date_start + timedelta(days=day)
        # festival spike for property-type categories
        if cat[5] > 1.0 and self.rng.random() < (1 - 1.0 / cat[5]):
            mo, ds, de, _lbl = self.rng.choice(ref.FESTIVAL_WINDOWS)
            yr = self.rng.choice([cfg.date_start.year, cfg.date_start.year + 1, cfg.date_end.year])
            try:
                d = datetime(yr, mo, self.rng.randint(ds, de))
            except ValueError:
                pass
        hour = self.rng.choice(list(range(18, 24)) + list(range(0, 5))) if self.rng.random() < night \
            else self.rng.randint(5, 17)
        return d.replace(hour=hour, minute=self.rng.randint(0, 59))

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
        # PII leak (for redaction demo): sometimes append a raw phone/name
        if self.rng.random() < self.cfg.p_pii_leak:
            text += f" Contact mobile: {extra.get('victim_phone','9' + '8'*9)}."
        return text, ("mixed" if lang == "kn" and "en" in tmpl else lang)

    def _new_raw_person(self, tid, fir_id, role):
        ind = self.ind_by_id[tid]
        self._raw_seq += 1
        rid = f"RP{self._raw_seq:07d}"
        # name noise: reappearing person sometimes spelled differently
        first = ind["first_rom"]
        if self.rng.random() < self.cfg.p_name_variant and first in ref.TRANSLIT_VARIANTS:
            first = self.rng.choice(ref.TRANSLIT_VARIANTS[first])
        sur = ind["sur_rom"]
        if self.rng.random() < self.cfg.p_name_variant * 0.5 and sur in ref.TRANSLIT_VARIANTS:
            sur = self.rng.choice(ref.TRANSLIT_VARIANTS[sur])
        name = f"{first} {sur}"
        name_translit = f"{ind['first_kn']} {ind['sur_kn']}"
        dob = "" if self.rng.random() < self.cfg.p_missing_dob else ind["dob"].strftime("%Y-%m-%d")
        addr = "" if self.rng.random() < self.cfg.p_missing_address \
            else f"{self.rng.randint(1,200)}, {self.rng.choice(['1st','2nd','3rd'])} Cross, {ind['home']}"
        quality = 1.0
        if not dob: quality -= 0.18
        if not addr: quality -= 0.12
        if first != ind["first_rom"]: quality -= 0.12   # spelling drift hurts quality
        rec = {
            "raw_person_id": rid, "fir_id": fir_id, "role": role,
            "name": name, "name_translit": name_translit, "alias_text": "",
            "dob": dob, "age_stated": "" if not dob else (2025 - int(dob[:4])),
            "gender": ind["gender"],
            "address_text": addr, "phone_masked": _mask_phone(ind["phone"]),
            "gov_id_masked": "XXXX-XXXX-" + "".join(self.rng.choice("0123456789") for _ in range(4)),
            "occupation": self.rng.choice(["labourer", "driver", "vendor", "unemployed",
                                           "shopkeeper", "farmer", "student", "private"]),
            "sensitive_attrs": json.dumps({"social_category": ind["sensitive"]}),
            "source_record_id": rid,
            "data_quality_score": round(max(0.2, quality), 3),
        }
        self.t["person_raw"].append(rec)
        self.raw_to_true[rid] = tid
        self.t["_validation_entity_truth"].append(
            {"raw_person_id": rid, "true_individual_id": tid, "phone_masked": _mask_phone(ind["phone"])})
        return rec

    def _emit_fir(self, category_id, district_id=None, station=None, event_ts=None,
                  offenders=None, force_detected=False, tag=""):
        cfg = self.cfg
        cat = self._category_by_id(category_id)
        if district_id is None:
            district_id = self._pick_district_for(cat)
        if station is None:
            station = self.rng.choice(self._stations_by_district[district_id])
        if event_ts is None:
            event_ts = self._event_time(cat)

        fir_id = f"{district_id}-{event_ts.year}-{len(self.t['fir'])+1:06d}"

        # reporting delay
        delay_days = self.rng.choice([0, 0, 0, 1, 1, 2, 3, 7, 15])
        registered_ts = event_ts + timedelta(days=delay_days, hours=self.rng.randint(0, 12))
        bad_order = self.rng.random() < cfg.p_bad_ordering
        if bad_order:   # inject impossible/typo ordering
            registered_ts = event_ts - timedelta(days=self.rng.randint(1, 5))

        # location
        if self.rng.random() < cfg.p_missing_latlng:
            lat, lng = "", ""
        else:
            lat, lng = _jitter(station["lat"], station["lng"], 3.0, self.rng)

        # offenders / victim
        if offenders is None:
            offenders = []
            n_off = self.rng.choices([0, 1, 1, 2, 3], weights=[3, 5, 4, 2, 1])[0]
            for _ in range(n_off):
                # reuse a repeat offender sometimes (creates the entity-resolution problem)
                pool = [i for i in self.individuals if i["is_repeat"]]
                if pool and self.rng.random() < 0.55:
                    offenders.append(self.rng.choice(pool)["tid"])
                else:
                    offenders.append(self.rng.choice(self.individuals)["tid"])
            offenders = list(dict.fromkeys(offenders))

        victim_tid = self._get_victim_tid()
        victim = self.ind_by_id[victim_tid]
        station_name = station["name"]
        place_text = f"near {station_name}"

        accused_name = ""
        if offenders:
            a = self.ind_by_id[offenders[0]]
            accused_name = f"{a['first_rom']} {a['sur_rom']}"
        narrative, nlang = self._fill_narrative(
            category_id, f"{victim['first_rom']} {victim['sur_rom']}", accused_name, station_name, event_ts,
            {"age": 2025 - victim["dob"].year, "gender": victim["gender"],
             "victim_phone": victim["phone"]})

        # status / disposition (realistic detected/undetected + pendency)
        if force_detected:
            status = "chargesheeted"
        else:
            status = self.rng.choices(
                ["under_investigation", "chargesheeted", "closed_undetected", "disposed"],
                weights=[28, 22, 38, 12])[0]
        disposition = ""
        if status in ("chargesheeted", "disposed"):
            disposition = self.rng.choices(["pending", "conviction", "acquittal"],
                                           weights=[55, 20, 25])[0]

        # data quality for the FIR
        q = 1.0
        if lat == "": q -= 0.15
        if bad_order: q -= 0.25
        if not offenders and status == "closed_undetected": q -= 0.05

        fir = {
            "fir_id": fir_id, "station_id": station["station_id"], "district_id": district_id,
            "registered_ts": registered_ts.strftime("%Y-%m-%d %H:%M"),
            "event_ts": event_ts.strftime("%Y-%m-%d %H:%M"),
            "category_id": category_id, "narrative_text": narrative, "narrative_lang": nlang,
            "lat": lat, "lng": lng, "place_text": place_text,
            "mo_text": self._mo_text(category_id),
            "status": status, "disposition": disposition,
            "source_batch": "SYN-2026-06", "source_record_id": fir_id,
            "data_quality_score": round(max(0.2, q), 3),
            "demo_tag": tag,
        }
        self.t["fir"].append(fir)

        # sections
        secs = list(cat[7])
        if self.rng.random() < cfg.p_multi_offence:
            extra = self.rng.choice(["IPC-504", "IPC-506", "IPC-323"])
            if extra not in secs:
                secs.append(extra)
        for j, sec in enumerate(secs):
            self.t["fir_section"].append({
                "id": f"{fir_id}-S{j+1}", "fir_id": fir_id, "section_id": sec,
                "is_primary": (j == 0),
            })

        # persons
        self._new_raw_person(victim_tid, fir_id, "victim" if cat[2] != "ndps" else "complainant")
        for k, otid in enumerate(offenders):
            role = "co_accused" if k > 0 else "offender"
            self._new_raw_person(otid, fir_id, role)
            self.fir_offenders[fir_id].append(otid)
            self.tid_to_firs[otid].append(fir_id)
        return fir_id

    def _mo_text(self, cat_id):
        mos = {
            "CAT-CHAIN": "Two-wheeler borne, targets lone pedestrians wearing gold, snatch-and-ride",
            "CAT-BURGL": "Targets locked houses during festival travel, entry via rear door",
            "CAT-MVTHEFT": "Master-key / lever on parked two-wheelers near markets",
            "CAT-FRAUD": "OTP / impersonation of bank or delivery agent",
            "CAT-ROB": "Armed, intercepts on isolated stretch after dark",
            "CAT-NDPS": "Peddling near transport hubs",
        }
        return mos.get(cat_id, "")

    # ---- link edges --------------------------------------------------------------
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
            row = {"id": f"E{eid:06d}", "src_canonical_id": a, "dst_canonical_id": b,
                   "edge_type": etype, "weight": 1, "_firs": [fir] if fir else []}
            seen[key] = row
        # co-accused (same FIR offenders)
        for fir_id, offs in self.fir_offenders.items():
            for i in range(len(offs)):
                for j in range(i + 1, len(offs)):
                    add(offs[i], offs[j], "co_accused", fir_id)
        # shared phone
        for phone, tids in self.phone_pool.items():
            for i in range(len(tids)):
                for j in range(i + 1, len(tids)):
                    add(tids[i], tids[j], "shared_phone")
        # co-location: offenders who operated at the SAME station in the SAME month
        # (meaningful + bounded — avoids the all-pairs-ever explosion).
        by_sm = defaultdict(list)   # (station_id, YYYY-MM) -> [tid]
        for fir in self.t["fir"]:
            ym = fir["event_ts"][:7]
            for otid in self.fir_offenders.get(fir["fir_id"], []):
                by_sm[(fir["station_id"], ym)].append(otid)
        for bucket, tids in by_sm.items():
            tids = list(dict.fromkeys(tids))[:25]   # unique offenders, capped per bucket
            for i in range(len(tids)):
                for j in range(i + 1, len(tids)):
                    add(tids[i], tids[j], "co_location")
        # planted kinship
        for a, b in getattr(self, "_gang_kinship", []):
            add(a, b, "kinship")

        for row in seen.values():
            # keep only MEANINGFUL co-location (repeated), not one-off coincidences
            if row["edge_type"] == "co_location" and row["weight"] < 2:
                continue
            row["evidence_fir_ids"] = json.dumps(row.pop("_firs"))
            row["first_seen_ts"] = ""
            row["last_seen_ts"] = ""
            self.t["link_edge"].append(row)

    # ---- orchestration -----------------------------------------------------------
    def generate(self):
        self.build_masters()
        self.build_individuals()
        self.build_gang_scenario()
        remaining = max(0, self.cfg.num_firs - len(self.t["fir"]))
        cats = [c[0] for c in ref.CRIME_CATEGORIES]
        # relative frequency per category id (property/volume crimes dominate real FIR mixes)
        freq = {
            "CAT-CHAIN": 1.4, "CAT-BURGL": 1.1, "CAT-THEFT": 1.6, "CAT-MVTHEFT": 1.2,
            "CAT-ROB": 0.7, "CAT-FRAUD": 1.3, "CAT-CYBER": 0.9, "CAT-HURT": 1.5,
            "CAT-MURDER": 0.25, "CAT-ATTMUR": 0.3, "CAT-NDPS": 0.6, "CAT-WOMEN": 0.8,
            "CAT-DOWRY": 0.4, "CAT-MISSING": 0.5, "CAT-INTIM": 0.7,
        }
        cat_weights = [freq.get(c, 0.5) for c in cats]
        for _ in range(remaining):
            cid = _weighted_choice(self.rng, cats, cat_weights)
            self._emit_fir(category_id=cid)
        self.build_link_edges()
        return self.t

    # ---- output ------------------------------------------------------------------
    def write(self):
        os.makedirs(self.cfg.output_dir, exist_ok=True)
        fieldnames = {
            "master_district": ["district_id", "name", "region", "police_range", "centroid_lat", "centroid_lng"],
            "master_socioeconomic": ["district_id", "population", "area_sq_km", "urbanization_pct",
                                     "literacy_pct", "per_capita_income_idx", "youth_unemployment_pct", "population_year"],
            "master_police_station": ["station_id", "name", "district_id", "lat", "lng",
                                      "jurisdiction_type", "sanctioned_strength", "current_strength"],
            "master_crime_category": ["category_id", "name", "group", "is_heinous"],
            "master_statute_section": ["section_id", "statute", "code", "title", "ipc_equivalent",
                                       "bns_equivalent", "cognizable", "limitation_days"],
            "fir": ["fir_id", "station_id", "district_id", "registered_ts", "event_ts", "category_id",
                    "narrative_text", "narrative_lang", "lat", "lng", "place_text", "mo_text",
                    "status", "disposition", "source_batch", "source_record_id", "data_quality_score", "demo_tag"],
            "fir_section": ["id", "fir_id", "section_id", "is_primary"],
            "person_raw": ["raw_person_id", "fir_id", "role", "name", "name_translit", "alias_text",
                           "dob", "age_stated", "gender", "address_text", "phone_masked", "gov_id_masked",
                           "occupation", "sensitive_attrs", "source_record_id", "data_quality_score"],
            "link_edge": ["id", "src_canonical_id", "dst_canonical_id", "edge_type", "weight",
                          "evidence_fir_ids", "first_seen_ts", "last_seen_ts"],
            "_validation_entity_truth": ["raw_person_id", "true_individual_id", "phone_masked"],
        }
        for table, rows in self.t.items():
            path = os.path.join(self.cfg.output_dir, f"{table}.csv")
            fn = fieldnames.get(table) or (list(rows[0].keys()) if rows else [])
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)
        self._write_summary()

    def _write_summary(self):
        firs = self.t["fir"]
        by_cat = defaultdict(int)
        by_dist = defaultdict(int)
        by_status = defaultdict(int)
        for r in firs:
            by_cat[r["category_id"]] += 1
            by_dist[r["district_id"]] += 1
            by_status[r["status"]] += 1
        dq_fir = sum(float(r["data_quality_score"]) for r in firs) / max(1, len(firs))
        dup_persons = len(self.t["person_raw"]) - len(set(self.raw_to_true.values()))
        summary = {
            "seed": self.cfg.seed,
            "counts": {t: len(rows) for t, rows in self.t.items()},
            "fir_by_category": dict(by_cat),
            "fir_by_district": dict(by_dist),
            "fir_by_status": dict(by_status),
            "avg_fir_data_quality": round(dq_fir, 3),
            "distinct_true_individuals_referenced": len(set(self.raw_to_true.values())),
            "person_raw_records": len(self.t["person_raw"]),
            "duplicate_person_records (ER target)": dup_persons,
            "gang_scenario": {
                "kingpin_tid": getattr(self, "_gang_kingpin", None),
                "members": getattr(self, "_gang_tids", []),
                "shared_phone_masked": _mask_phone(getattr(self, "_gang_phone", "")),
            },
        }
        with open(os.path.join(self.cfg.output_dir, "summary.json"), "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        return summary
