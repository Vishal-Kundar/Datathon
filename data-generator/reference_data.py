"""
reference_data.py — Karnataka-grounded reference data for the synthetic crime generator.

Everything in here is HAND-AUTHORED to feel real to a Karnataka police officer:
real districts with approximate geography + population, real-ish police-station
names, an indicative IPC->BNS (2023) section mapping, Kannada name pools (script +
transliteration), and Kanglish FIR narrative templates with festival seasonality.

NOTE: population/socio-economic figures are approximate (Census-2011-era projections)
and section mappings are INDICATIVE for the prototype, not legal advice.
"""

# --------------------------------------------------------------------------------------
# Revenue divisions (KSP groups districts under these)
# --------------------------------------------------------------------------------------
DIVISIONS = ["Bengaluru", "Mysuru", "Belagavi", "Kalaburagi"]

# --------------------------------------------------------------------------------------
# Districts: (id, name, division, centroid_lat, centroid_lng, population, area_sq_km,
#            urbanization_pct, literacy_pct, per_capita_income_idx, youth_unemp_pct)
# Figures approximate; per_capita_income_idx is a relative proxy (Bengaluru Urban = 1.00).
# --------------------------------------------------------------------------------------
DISTRICTS = [
    ("BLR-U", "Bengaluru Urban",   "Bengaluru", 12.9716, 77.5946, 9_621_551,  2196, 90.9, 87.7, 1.00, 9.1),
    ("BLR-R", "Bengaluru Rural",   "Bengaluru", 13.2300, 77.5700,   990_923,  2259, 30.0, 77.9, 0.62, 11.4),
    ("RMN",   "Ramanagara",        "Bengaluru", 12.7200, 77.2800, 1_082_636,  3556, 24.0, 69.2, 0.55, 12.0),
    ("TMK",   "Tumakuru",          "Bengaluru", 13.3400, 77.1000, 2_678_980, 10597, 22.0, 75.1, 0.57, 11.8),
    ("SMG",   "Shivamogga",        "Bengaluru", 13.9300, 75.5700, 1_752_753,  8477, 35.0, 80.5, 0.61, 10.9),
    ("DVG",   "Davanagere",        "Bengaluru", 14.4700, 75.9200, 1_945_497,  4460, 32.3, 75.7, 0.58, 11.6),
    ("MYS",   "Mysuru",            "Mysuru",    12.2958, 76.6394, 3_001_127,  6854, 41.5, 72.8, 0.66, 10.2),
    ("DK",    "Dakshina Kannada",  "Mysuru",    12.8700, 74.8800, 2_089_649,  4560, 47.7, 88.6, 0.74, 8.4),
    ("UDP",   "Udupi",             "Mysuru",    13.3400, 74.7500, 1_177_361,  3880, 29.0, 86.2, 0.70, 8.9),
    ("MDY",   "Mandya",            "Mysuru",    12.5200, 76.9000, 1_805_769,  4961, 16.0, 70.4, 0.54, 12.3),
    ("HSN",   "Hassan",            "Mysuru",    13.0000, 76.1000, 1_776_421,  6814, 21.0, 75.9, 0.56, 11.7),
    ("BGM",   "Belagavi",          "Belagavi",  15.8497, 74.4977, 4_779_661, 13415, 25.0, 73.5, 0.57, 12.1),
    ("DWD",   "Dharwad",           "Belagavi",  15.3600, 75.1200, 1_847_023,  4263, 56.8, 80.0, 0.64, 10.6),
    ("VJP",   "Vijayapura",        "Belagavi",  16.8302, 75.7100, 2_177_331, 10494, 23.0, 67.2, 0.50, 13.2),
    ("KLB",   "Kalaburagi",        "Kalaburagi",17.3297, 76.8343, 2_566_326, 10951, 31.0, 64.9, 0.48, 13.8),
    ("BLY",   "Ballari",           "Kalaburagi",15.1394, 76.9214, 2_452_595,  8447, 38.0, 67.4, 0.52, 12.7),
    ("RCR",   "Raichur",           "Kalaburagi",16.2076, 77.3463, 1_928_812,  6839, 23.0, 59.6, 0.46, 14.1),
]

