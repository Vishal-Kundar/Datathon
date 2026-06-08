"""
textmatch.py — pure-Python string similarity + Indic-aware normalization for entity resolution.

No third-party deps (runs on the 3.7 sandbox AND the 3.11 image). English Soundex is kept only
as a weak blocking signal; the real work is Jaro-Winkler on transliteration-NORMALIZED Kannada
romanizations, which is what the legal/ER critic demanded instead of blind English phonetics.
"""
from __future__ import annotations
import re
import unicodedata


# ---- edit distance / similarity --------------------------------------------------
def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def levenshtein_ratio(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    return 1.0 - levenshtein(a, b) / max(len(a), len(b))


def jaro(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    md = max(len(a), len(b)) // 2 - 1
    md = max(md, 0)
    a_match = [False] * len(a)
    b_match = [False] * len(b)
    matches = 0
    for i, ca in enumerate(a):
        lo = max(0, i - md)
        hi = min(i + md + 1, len(b))
        for j in range(lo, hi):
            if not b_match[j] and b[j] == ca:
                a_match[i] = b_match[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    t = 0
    k = 0
    for i in range(len(a)):
        if a_match[i]:
            while not b_match[k]:
                k += 1
            if a[i] != b[k]:
                t += 1
            k += 1
    t /= 2
    return (matches / len(a) + matches / len(b) + (matches - t) / matches) / 3.0


def jaro_winkler(a: str, b: str, p: float = 0.1) -> float:
    j = jaro(a, b)
    prefix = 0
    for ca, cb in zip(a, b):
        if ca == cb:
            prefix += 1
        else:
            break
        if prefix == 4:
            break
    return j + prefix * p * (1 - j)


# ---- English Soundex (weak blocking signal only) ---------------------------------
_SOUNDEX = {**dict.fromkeys("bfpv", "1"), **dict.fromkeys("cgjkqsxz", "2"),
            **dict.fromkeys("dt", "3"), **dict.fromkeys("l", "4"),
            **dict.fromkeys("mn", "5"), **dict.fromkeys("r", "6")}


def soundex(name: str) -> str:
    name = re.sub(r"[^a-z]", "", name.lower())
    if not name:
        return "0000"
    first = name[0].upper()
    digits = []
    prev = _SOUNDEX.get(name[0], "")
    for ch in name[1:]:
        d = _SOUNDEX.get(ch, "")
        if d and d != prev:
            digits.append(d)
        if ch not in "hw":
            prev = d
    return (first + "".join(digits) + "000")[:4]


# ---- Indic transliteration normalization -----------------------------------------
# Collapse the common romanization drift in Kannada names so spelling variants of the
# SAME name converge (Manjunath/Manjunatha/Manjnath; Gowda/Gouda; Laxmi/Lakshmi).
_TRANSLIT_RULES = [
    (r"[^a-z]", ""),     # strip non-letters
    (r"aa+", "a"), (r"ee+", "i"), (r"oo+", "u"), (r"ii+", "i"), (r"uu+", "u"),
    (r"ou", "o"), (r"au", "o"),
    (r"ksh", "x"), (r" k?sh", "s"), (r"sh", "s"), (r"th", "t"), (r"dh", "d"),
    (r"ph", "f"), (r"bh", "b"), (r"gh", "g"), (r"ch", "c"),
    (r"v", "w"), (r"(.)\1+", r"\1"),  # de-double
    (r"a$", ""),          # trailing schwa ambiguity (Manjunath vs Manjunatha)
]


def normalize_translit(name: str) -> str:
    s = unicodedata.normalize("NFKC", name or "").lower().strip()
    s = s.replace(" ", "")
    for pat, rep in _TRANSLIT_RULES:
        s = re.sub(pat, rep, s)
    return s


def name_similarity(a: str, b: str) -> float:
    """Indic-aware name similarity in [0,1]: max of raw and translit-normalized Jaro-Winkler."""
    raw = jaro_winkler(a.lower(), b.lower())
    na, nb = normalize_translit(a), normalize_translit(b)
    norm = jaro_winkler(na, nb) if na and nb else 0.0
    return max(raw, norm)


def blocking_key(name: str) -> str:
    """A coarse key to bucket likely-matches together (first 4 chars of translit-normalized)."""
    n = normalize_translit(name)
    return n[:4] if n else "____"
