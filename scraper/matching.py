"""Name matching between TFF records and Wikipedia records."""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

_TR_FOLD = str.maketrans({"ı": "i", "İ": "i", "ğ": "g", "Ğ": "g", "ş": "s", "Ş": "s",
                          "ç": "c", "Ç": "c", "ö": "o", "Ö": "o", "ü": "u", "Ü": "u"})

CLUB_STOPWORDS = {
    "a", "s", "as", "fk", "sk", "jk", "sfk", "f", "k", "j", "football", "futbol",
    "kulubu", "kulup", "sportif", "faaliyetler", "spor", "club", "the",
}


def fold(text: str) -> str:
    """Lower-case ASCII form: 'BAŞAKŞEHİR' -> 'basaksehir', 'Vlahović' -> 'vlahovic'."""
    text = text.translate(_TR_FOLD)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).strip()


def tokens(text: str) -> list[str]:
    return [t for t in fold(text).split() if t]


# --------------------------------------------------------------------------- clubs
def _club_tokens(text: str) -> set[str]:
    text = re.sub(r"\(.*?\)", " ", text)
    return {t for t in tokens(text) if t not in CLUB_STOPWORDS and len(t) > 1}


def match_clubs(tff_clubs: dict[int, str], wiki_clubs: list[dict[str, str]],
                overrides: dict[int, str] | None = None) -> dict[int, str]:
    """TFF club id -> Wikipedia article. Pairs are chosen by token overlap,
    best pairs first, each side used once."""
    result = dict(overrides or {})
    used = set(result.values())
    candidates = []
    for club_id, name in tff_clubs.items():
        if club_id in result:
            continue
        ct = _club_tokens(name)
        for wc in wiki_clubs:
            if wc["article"] in used:
                continue
            wt = _club_tokens(wc["article"]) | _club_tokens(wc["label"])
            score = len(ct & wt)
            if score == 0:  # allow prefix matches like 'rizespor' ~ 'rize'
                score = 0.5 * sum(1 for a in ct for b in wt if a.startswith(b) or b.startswith(a))
            if score > 0:
                candidates.append((score, club_id, wc["article"]))
    for score, club_id, article in sorted(candidates, key=lambda c: -c[0]):
        if club_id in result or article in used:
            continue
        result[club_id] = article
        used.add(article)
    return result


# --------------------------------------------------------------------------- players
def _name_score(tff_name: str, wiki_entry: dict[str, Any]) -> float:
    t = tokens(tff_name)
    best = 0.0
    for candidate in filter(None, (wiki_entry.get("name"), wiki_entry.get("article"))):
        candidate = re.sub(r"\(.*?\)", " ", candidate)
        w = tokens(candidate)
        if not w or not t:
            continue
        if t == w:
            return 1.0
        tset = set(t)
        if all(x in tset for x in w):  # wiki short name inside TFF full name
            best = max(best, 0.9 if t[-1] == w[-1] else 0.8)
            continue
        overlap = len(tset & set(w)) / len(set(w))
        if t[-1] == w[-1]:
            overlap += 0.2
        best = max(best, min(overlap, 0.79))
    return best


def match_players(tff_players: Iterable[dict[str, Any]],
                  wiki_players: list[dict[str, Any]],
                  *, threshold: float = 0.75) -> dict[int, dict[str, Any]]:
    """Map tff_player_id -> wiki entry.

    ``tff_players`` items need ``tff_player_id``, ``name`` and optionally
    ``jersey_number``. A matching jersey number adds confidence and can settle
    a partial name match.
    """
    candidates = []
    for p in tff_players:
        for idx, w in enumerate(wiki_players):
            score = _name_score(p["name"], w)
            same_number = (p.get("jersey_number") is not None
                           and p.get("jersey_number") == w.get("jersey_number"))
            if same_number:
                score += 0.25
            if score >= threshold or (same_number and score >= 0.45):
                candidates.append((score, p["tff_player_id"], idx))
    result: dict[int, dict[str, Any]] = {}
    used: set[int] = set()
    for score, pid, idx in sorted(candidates, key=lambda c: -c[0]):
        if pid in result or idx in used:
            continue
        result[pid] = {**wiki_players[idx], "match_score": round(score, 2)}
        used.add(idx)
    return result