# --------------------------------------------------------------------------------------
# Police stations per district. Bengaluru/Mysuru/Mangaluru use real-ish station names;
# smaller districts get a Town + Rural + a couple of named stations.
# jurisdiction_type: urban | rural | commissionerate
# --------------------------------------------------------------------------------------
STATIONS = {
    "BLR-U": [
        ("Cubbon Park", "commissionerate"), ("Halasuru Gate", "commissionerate"),
        ("Commercial Street", "commissionerate"), ("Indiranagar", "commissionerate"),
        ("Koramangala", "commissionerate"), ("Whitefield", "commissionerate"),
        ("Electronic City", "commissionerate"), ("Banashankari", "commissionerate"),
        ("Jayanagar", "commissionerate"), ("Yeshwanthpur", "commissionerate"),
        ("KR Puram", "commissionerate"), ("Madiwala", "commissionerate"),
        ("Vijayanagar", "commissionerate"), ("Peenya", "commissionerate"),
    ],
    "BLR-R": [("Devanahalli Town", "rural"), ("Doddaballapura Town", "rural"),
              ("Hoskote", "rural"), ("Nelamangala", "rural")],
    "MYS": [("Devaraja", "commissionerate"), ("Lashkar", "commissionerate"),
            ("Krishnaraja", "commissionerate"), ("Vijayanagar (Mysuru)", "commissionerate"),
            ("Nazarbad", "commissionerate"), ("Mysuru Rural", "rural")],
    "DK": [("Mangaluru North", "commissionerate"), ("Mangaluru South", "commissionerate"),
           ("Pandeshwar", "commissionerate"), ("Barke", "commissionerate"),
           ("Bantwal Town", "rural"), ("Puttur Town", "rural")],
    "UDP": [("Udupi Town", "urban"), ("Manipal", "urban"), ("Kundapura", "rural")],
    "DWD": [("Hubballi City", "commissionerate"), ("Dharwad Town", "urban"),
            ("Gokul Road", "commissionerate"), ("Vidyanagar", "urban")],
    "BGM": [("Belagavi City", "urban"), ("Belagavi Rural", "rural"),
            ("Tilakwadi", "urban"), ("Gokak Town", "rural")],
    "KLB": [("Kalaburagi City", "urban"), ("Brahmpur", "urban"),
            ("Kalaburagi Rural", "rural"), ("Sedam", "rural")],
    # default generator (Town + Rural) is used for any district not listed above
}
DEFAULT_STATION_TYPES = [("{name} Town", "urban"), ("{name} Rural", "rural"),
                         ("{name} Extension", "urban")]

# --------------------------------------------------------------------------------------
# Crime categories.
#   weight        : relative frequency
#   group         : body | property | women_children | economic | cyber | ndps | other
#   is_heinous    : bool
#   night_bias    : 0..1 share of incidents in 18:00-04:00
#   festival_bias : multiplier applied during festival windows
#   urban_bias    : 0..1 (1 => concentrated in high-urbanization districts)
#   sections      : list of statute codes (keys into STATUTE_SECTIONS) typically cited
# --------------------------------------------------------------------------------------
CRIME_CATEGORIES = [
    ("CAT-CHAIN", "Chain snatching",      "property",        False, 0.62, 1.4, 0.85, ["IPC-379", "IPC-356", "IPC-392"]),
    ("CAT-BURGL", "House burglary",       "property",        False, 0.70, 2.2, 0.55, ["IPC-457", "IPC-380"]),
    ("CAT-THEFT", "Theft",                "property",        False, 0.45, 1.2, 0.50, ["IPC-379"]),
    ("CAT-MVTHEFT","Vehicle theft",       "property",        False, 0.55, 1.1, 0.70, ["IPC-379"]),
    ("CAT-ROB",   "Robbery",              "property",        True,  0.60, 1.2, 0.65, ["IPC-392", "IPC-397"]),
    ("CAT-FRAUD", "Cheating / online fraud","economic",      False, 0.20, 1.0, 0.80, ["IPC-420", "IPC-406", "ITA-66D"]),
    ("CAT-CYBER", "Cybercrime",           "cyber",           False, 0.25, 1.0, 0.85, ["ITA-66", "ITA-66D", "IPC-420"]),
    ("CAT-HURT",  "Assault / hurt",       "body",            False, 0.50, 1.1, 0.45, ["IPC-323", "IPC-324", "IPC-504"]),
    ("CAT-MURDER","Murder",               "body",            True,  0.55, 1.0, 0.40, ["IPC-302"]),
    ("CAT-ATTMUR","Attempt to murder",    "body",            True,  0.55, 1.0, 0.45, ["IPC-307"]),
    ("CAT-NDPS",  "NDPS / drugs",         "ndps",            True,  0.50, 0.9, 0.60, ["NDPS-20", "NDPS-22"]),
    ("CAT-WOMEN", "Crime against women",  "women_children",  False, 0.35, 1.0, 0.50, ["IPC-498A", "IPC-354"]),
    ("CAT-DOWRY", "Dowry harassment",     "women_children",  True,  0.30, 1.0, 0.45, ["IPC-498A", "IPC-304B"]),
    ("CAT-MISSING","Missing person / kidnap","women_children",False,0.40, 1.0, 0.50, ["IPC-363"]),
    ("CAT-INTIM", "Criminal intimidation","other",           False, 0.45, 1.0, 0.50, ["IPC-506"]),
]

