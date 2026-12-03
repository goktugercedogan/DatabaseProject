"""Parsers for tff.org pages. Each takes raw page bytes and returns plain data.

The site is ASP.NET WebForms: elements carry long generated ids such as
``ctl00_MPane_m_29_194_ctnr_m_29_194_grdTakim1_rptGoller_ctl01_lblGol``. The
module prefix (``m_29_194``) may change, so we only match on the id's ending.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime
from typing import Any
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup, Tag

from ..config import TFF_ENCODING

TR_MONTHS = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6,
    "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12,
}

GOAL_TYPES = {"F": "foot", "H": "header", "K": "own_goal", "P": "penalty", "S": "shootout_penalty"}

CARD_ICONS = {
    "sarikart": "yellow",
    "kirmizikart": "red",
    "sarikirmizikart": "second_yellow",
    "ciftsarikart": "second_yellow",
}


# --------------------------------------------------------------------------- helpers
def soup_of(content: bytes | str) -> BeautifulSoup:
    if isinstance(content, bytes):
        content = content.decode(TFF_ENCODING, errors="replace")
    return BeautifulSoup(content, "lxml")


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\xa0", " ")).strip()


def text_of(el: Tag | None) -> str | None:
    if el is None:
        return None
    value = clean(el.get_text(" "))
    return value or None


def by_suffix(soup: BeautifulSoup | Tag, suffix: str, name: str | None = None) -> Tag | None:
    pattern = re.compile(re.escape(suffix) + "$")
    return soup.find(name, id=pattern) if name else soup.find(id=pattern)


def query_int(href: str | None, param: str) -> int | None:
    """Read an integer query parameter, case-insensitively (TFF mixes kulupId/kulupID)."""
    if not href:
        return None
    qs = {k.lower(): v for k, v in parse_qs(urlparse(href.replace("&amp;", "&")).query).items()}
    values = qs.get(param.lower())
    if not values:
        return None
    try:
        return int(values[0])
    except ValueError:
        return None


def parse_int(text: str | None) -> int | None:
    if text is None:
        return None
    m = re.search(r"-?\d+", text)
    return int(m.group()) if m else None


def parse_tr_date(text: str | None) -> str | None:
    """'23 Mayıs 2000' or '23.05.2000' -> '2000-05-23'."""
    text = clean(text)
    if not text:
        return None
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text)
    if m:
        d, mo, y = map(int, m.groups())
        return date(y, mo, d).isoformat()
    m = re.fullmatch(r"(\d{1,2})\s+(\S+)\s+(\d{4})", text)
    if m:
        month = TR_MONTHS.get(m.group(2).lower().replace("i̇", "i"))
        if month:
            return date(int(m.group(3)), month, int(m.group(1))).isoformat()
    return None


def parse_minute(text: str | None) -> tuple[int | None, int | None]:
    """'67.dk' -> (67, None); '90+2.dk' -> (90, 2)."""
    m = re.search(r"(\d+)\s*(?:\+\s*(\d+))?", text or "")
    if not m:
        return None, None
    return int(m.group(1)), (int(m.group(2)) if m.group(2) else None)


def parse_season(soup: BeautifulSoup) -> str | None:
    m = re.search(r"(\d{4})\s*-\s*(\d{4})\s*Sezonu", soup.get_text(" "))
    if not m:
        m = re.search(r"Sezon\s+(\d{4})-(\d{4})", soup.get_text(" "))
    return f"{m.group(1)}-{m.group(2)}" if m else None


# --------------------------------------------------------------------------- league page (pageId=198)
def parse_week(content: bytes | str) -> dict[str, Any]:
    """Matches of the selected week on ``Default.aspx?pageId=198&hafta=N``."""
    soup = soup_of(content)
    week = None
    for a in soup.select("a.aspNetDisabled"):
        m = re.fullmatch(r"(\d+)\.Hafta", clean(a.get_text()))
        if m:
            week = int(m.group(1))
            break

    matches = []
    for tr in soup.select("tr.haftaninMaclariTr"):
        home_a = tr.select_one("td.haftaninMaclariEv a")
        away_a = tr.select_one("td.haftaninMaclariDeplasman a")
        score_td = tr.select_one("td.haftaninMaclariSkor")
        detail_a = tr.select_one("td.haftaninMaclariDetay a") or (score_td and score_td.find("a"))
        date_txt = text_of(by_suffix(tr, "_lblTarih"))
        time_txt = text_of(by_suffix(tr, "_lblSaat"))
        home_score = away_score = None
        if score_td is not None:
            spans = [clean(s.get_text()) for s in score_td.find_all("span")]
            if len(spans) >= 2 and spans[0].isdigit() and spans[1].isdigit():
                home_score, away_score = int(spans[0]), int(spans[1])
        kickoff = None
        if date_txt:
            try:
                kickoff = datetime.strptime(f"{date_txt} {time_txt or '00:00'}", "%d.%m.%Y %H:%M").isoformat()
            except ValueError:
                kickoff = None
        matches.append({
            "tff_match_id": query_int(detail_a.get("href") if detail_a else None, "macId"),
            "week": week,
            "date": parse_tr_date(date_txt),
            "time": time_txt,
            "kickoff": kickoff,
            "home_team_id": query_int(home_a.get("href") if home_a else None, "kulupId"),
            "home_team_name": text_of(home_a),
            "away_team_id": query_int(away_a.get("href") if away_a else None, "kulupId"),
            "away_team_name": text_of(away_a),
            "home_score": home_score,
            "away_score": away_score,
            "status": "played" if home_score is not None else "scheduled",
        })
    return {"week": week, "season": parse_season(soup), "matches": matches}


def parse_standings(content: bytes | str) -> list[dict[str, Any]]:
    """League table on the pageId=198 page (columns O G B M A Y AV P)."""
    soup = soup_of(content)
    table = soup.select_one("table.s-table")
    rows = []
    if table is None:
        return rows
    for tr in table.find_all("tr"):
        link = tr.find("a", id=re.compile(r"_lnkTakim$"))
        if link is None:
            continue
        m = re.match(r"(\d+)\.\s*(.*)", clean(link.get_text()))
        rank, name = (int(m.group(1)), m.group(2)) if m else (None, clean(link.get_text()))
        nums = [parse_int(text_of(td)) for td in tr.find_all("td")[1:]]
        if len(nums) < 8:
            continue
        played, won, drawn, lost, gf, ga, gd, pts = nums[:8]
        rows.append({
            "rank": rank, "tff_team_id": query_int(link.get("href"), "kulupId"),
            "team_name": name, "played": played, "won": won, "drawn": drawn,
            "lost": lost, "goals_for": gf, "goals_against": ga,
            "goal_difference": gd, "points": pts,
        })
    return rows


# --------------------------------------------------------------------------- match page (pageId=29)
_ROW_ID = re.compile(r"(grdTakim[12])_(rpt\w+?)_ctl(\d+)_(\w+)$")


def _team_rows(soup: BeautifulSoup) -> dict[tuple[str, str], list[dict[str, Tag]]]:
    """Group repeater elements: (grdTakim1, rptGoller) -> [ {field: tag}, ... ]."""
    grouped: dict[tuple[str, str, int], dict[str, Tag]] = defaultdict(dict)
    for el in soup.find_all(id=_ROW_ID):
        grid, rpt, ctl, field = _ROW_ID.search(el["id"]).groups()
        grouped[(grid, rpt, int(ctl))][field] = el
    out: dict[tuple[str, str], list[dict[str, Tag]]] = defaultdict(list)
    for (grid, rpt, ctl) in sorted(grouped):
        out[(grid, rpt)].append(grouped[(grid, rpt, ctl)])
    return out


def _person(link: Tag | None, param: str = "kisiId") -> tuple[int | None, str | None]:
    if link is None:
        return None, None
    return query_int(link.get("href"), param), text_of(link)


def _card_type(img: Tag | None) -> str:
    if img is None:
        return "unknown"
    src = (img.get("src") or "").lower()
    for key, value in CARD_ICONS.items():
        if f"icon.{key}." in src:
            return value
    alt = clean(img.get("alt")).lower()
    if "kırmızı" in alt and "sarı" in alt:
        return "second_yellow"
    if "kırmızı" in alt:
        return "red"
    if "sarı" in alt:
        return "yellow"
    return "unknown"


def parse_match(content: bytes | str, match_id: int | None = None) -> dict[str, Any]:
    soup = soup_of(content)
    home_link = by_suffix(soup, "dtMacBilgisi_lnkTakim1")
    away_link = by_suffix(soup, "dtMacBilgisi_lnkTakim2")
    home_logo = by_suffix(soup, "dtMacBilgisi_imgTakim1Logo")
    away_logo = by_suffix(soup, "dtMacBilgisi_imgTakim2Logo")
    home_score = parse_int(text_of(by_suffix(soup, "dtMacBilgisi_lblTakim1Skor")))
    away_score = parse_int(text_of(by_suffix(soup, "dtMacBilgisi_Label12")))
    stad = by_suffix(soup, "dtMacBilgisi_lnkStad")
    stad_text = text_of(stad)
    # Format is "NAME - CITY" or "NAME - CITY - DISTRICT".
    parts = [part.strip() for part in (stad_text or "").split(" - ")]
    stad_name = parts[0] or None
    stad_city = parts[1] if len(parts) > 1 else None
    stad_district = parts[2] if len(parts) > 2 else None

    date_txt = text_of(by_suffix(soup, "dtMacBilgisi_lblTarih"))
    kickoff = None
    if date_txt:
        m = re.match(r"(\d{1,2}\.\d{1,2}\.\d{4})\s*-?\s*(\d{1,2}:\d{2})?", date_txt)
        if m:
            kickoff = datetime.strptime(f"{m.group(1)} {m.group(2) or '00:00'}", "%d.%m.%Y %H:%M").isoformat()

    officials = []
    for a in soup.find_all("a", id=re.compile(r"dtMacBilgisi_rpt_ctl\d+_lnkHakem$")):
        m = re.match(r"(.*?)\((.*)\)$", clean(a.get_text()))
        name, role = (m.group(1).strip(), m.group(2).strip()) if m else (clean(a.get_text()), None)
        officials.append({"tff_referee_id": query_int(a.get("href"), "hakemId"), "name": name, "role": role})
    for el in soup.find_all(id=re.compile(r"dtMacBilgisi_(goz|tem)_ctl\d+_lnk(goz|Tem)$")):
        m = re.match(r"(.*?)\((.*)\)$", clean(el.get_text()))
        if m:
            officials.append({"tff_referee_id": None, "name": m.group(1).strip(), "role": m.group(2).strip()})

    rows = _team_rows(soup)
    teams = {
        "grdTakim1": query_int(home_link.get("href") if home_link else None, "kulupId"),
        "grdTakim2": query_int(away_link.get("href") if away_link else None, "kulupId"),
    }
    lineups, events, coaches = [], [], {}
    for grid, team_id in teams.items():
        for rpt, starter in (("rptKadrolar", True), ("rptYedekler", False)):
            for row in rows.get((grid, rpt), []):
                pid, name = _person(row.get("lnkOyuncu"))
                if pid is None and name is None:
                    continue
                lineups.append({
                    "tff_team_id": team_id, "tff_player_id": pid, "player_name": name,
                    "jersey_number": parse_int(text_of(row.get("formaNo"))), "is_starter": starter,
                })
        for row in rows.get((grid, "rptGoller"), []):
            link = row.get("lblGol")
            if link is None:
                continue
            m = re.match(r"(.*?),\s*([\d+\s]+)\.?\s*dk\.?\s*(?:\((\w)\))?", clean(link.get_text()))
            name = m.group(1).strip() if m else text_of(link)
            minute, extra = parse_minute(m.group(2) if m else None)
            code = m.group(3) if m else None
            events.append({
                "tff_team_id": team_id, "type": "goal",
                "detail": GOAL_TYPES.get(code or "", code),
                "tff_player_id": query_int(link.get("href"), "kisiId"), "player_name": name,
                "minute": minute, "extra_minute": extra,
            })
        for row in rows.get((grid, "rptKartlar"), []):
            if row.get("lblKart") is None:  # header row
                continue
            pid, name = _person(row.get("lblKart"))
            minute, extra = parse_minute(text_of(row.get("d")))
            events.append({
                "tff_team_id": team_id, "type": "card", "detail": _card_type(row.get("k")),
                "tff_player_id": pid, "player_name": name, "minute": minute, "extra_minute": extra,
            })
        subs_out = []
        for row in rows.get((grid, "rptCikanlar"), []):
            if row.get("lblCikan") is None:
                continue
            pid, name = _person(row.get("lblCikan"))
            subs_out.append((pid, name, *parse_minute(text_of(row.get("oc")))))
        subs_in = []
        for row in rows.get((grid, "rptGirenler"), []):
            if row.get("lblGiren") is None:
                continue
            pid, name = _person(row.get("lblGiren"))
            subs_in.append((pid, name, *parse_minute(text_of(row.get("og")))))
        events.extend(_pair_substitutions(team_id, subs_out, subs_in))
        for row in rows.get((grid, "rptTeknikKadro"), []):
            cid, cname = _person(row.get("lnkTeknikSorumlu"), "antId")
            if cname:
                coaches[team_id] = {"tff_coach_id": cid, "name": cname}

    played = home_score is not None and away_score is not None
    return {
        "tff_match_id": match_id,
        "match_code": parse_int(text_of(by_suffix(soup, "dtMacBilgisi_lblKod"))),
        "competition": text_of(by_suffix(soup, "dtMacBilgisi_lblOrganizasyonAdi")),
        "kickoff": kickoff,
        "home_team_id": teams["grdTakim1"], "home_team_name": text_of(home_link),
        "away_team_id": teams["grdTakim2"], "away_team_name": text_of(away_link),
        "home_logo_url": _img_src(home_logo), "away_logo_url": _img_src(away_logo),
        "home_score": home_score, "away_score": away_score,
        "status": "played" if played else "scheduled",
        "tff_stadium_id": query_int(stad.get("href") if stad else None, "stadId"),
        "stadium_name": stad_name, "stadium_city": stad_city,
        "stadium_district": stad_district,
        "officials": officials,
        "coaches": coaches,
        "lineups": lineups,
        "events": sorted(events, key=lambda e: ((e["minute"] or 0), (e["extra_minute"] or 0))),
    }


def _img_src(link: Tag | None) -> str | None:
    img = link.find("img") if link is not None else None
    return img.get("src").replace("\\", "/") if img is not None and img.get("src") else None


def _pair_substitutions(team_id, subs_out, subs_in) -> list[dict[str, Any]]:
    """TFF lists players off and players on separately. Pair them by minute,
    in listing order within the same minute."""
    by_minute_in: dict[tuple, list] = defaultdict(list)
    for s in subs_in:
        by_minute_in[(s[2], s[3])].append(s)
    events = []
    for pid, name, minute, extra in subs_out:
        partner = by_minute_in[(minute, extra)].pop(0) if by_minute_in[(minute, extra)] else None
        events.append({
            "tff_team_id": team_id, "type": "substitution", "detail": None,
            "tff_player_id": partner[0] if partner else None,
            "player_name": partner[1] if partner else None,
            "tff_player_out_id": pid, "player_out_name": name,
            "minute": minute, "extra_minute": extra,
        })
    for leftovers in by_minute_in.values():
        for pid, name, minute, extra in leftovers:
            events.append({
                "tff_team_id": team_id, "type": "substitution", "detail": None,
                "tff_player_id": pid, "player_name": name,
                "tff_player_out_id": None, "player_out_name": None,
                "minute": minute, "extra_minute": extra,
            })
    return events


# --------------------------------------------------------------------------- player page (pageId=30)
def parse_player(content: bytes | str, player_id: int | None = None) -> dict[str, Any]:
    soup = soup_of(content)

    def field(suffix: str) -> str | None:
        return text_of(by_suffix(soup, suffix))

    return {
        "tff_player_id": player_id,
        "name": field("oyuncuBilgileri_lblAdi"),
        "birth_place": field("oyuncuBilgileri_Label1"),
        "birth_date": parse_tr_date(field("oyuncuBilgileri_Label2")),
        "nationality_tff": field("oyuncuBilgileri_Label3"),
        "license_no": field("oyuncuLisansBilgileri_Label4"),
        "club_name": field("oyuncuLisansBilgileri_Label5"),
        "contract_start": parse_tr_date(field("oyuncuLisansBilgileri_Label8")),
        "contract_end": parse_tr_date(field("oyuncuLisansBilgileri_Label9")),
    }


# --------------------------------------------------------------------------- club page (pageId=28)
def parse_club(content: bytes | str, club_id: int | None = None) -> dict[str, Any]:
    soup = soup_of(content)

    def field(suffix: str) -> str | None:
        return text_of(by_suffix(soup, suffix))

    web = by_suffix(soup, "dtKulupBilgisi_lnkWeb")
    capacity = field("dtStadBilgisi_ctl00_lblKulupKodu")
    return {
        "tff_team_id": club_id,
        "name": field("dtKulupBilgisi_lnkKulup"),
        "club_code": field("dtKulupBilgisi_Label6"),
        "address": field("dtKulupBilgisi_Label2"),
        "city": field("dtKulupBilgisi_Label3"),
        "region": field("dtKulupBilgisi_Label14"),
        "phone": field("dtKulupBilgisi_Label4"),
        "fax": field("dtKulupBilgisi_Label5"),
        "president": field("dtKulupBilgisi_Label7"),
        "website": web.get("href") if web is not None else None,
        "stadium": {
            "name": field("dtStadBilgisi_ctl00_Label2"),
            "capacity": parse_int(capacity.replace(".", "")) if capacity else None,
            "city": field("dtStadBilgisi_ctl00_Label3"),
            "pitch_size": field("dtStadBilgisi_ctl00_Label5"),
            "surface": field("dtStadBilgisi_ctl00_Label1"),
            "floodlights": field("dtStadBilgisi_ctl00_Label6"),
        },
    }


def squad_form(content: bytes | str) -> tuple[str, dict[str, str]] | None:
    """Form fields needed to press the squad ("Kadro") search button."""
    soup = soup_of(content)
    form = soup.find("form")
    button = soup.find("input", id=re.compile(r"_btnAra$"))
    if form is None or button is None:
        return None
    data: dict[str, str] = {}
    for inp in form.find_all("input"):
        name = inp.get("name")
        kind = (inp.get("type") or "text").lower()
        if not name or kind in ("submit", "image", "button", "checkbox", "radio"):
            continue
        data[name] = inp.get("value", "")
    data[button["name"]] = button.get("value", "Ara")
    return form.get("action") or "", data


def parse_squad(content: bytes | str) -> list[dict[str, Any]]:
    """Players in the club squad grid (shown after the squad search is submitted)."""
    soup = soup_of(content)
    grid = soup.find(id=re.compile(r"_grdKadro$"))
    if grid is None:
        return []
    players, seen = [], set()
    for a in grid.find_all("a", id=re.compile(r"_lnkOyuncu$")):
        pid = query_int(a.get("href"), "kisiId")
        if pid is None or pid in seen:
            continue
        seen.add(pid)
        players.append({"tff_player_id": pid, "name": text_of(a)})
    return players
