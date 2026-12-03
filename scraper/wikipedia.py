"""English Wikipedia: season club list and club squads (positions).

Content is CC BY-SA 4.0; credit Wikipedia wherever these fields are shown.
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlencode

from . import config
from .http import Fetcher

POSITIONS = {"GK", "DF", "MF", "FW"}
SQUAD_TEMPLATES = {"fs player", "football squad player", "fs2 player"}


def season_article(season: str) -> str:
    """'2026-2027' -> '2026–27 Süper Lig'."""
    start, end = season.split("-")
    return f"{start}–{end[-2:]} Süper Lig"


class WikipediaClient:
    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher

    def wikitext(self, title: str) -> tuple[str, str]:
        """Returns (resolved title, wikitext). Follows redirects."""
        params = {
            "action": "parse", "page": title, "prop": "wikitext",
            "format": "json", "formatversion": "2", "redirects": "1",
        }
        body = self.fetcher.get(f"{config.WIKI_API}?{urlencode(params)}", max_age=config.MAX_AGE_WIKI)
        data = json.loads(body.decode("utf-8"))
        if "error" in data:
            raise LookupError(f"Wikipedia: {data['error'].get('info', data['error'])} ({title})")
        return data["parse"]["title"], data["parse"]["wikitext"]

    def season_clubs(self, season: str) -> list[dict[str, str]]:
        _, text = self.wikitext(season_article(season))
        return parse_season_clubs(text)

    def squad(self, article: str) -> list[dict[str, Any]]:
        _, text = self.wikitext(article)
        return parse_squad(text)


# --------------------------------------------------------------------------- wikitext parsing
def _split_params(body: str) -> list[str]:
    """Split template parameters on '|' that are not inside [[...]] or {{...}}."""
    parts, depth, buf, i = [], 0, [], 0
    while i < len(body):
        two = body[i:i + 2]
        if two in ("[[", "{{"):
            depth += 1; buf.append(two); i += 2; continue
        if two in ("]]", "}}"):
            depth = max(0, depth - 1); buf.append(two); i += 2; continue
        if body[i] == "|" and depth == 0:
            parts.append("".join(buf)); buf = []; i += 1; continue
        buf.append(body[i]); i += 1
    parts.append("".join(buf))
    return parts


def _templates(text: str, names: set[str]):
    """Yield (offset, name, {param: value}) for templates whose name is in names."""
    i = 0
    while True:
        start = text.find("{{", i)
        if start < 0:
            return
        depth, j = 0, start
        while j < len(text):
            if text.startswith("{{", j):
                depth += 1; j += 2
            elif text.startswith("}}", j):
                depth -= 1; j += 2
                if depth == 0:
                    break
            else:
                j += 1
        inner = text[start + 2:j - 2]
        parts = _split_params(inner)
        name = parts[0].strip().lower().replace("_", " ")
        if name in names:
            params = {}
            for k, part in enumerate(parts[1:], 1):
                if "=" in part:
                    key, _, value = part.partition("=")
                    params[key.strip().lower()] = value.strip()
                else:
                    params[str(k)] = part.strip()
            yield start, name, params
            i = j
        else:
            i = start + 2


def link_target_and_label(value: str) -> tuple[str | None, str]:
    """'[[Barış Alper Yılmaz|Barış Yılmaz]]' -> ('Barış Alper Yılmaz', 'Barış Yılmaz')."""
    m = re.search(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]", value)
    if not m:
        plain = re.sub(r"<[^>]+>|\{\{[^}]*\}\}|'''?", "", value).strip()
        return None, plain
    target = m.group(1).strip()
    label = (m.group(2) or target).strip()
    return target, re.sub(r"\s*\(.*?\)\s*$", "", label) if not m.group(2) else label


def parse_squad(text: str) -> list[dict[str, Any]]:
    """Players from {{Fs player|no=..|nat=..|pos=..|name=[[..]]}} templates.

    Squad pages list the first team first; later lists (loans out, academy) are
    included too and flagged with ``section``.
    """
    players = []
    headings = [(m.start(), m.group(1).strip().strip("=").strip())
                for m in re.finditer(r"^(={2,}[^=\n]+={2,})\s*$", text, re.M)]
    for offset, _, params in _templates(text, SQUAD_TEMPLATES):
        target, label = link_target_and_label(params.get("name", ""))
        if not label:
            continue
        pos = params.get("pos", "").upper().strip()
        number = params.get("no", "").strip()
        section = None
        for hpos, heading in headings:
            if hpos < offset:
                section = heading
        players.append({
            "name": label,
            "article": target,
            "position": pos if pos in POSITIONS else None,
            "jersey_number": int(number) if number.isdigit() else None,
            "nationality": params.get("nat", "").strip().upper() or None,
            "other": _plain(params.get("other", "")) or None,
            "section": section,
        })
    return players


def _plain(value: str) -> str:
    """Strip markup: links -> label, templates and tags removed."""
    value = re.sub(r"\{\{[^{}]*\}\}", "", value)
    value = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", value)
    value = re.sub(r"<[^>]+>", "", value)
    return re.sub(r"\s+", " ", value).strip()


def parse_season_clubs(text: str) -> list[dict[str, str]]:
    """First link of each row in the 'Stadiums and locations' team table."""
    anchor = text.find("Stadiums and locations")
    table_start = text.find("{|", anchor if anchor >= 0 else 0)
    table_end = text.find("|}", table_start)
    if table_start < 0 or table_end < 0:
        return []
    clubs = []
    for row in text[table_start:table_end].split("\n|-")[1:]:
        target, label = link_target_and_label(row)
        if target:
            clubs.append({"article": target, "label": label})
    return clubs