# --------------------------------------------------------------------------------------
# IPC <-> BNS (2023) indicative mapping + special Acts.
#   key : (statute, code, title, ipc_equivalent, bns_equivalent, cognizable, limitation_days)
# limitation_days: chargesheet/limitation hint (None => no statutory limitation here).
# --------------------------------------------------------------------------------------
STATUTE_SECTIONS = {
    "IPC-302":  ("IPC", "302",  "Murder",                              "302",  "BNS-103", True,  90),
    "IPC-304B": ("IPC", "304B", "Dowry death",                         "304B", "BNS-80",  True,  90),
    "IPC-307":  ("IPC", "307",  "Attempt to murder",                   "307",  "BNS-109", True,  90),
    "IPC-323":  ("IPC", "323",  "Voluntarily causing hurt",            "323",  "BNS-115", True,  60),
    "IPC-324":  ("IPC", "324",  "Hurt by dangerous weapon",            "324",  "BNS-118", True,  60),
    "IPC-354":  ("IPC", "354",  "Assault on woman / outraging modesty","354",  "BNS-74",  True,  60),
    "IPC-356":  ("IPC", "356",  "Assault in attempt to commit theft",  "356",  "BNS-304", True,  60),
    "IPC-363":  ("IPC", "363",  "Kidnapping",                          "363",  "BNS-137", True,  90),
    "IPC-379":  ("IPC", "379",  "Theft",                               "379",  "BNS-303", True,  60),
    "IPC-380":  ("IPC", "380",  "Theft in dwelling house",             "380",  "BNS-305", True,  60),
    "IPC-392":  ("IPC", "392",  "Robbery",                             "392",  "BNS-309", True,  90),
    "IPC-397":  ("IPC", "397",  "Robbery/dacoity with attempt to cause death","397","BNS-311",True,90),
    "IPC-406":  ("IPC", "406",  "Criminal breach of trust",            "406",  "BNS-316", True,  60),
    "IPC-420":  ("IPC", "420",  "Cheating",                            "420",  "BNS-318", True,  90),
    "IPC-457":  ("IPC", "457",  "House-breaking by night",             "457",  "BNS-331", True,  60),
    "IPC-498A": ("IPC", "498A", "Cruelty by husband/relatives",        "498A", "BNS-85",  True,  90),
    "IPC-504":  ("IPC", "504",  "Intentional insult / provoke breach", "504",  "BNS-352", True,  60),
    "IPC-506":  ("IPC", "506",  "Criminal intimidation",               "506",  "BNS-351", True,  60),
    "ITA-66":   ("ITA", "66",   "Computer-related offences (IT Act)",  "—",    "—",       True,  90),
    "ITA-66D":  ("ITA", "66D",  "Cheating by personation (IT Act)",    "—",    "—",       True,  90),
    "NDPS-20":  ("NDPS","20",   "Offences re cannabis (NDPS Act)",     "—",    "—",       True,  None),
    "NDPS-22":  ("NDPS","22",   "Offences re psychotropic substances", "—",    "—",       True,  None),
}

# --------------------------------------------------------------------------------------
# Kannada name pools (transliteration + Devanagari/Kannada script).
# Used to make persons feel local; transliteration variants are generated at runtime
# to create realistic entity-resolution noise.
# --------------------------------------------------------------------------------------
MALE_FIRST = [
    ("Manjunath", "ಮಂಜುನಾಥ"), ("Ravi", "ರವಿ"), ("Suresh", "ಸುರೇಶ್"), ("Shivakumar", "ಶಿವಕುಮಾರ್"),
    ("Nagaraj", "ನಾಗರಾಜ್"), ("Venkatesh", "ವೆಂಕಟೇಶ್"), ("Basavaraj", "ಬಸವರಾಜ್"), ("Mahesh", "ಮಹೇಶ್"),
    ("Prakash", "ಪ್ರಕಾಶ್"), ("Santosh", "ಸಂತೋಷ್"), ("Kumar", "ಕುಮಾರ್"), ("Girish", "ಗಿರೀಶ್"),
    ("Lokesh", "ಲೋಕೇಶ್"), ("Chandru", "ಚಂದ್ರು"), ("Mahadeva", "ಮಹಾದೇವ"), ("Raju", "ರಾಜು"),
    ("Anand", "ಆನಂದ್"), ("Yogesh", "ಯೋಗೇಶ್"), ("Darshan", "ದರ್ಶನ್"), ("Vinay", "ವಿನಯ್"),
]
FEMALE_FIRST = [
    ("Lakshmi", "ಲಕ್ಷ್ಮಿ"), ("Mahadevi", "ಮಹಾದೇವಿ"), ("Geetha", "ಗೀತಾ"), ("Savitha", "ಸವಿತಾ"),
    ("Roopa", "ರೂಪಾ"), ("Kavya", "ಕಾವ್ಯ"), ("Pavithra", "ಪವಿತ್ರ"), ("Nethra", "ನೇತ್ರಾ"),
    ("Shobha", "ಶೋಭಾ"), ("Ananya", "ಅನನ್ಯ"), ("Divya", "ದಿವ್ಯ"), ("Sushma", "ಸುಷ್ಮಾ"),
    ("Bhavya", "ಭವ್ಯ"), ("Rashmi", "ರಶ್ಮಿ"), ("Vidya", "ವಿದ್ಯಾ"), ("Sowmya", "ಸೌಮ್ಯ"),
]
SURNAMES = [
    ("Gowda", "ಗೌಡ"), ("Hegde", "ಹೆಗ್ಡೆ"), ("Shetty", "ಶೆಟ್ಟಿ"), ("Rao", "ರಾವ್"),
    ("Patil", "ಪಾಟೀಲ್"), ("Naik", "ನಾಯಕ್"), ("Reddy", "ರೆಡ್ಡಿ"), ("Kulkarni", "ಕುಲಕರ್ಣಿ"),
    ("Murthy", "ಮೂರ್ತಿ"), ("Bhat", "ಭಟ್"), ("Acharya", "ಆಚಾರ್ಯ"), ("Desai", "ದೇಸಾಯಿ"),
    ("Jadhav", "ಜಾಧವ್"), ("Poojary", "ಪೂಜಾರಿ"), ("Swamy", "ಸ್ವಾಮಿ"), ("Setty", "ಸೆಟ್ಟಿ"),
]

# Transliteration variants used to inject ER noise (the SAME name spelled differently)
TRANSLIT_VARIANTS = {
    "Manjunath": ["Manjunatha", "Manju Nath", "Manjnath"],
    "Suresh": ["Suresha", "Sureesh"],
    "Nagaraj": ["Nagaraja", "Naagaraj"],
    "Basavaraj": ["Basavaraja", "Basavraj"],
    "Mahesh": ["Mahesha", "Mahes"],
    "Shivakumar": ["Shiva Kumar", "Sivakumar", "Shivkumar"],
    "Lakshmi": ["Laxmi", "Lakshmmi"],
    "Mahadevi": ["Mahadevamma", "Maha Devi"],
    "Gowda": ["Gouda", "Gowdru"],
    "Shetty": ["Shet#", "Setty"],
    "Reddy": ["Reddi", "ReDDy"],
    "Rao": ["Rau", "Raomane"],
}

# --------------------------------------------------------------------------------------
# Festival / seasonality windows (month, day-start, day-end, label) — property crime spikes.
# Approximate; festivals shift by lunar calendar but indicative windows are fine here.
# --------------------------------------------------------------------------------------
FESTIVAL_WINDOWS = [
    (10, 1, 24, "Dasara"),       # Mysuru Dasara travel season
    (10, 25, 31, "Deepavali"),
    (11, 1, 14, "Deepavali"),
    (1, 13, 17, "Sankranti"),
    (4, 10, 16, "Ugadi/holidays"),
]

# --------------------------------------------------------------------------------------
# FIR narrative templates. {placeholders} filled at runtime.
# Each category has English templates and "Kanglish" (Kannada-English code-mixed) templates
# to reflect how FIRs actually read on the ground.
# --------------------------------------------------------------------------------------
NARRATIVE_TEMPLATES = {
    "CAT-CHAIN": {
        "en": [
            "Complainant {victim} ({age}/{gender}) reports that while walking near {place} around {time}, "
            "two unknown persons on a {vehicle} snatched a gold chain weighing approx {grams} grams and fled towards {direction}.",
            "On {date} at about {time}, the complainant {victim} was returning home near {place} when a pillion rider "
            "snatched her mangalsutra and the duo escaped on a motorcycle without number plate.",
        ],
        "kn": [
            "Dooru daararu {victim} avaru {place} hattira {time} ge naDeyuttiddaaga, motorcycle mele bandidda ibbaru "
            "vyaktigalu {grams} gram chinnada saraavannu kittukoNDu {direction} kaDege paraariyaadaru.",
            "{date} randu {time} samayadalli {victim} avaru {place} balidalli iddaaga, bike mele bandavaru saraa "
            "kittu paraari aadaru. Vehicle number gottilla.",
        ],
    },
    "CAT-BURGL": {
        "en": [
            "Complainant {victim} reports that on returning from {festival} holidays, the house lock at {place} was found "
            "broken and gold ornaments and cash of approx Rs {amount} were missing. Incident is suspected between {date} night.",
            "Unknown persons broke open the rear door of the residence at {place} during the night of {date} and decamped "
            "with valuables worth about Rs {amount}.",
        ],
        "kn": [
            "{victim} avaru {festival} rajege oorige hoodaaga, {place} nalliruva manege haakidda beega muridu, "
            "sumaaru Rs {amount} bele baaLuva chinna mattu nagadu kalavaagide endu dooru neeDiddaare.",
        ],
    },
    "CAT-MVTHEFT": {
        "en": [
            "Complainant {victim} reports that his {vehicle} parked near {place} was stolen between {time} on {date}; "
            "registration details handed over to the station.",
        ],
        "kn": [
            "{victim} avaru {place} hattira nilisidda {vehicle} {date} randu kaLavaagide endu dooru neeDiddaare.",
        ],
    },
    "CAT-FRAUD": {
        "en": [
            "Complainant {victim} reports receiving a call from a person posing as a bank official who obtained an OTP, "
            "after which Rs {amount} was fraudulently debited from the account on {date}.",
            "Complainant {victim} states that an online seller on a social media platform took an advance of Rs {amount} "
            "for goods that were never delivered, and the number is now switched off.",
        ],
        "kn": [
            "{victim} avaru bank officer endu heli OTP padedu, account inda Rs {amount} mosa maadi tegedukoNDiddaare "
            "endu dooru neeDiddaare.",
        ],
    },
    "CAT-HURT": {
        "en": [
            "Complainant {victim} reports that following a verbal altercation near {place} at {time}, the accused {accused} "
            "assaulted him with a {weapon}, causing injuries; complainant took treatment at the local hospital.",
        ],
        "kn": [
            "{place} hattira {time} ge vaagvaada nadedu, {accused} {weapon} ninda hoDedu gaaya maaDiddaare endu "
            "{victim} dooru neeDiddaare.",
        ],
    },
    "CAT-NDPS": {
        "en": [
            "During patrolling near {place} on {date}, the accused {accused} was found in possession of {grams} grams of "
            "contraband; seizure effected and accused taken into custody.",
        ],
        "kn": [
            "{date} randu {place} balidalli gasthu samayadalli {accused} ravara hattira {grams} gram maadaka vastu "
            "siktide; vashapadisikoLLalaagide.",
        ],
    },
    "CAT-WOMEN": {
        "en": [
            "Complainant {victim} reports harassment by {accused} and others; states ongoing cruelty and demands. "
            "Statement recorded; sections invoked accordingly.",
        ],
        "kn": [
            "{victim} avaru {accused} mattu itararinda kirukula aaguttide endu dooru neeDiddaare; helike daakhalisalaagide.",
        ],
    },
    "_default": {
        "en": [
            "Complainant {victim} lodged a report regarding an incident near {place} on {date} at about {time}. "
            "Investigation taken up and statement recorded.",
        ],
        "kn": [
            "{victim} avaru {date} randu {place} hattira nadeda ghatane kuritu dooru neeDiddaare. tanikhe kaigoLLalaagide.",
        ],
    },
}

VEHICLES = ["motorcycle", "scooter", "Activa", "Pulsar", "auto-rickshaw", "car"]
WEAPONS = ["wooden club", "iron rod", "knife", "machete (longu)", "stone"]
DIRECTIONS = ["the main road", "a bylane", "the market side", "the highway", "the bus stand"]

# ======================================================================================
# OFFICIAL KSP SCHEMA reference data (2026-07 remap, Police_FIR_ER_Diagram.pdf).
# All IDs below are SYNTHETIC (organizers have not released master data); the FORMATS
# follow the official ER document exactly. Legacy blocks above are retained because the
# narrative templates, name pools and category behavior knobs key on the CAT-* ids.
# ======================================================================================

STATE_ID = 29                 # synthetic; single-state dataset (Karnataka)
STATE_NAME = "Karnataka"
NATIONALITY_ID = 1            # the official doc references NationalityID but defines no master

# DistrictID: 4-digit-capable INTs (CrimeNo embeds the district as 4 digits, e.g. "0443").
# Keyed by the legacy string id used throughout DISTRICTS / STATIONS / narratives.
DISTRICT_IDS = {
    "BLR-U": 401, "BLR-R": 402, "RMN": 403, "TMK": 404, "SMG": 405, "DVG": 406,
    "MYS": 407, "DK": 408, "UDP": 409, "MDY": 410, "HSN": 411, "BGM": 412,
    "DWD": 413, "VJP": 414, "KLB": 415, "BLY": 416, "RCR": 417,
}

# (UnitTypeID, UnitTypeName, CityDistState, Hierarchy)  -- lower Hierarchy = higher authority
UNIT_TYPES = [
    (1, "State Police Headquarters", "State", 1),
    (2, "Commissionerate", "City", 2),
    (3, "District Police Office", "District", 2),
    (4, "Circle Office", "District", 3),
    (5, "Police Station", "District", 4),
]
# districts whose district-level unit is a City Commissionerate (TypeID 2), not a DPO (TypeID 3)
COMMISSIONERATE_DISTRICTS = {"BLR-U", "MYS", "DK", "DWD"}

# (RankID, RankName, Hierarchy)
RANKS = [
    (1, "Director General of Police", 1),
    (2, "Superintendent of Police", 2),
    (3, "Deputy Superintendent of Police", 3),
    (4, "Police Inspector", 4),
    (5, "Police Sub-Inspector", 5),
    (6, "Assistant Sub-Inspector", 6),
    (7, "Head Constable", 7),
    (8, "Police Constable", 8),
]

# (DesignationID, DesignationName, SortOrder)
DESIGNATIONS = [
    (1, "Director General & Inspector General of Police", 1),
    (2, "Superintendent of Police", 2),
    (3, "Circle Inspector", 3),
    (4, "Station House Officer", 4),
    (5, "Investigating Officer", 5),
    (6, "Station Writer", 6),
    (7, "Beat Constable", 7),
]

# Case-category codes taken from the official CrimeNo examples (1=FIR, 3=UDR, 4=PAR, 8=Zero FIR)
CASE_CATEGORIES = [(1, "FIR"), (3, "UDR"), (4, "PAR"), (8, "Zero FIR")]
CASE_CATEGORY_WEIGHTS = {1: 94, 3: 3, 4: 1.5, 8: 1.5}

GRAVITY_OFFENCES = [(1, "Heinous"), (2, "Non-Heinous")]

CASE_STATUSES = [
    (1, "Under Investigation"),
    (2, "Charge Sheeted"),
    (3, "Closed - Undetected"),
    (4, "Disposed"),
    (5, "Closed - False Case"),
]
# status draw weights (mirrors the v0.1 realistic pendency mix + a false-case share for cstype B)
CASE_STATUS_WEIGHTS = {1: 28, 2: 20, 3: 34, 4: 12, 5: 6}

# The official doc references GenderID everywhere but defines NO gender master (plan risk R6):
# we ship our own 3-row supplemental lookup per the doc's own "m, f, t" text.
GENDERS = [(1, "M"), (2, "F"), (3, "T")]
BLOOD_GROUPS = [(1, "A+"), (2, "A-"), (3, "B+"), (4, "B-"),
                (5, "AB+"), (6, "AB-"), (7, "O+"), (8, "O-")]

# R10 (plan): caste/religion/occupation are drawn INDEPENDENTLY of every crime attribute.
# Caste entries stay at social-category level (neutral labels), weights are population-shaped
# priors with zero crime correlation anywhere in the generator.
CASTES = [(1, "General"), (2, "OBC"), (3, "SC"), (4, "ST"), (5, "Not Stated")]
CASTE_WEIGHTS = [30, 35, 18, 7, 10]
RELIGIONS = [(1, "Hindu"), (2, "Muslim"), (3, "Christian"), (4, "Jain"),
             (5, "Sikh"), (6, "Buddhist"), (7, "Not Stated")]
RELIGION_WEIGHTS = [78, 13, 4, 1, 1, 1, 2]
OCCUPATIONS = [
    (1, "Labourer"), (2, "Driver"), (3, "Street Vendor"), (4, "Unemployed"),
    (5, "Shopkeeper"), (6, "Farmer"), (7, "Student"), (8, "Private Employee"),
    (9, "Government Employee"), (10, "Homemaker"), (11, "Business"), (12, "Not Stated"),
]

# Two-level official crime taxonomy. CrimeSubHead keeps 1:1 correspondence with the legacy
# CAT-* categories (which carry the behavior knobs + narrative templates).
CRIME_HEADS = [   # (CrimeHeadID, CrimeGroupName)
    (1, "Crimes Against Body"),
    (2, "Crimes Against Property"),
    (3, "Economic & Cyber Crimes"),
    (4, "Crimes Against Women & Children"),
    (5, "NDPS & Prohibition"),
    (6, "Public Order & Others"),
]
# Sub-head names are kept VERBATIM equal to the v0.1 category names: the NL router's slot
# values resolve by exact lowercase name match, so renaming a category silently breaks routing.
CRIME_SUBHEADS = {  # legacy CAT id -> (CrimeSubHeadID, CrimeHeadID, CrimeHeadName, SeqID)
    "CAT-MURDER":  (1,  1, "Murder", 1),
    "CAT-ATTMUR":  (2,  1, "Attempt to murder", 2),
    "CAT-HURT":    (3,  1, "Assault / hurt", 3),
    "CAT-CHAIN":   (4,  2, "Chain snatching", 1),
    "CAT-ROB":     (5,  2, "Robbery", 2),
    "CAT-BURGL":   (6,  2, "House burglary", 3),
    "CAT-THEFT":   (7,  2, "Theft", 4),
    "CAT-MVTHEFT": (8,  2, "Vehicle theft", 5),
    "CAT-FRAUD":   (9,  3, "Cheating / online fraud", 1),
    "CAT-CYBER":   (10, 3, "Cybercrime", 2),
    "CAT-WOMEN":   (11, 4, "Crime against women", 1),
    "CAT-DOWRY":   (12, 4, "Dowry harassment", 2),
    "CAT-MISSING": (13, 4, "Missing person / kidnap", 3),
    "CAT-NDPS":    (14, 5, "NDPS / drugs", 1),
    "CAT-INTIM":   (15, 6, "Criminal intimidation", 1),
}

# Legal acts (ActCode is the official VARCHAR PK). Section rows are derived from
# STATUTE_SECTIONS above (IPC/ITA/NDPS citations + their BNS equivalents as real BNS rows).
ACTS = [  # (ActCode, ActDescription, ShortName)
    ("IPC",  "Indian Penal Code, 1860", "IPC"),
    ("BNS",  "Bharatiya Nyaya Sanhita, 2023", "BNS"),
    ("ITA",  "Information Technology Act, 2000", "IT Act"),
    ("NDPS", "Narcotic Drugs and Psychotropic Substances Act, 1985", "NDPS Act"),
]

# Muslim/Christian name pools so ReligionID is not visibly contradicted by an all-Hindu
# name pool (names still drawn independent of everything else; roman-only).
MALE_FIRST_OTHER = [("Imran", ""), ("Abdul", ""), ("Riyaz", ""), ("Salman", ""),
                    ("Anthony", ""), ("Joseph", ""), ("Wilson", "")]
FEMALE_FIRST_OTHER = [("Ayesha", ""), ("Fathima", ""), ("Naseema", ""),
                      ("Mary", ""), ("Celine", "")]
SURNAMES_OTHER = [("Khan", ""), ("Sheikh", ""), ("Sab", ""), ("D'Souza", ""), ("Fernandes", "")]
