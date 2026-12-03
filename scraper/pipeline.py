"""Runs the full scrape and writes JSON files that the database loader can read."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from . import config, matching
from .http import Fetcher, HostPolicy
from .tff.client import TFFClient
from .wikipedia import WikipediaClient

log = logging.getLogger(__name__)


@dataclass
class Options:
    weeks: list[int] = field(default_factory=lambda: list(range(1, config.SEASON_WEEKS + 1)))
    clubs: list[int] | None = None          # only these TFF club ids (for testing)
    max_matches: int | None = None          # cap on match pages (for testing)
    max_players: int | None = None          # cap on player pages (for testing)
    upcoming_days: int = 8                  # also fetch scheduled matches this close
    skip_players: bool = False
    skip_wiki: bool = False
    offline: bool = False
    refresh: bool = False
    out_dir: Path = config.OUTPUT_DIR


def make_fetcher(opts: Options) -> Fetcher:
    return Fetcher(
        config.CACHE_DIR,
        {
            "www.tff.org": HostPolicy(config.TFF_USER_AGENT, config.TFF_DELAY_SECONDS),
            "en.wikipedia.org": HostPolicy(config.WIKI_USER_AGENT, config.WIKI_DELAY_SECONDS),
        },
        offline=opts.offline,
        force_refresh=opts.refresh,
    )


class Run:
    def __init__(self, opts: Options, fetcher: Fetcher | None = None):
        self.opts = opts
        self.fetcher = fetcher or make_fetcher(opts)
        self.tff = TFFClient(self.fetcher)
        self.wiki = WikipediaClient(self.fetcher)
        self.errors: list[dict[str, Any]] = []
        self.now = datetime.now()

    def _try(self, what: str, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # keep going; report at the end
            log.error("%s failed: %s", what, exc)
            self.errors.append({"what": what, "error": f"{type(exc).__name__}: {exc}"})
            return None

    # ------------------------------------------------------------------ steps
    def fixtures(self) -> tuple[str | None, list[dict[str, Any]]]:
        season, matches = None, []
        for week in self.opts.weeks:
            log.info("Week %d", week)
            result = self._try(f"week {week}", self.tff.week, week)
            if result:
                season = season or result["season"]
                matches.extend(result["matches"])
        return season, matches

    def match_details(self, fixtures: list[dict[str, Any]]) -> list[dict[str, Any]]:
        horizon = (self.now + timedelta(days=self.opts.upcoming_days)).isoformat()
        wanted = [m for m in fixtures
                  if m["tff_match_id"] and (m["status"] == "played"
                                            or (m["kickoff"] and m["kickoff"] <= horizon))]
        if self.opts.clubs:
            wanted = [m for m in wanted
                      if m["home_team_id"] in self.opts.clubs or m["away_team_id"] in self.opts.clubs]
        if self.opts.max_matches is not None:
            wanted = wanted[: self.opts.max_matches]
        details = []
        for i, m in enumerate(wanted, 1):
            log.info("Match %d/%d (%s)", i, len(wanted), m["tff_match_id"])
            d = self._try(f"match {m['tff_match_id']}", self.tff.match,
                          m["tff_match_id"], played=m["status"] == "played")
            if d:
                d["week"] = m["week"]
                details.append(d)
        return details

    def clubs(self, club_ids: list[int]) -> tuple[list[dict], dict[int, list[dict]]]:
        clubs, squads = [], {}
        for i, cid in enumerate(club_ids, 1):
            log.info("Club %d/%d (%s)", i, len(club_ids), cid)
            club = self._try(f"club {cid}", self.tff.club, cid)
            if club:
                clubs.append(club)
            squad = self._try(f"squad {cid}", self.tff.squad, cid)
            squads[cid] = squad or []
        return clubs, squads

    def players(self, player_ids: list[int]) -> list[dict[str, Any]]:
        if self.opts.max_players is not None:
            player_ids = player_ids[: self.opts.max_players]
        out = []
        for i, pid in enumerate(player_ids, 1):
            if i % 25 == 1:
                log.info("Player %d/%d", i, len(player_ids))
            p = self._try(f"player {pid}", self.tff.player, pid)
            if p:
                out.append(p)
        return out

    def positions(self, season: str, team_names: dict[int, str],
                  squad_by_team: dict[int, list[dict]]) -> tuple[dict[int, str], dict[int, dict]]:
        wiki_clubs = self._try("wikipedia season clubs", self.wiki.season_clubs, season) or []
        club_articles = matching.match_clubs(team_names, wiki_clubs, config.WIKI_CLUB_OVERRIDES)
        for cid, name in team_names.items():
            if cid not in club_articles:
                self.errors.append({"what": f"wikipedia club for {name}", "error": "no match"})
        matched: dict[int, dict] = {}
        all_wiki: list[dict] = []
        for cid, article in club_articles.items():
            wiki_squad = self._try(f"wikipedia squad {article}", self.wiki.squad, article) or []
            for w in wiki_squad:
                w["wiki_club"] = article
            all_wiki.extend(wiki_squad)
            matched.update(matching.match_players(squad_by_team.get(cid, []), wiki_squad))
        # Second pass: players registered at a club whose Wikipedia list does not
        # have them (e.g. loans, which appear under the parent club's article).
        leftovers = [p for team in squad_by_team.values() for p in team
                     if p["tff_player_id"] not in matched]
        taken = {(m["wiki_club"], m["name"]) for m in matched.values()}
        free = [w for w in all_wiki if (w["wiki_club"], w["name"]) not in taken]
        matched.update(matching.match_players(leftovers, free, threshold=0.9))
        return club_articles, matched

    # ------------------------------------------------------------------ main
    def run(self) -> dict[str, Any]:
        opts = self.opts
        season, fixtures = self.fixtures()
        if not fixtures:
            raise RuntimeError("No fixtures scraped; check the errors above.")
        played_weeks = [m["week"] for m in fixtures if m["status"] == "played"]
        latest_week = max(played_weeks) if played_weeks else min(opts.weeks)
        standings = self._try("standings", self.tff.standings, latest_week) or []
        for row in standings:
            row["after_week"] = latest_week

        team_names: dict[int, str] = {}
        for m in fixtures:
            team_names[m["home_team_id"]] = m["home_team_name"]
            team_names[m["away_team_id"]] = m["away_team_name"]
        team_ids = sorted(t for t in team_names if t is not None)
        if opts.clubs:
            team_ids = [t for t in team_ids if t in opts.clubs]

        details = self.match_details(fixtures)
        clubs, squads = self.clubs(team_ids)

        # latest lineup appearance per player -> jersey number and team
        appearances: dict[int, dict[str, Any]] = {}
        for d in sorted(details, key=lambda d: d["kickoff"] or ""):
            for l in d["lineups"]:
                if l["tff_player_id"]:
                    appearances[l["tff_player_id"]] = {
                        "jersey_number": l["jersey_number"], "tff_team_id": l["tff_team_id"],
                        "name": l["player_name"],
                    }
        squad_team = {p["tff_player_id"]: cid for cid, sq in squads.items() for p in sq}
        squad_names = {p["tff_player_id"]: p["name"] for sq in squads.values() for p in sq}
        for cid, sq in squads.items():
            for p in sq:
                app = appearances.get(p["tff_player_id"])
                p["jersey_number"] = app["jersey_number"] if app else None

        player_ids = sorted(set(squad_team) | set(appearances))
        player_pages = {} if opts.skip_players else {p["tff_player_id"]: p for p in self.players(player_ids)}

        club_articles, wiki_players = ({}, {})
        if not opts.skip_wiki and season:
            club_articles, wiki_players = self.positions(
                season, {t: team_names[t] for t in team_ids}, squads)

        players = []
        for pid in player_ids:
            page = player_pages.get(pid, {})
            app = appearances.get(pid, {})
            wiki = wiki_players.get(pid)
            players.append({
                "tff_player_id": pid,
                "name": page.get("name") or squad_names.get(pid) or app.get("name"),
                "current_team_id": squad_team.get(pid, app.get("tff_team_id")),
                "in_current_squad": pid in squad_team,
                "jersey_number": app.get("jersey_number") or (wiki or {}).get("jersey_number"),
                "position": (wiki or {}).get("position"),
                "nationality_code": (wiki or {}).get("nationality"),
                "birth_date": page.get("birth_date"),
                "birth_place": page.get("birth_place"),
                "nationality_tff": page.get("nationality_tff"),
                "license_no": page.get("license_no"),
                "contract_start": page.get("contract_start"),
                "contract_end": page.get("contract_end"),
                "wikipedia_article": (wiki or {}).get("article"),
                "wiki_match_score": (wiki or {}).get("match_score"),
            })

        logos = {}
        for d in details:
            logos.setdefault(d["home_team_id"], d["home_logo_url"])
            logos.setdefault(d["away_team_id"], d["away_logo_url"])
        teams = [{**c, "logo_url": logos.get(c["tff_team_id"]),
                  "wikipedia_article": club_articles.get(c["tff_team_id"])} for c in clubs]

        stadiums: dict[int, dict[str, Any]] = {}
        club_stadiums = {matching.fold(c["stadium"]["name"] or ""): c for c in clubs}
        for d in details:
            sid = d["tff_stadium_id"]
            if sid is None or sid in stadiums:
                continue
            club = club_stadiums.get(matching.fold(d["stadium_name"] or ""))
            stadiums[sid] = {
                "tff_stadium_id": sid, "name": d["stadium_name"], "city": d["stadium_city"],
                "district": d["stadium_district"],
                "capacity": club["stadium"]["capacity"] if club else None,
                "home_team_id": club["tff_team_id"] if club else None,
            }

        detail_by_id = {d["tff_match_id"]: d for d in details}
        matches, lineups, events, officials, coaches = [], [], [], [], {}
        for m in fixtures:
            d = detail_by_id.get(m["tff_match_id"], {})
            matches.append({
                **m,
                "match_code": d.get("match_code"),
                "tff_stadium_id": d.get("tff_stadium_id"),
                "home_coach_id": (d.get("coaches", {}).get(m["home_team_id"]) or {}).get("tff_coach_id"),
                "away_coach_id": (d.get("coaches", {}).get(m["away_team_id"]) or {}).get("tff_coach_id"),
                "details_scraped": bool(d),
            })
            for l in d.get("lineups", []):
                lineups.append({"tff_match_id": m["tff_match_id"], **l})
            for e in d.get("events", []):
                events.append({"tff_match_id": m["tff_match_id"], **e})
            for o in d.get("officials", []):
                officials.append({"tff_match_id": m["tff_match_id"], **o})
            for team_id, c in d.get("coaches", {}).items():
                if c.get("tff_coach_id"):
                    coaches[c["tff_coach_id"]] = {**c, "tff_team_id": team_id}

        meta = {
            "season": season,
            "league": "Trendyol Süper Lig",
            "scraped_at": self.now.isoformat(timespec="seconds"),
            "sources": {
                "tff": "https://www.tff.org (Kaynak: Türkiye Futbol Federasyonu; non-commercial use with credit)",
                "wikipedia": "https://en.wikipedia.org (positions; CC BY-SA 4.0)",
            },
        }
        outputs = {
            "season": meta, "teams": teams, "stadiums": list(stadiums.values()),
            "players": players, "matches": matches, "lineups": lineups,
            "match_events": events, "match_officials": officials,
            "coaches": list(coaches.values()), "standings_tff": standings,
        }
        report = {
            **{k: (len(v) if isinstance(v, list) else 1) for k, v in outputs.items()},
            "players_with_position": sum(1 for p in players if p["position"]),
            "players_with_birth_date": sum(1 for p in players if p["birth_date"]),
            "unmatched_squad_players": [
                {"tff_player_id": p["tff_player_id"], "name": p["name"], "team_id": p["current_team_id"]}
                for p in players if p["in_current_squad"] and not p["position"]
            ] if not opts.skip_wiki else "skipped",
            "requests": dict(self.fetcher.stats),
            "errors": self.errors,
        }
        if standings and set(range(1, latest_week + 1)) <= set(opts.weeks):
            report["standings_check"] = check_standings(fixtures, standings) or "ok"
        else:
            report["standings_check"] = "skipped (needs weeks 1..latest played week)"
        outputs["report"] = report
        write_outputs(opts.out_dir, outputs)
        return report


def compute_standings(matches: list[dict[str, Any]]) -> dict[int, dict[str, int]]:
    """League table from played results (3 points a win, 1 a draw)."""
    table: dict[int, dict[str, int]] = {}
    for m in matches:
        if m["status"] != "played":
            continue
        for team, scored, conceded in ((m["home_team_id"], m["home_score"], m["away_score"]),
                                       (m["away_team_id"], m["away_score"], m["home_score"])):
            row = table.setdefault(team, dict(played=0, won=0, drawn=0, lost=0,
                                              goals_for=0, goals_against=0, points=0))
            row["played"] += 1
            row["goals_for"] += scored
            row["goals_against"] += conceded
            row["won"] += scored > conceded
            row["drawn"] += scored == conceded
            row["lost"] += scored < conceded
            row["points"] += 3 if scored > conceded else 1 if scored == conceded else 0
    return table


def check_standings(matches: list[dict[str, Any]], official: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Differences between our computed table and TFF's. Empty list = all agree."""
    computed = compute_standings(matches)
    keys = ("played", "won", "drawn", "lost", "goals_for", "goals_against", "points")
    diffs = []
    for row in official:
        mine = computed.get(row["tff_team_id"], dict.fromkeys(keys, 0))
        if any(mine[k] != row[k] for k in keys):
            diffs.append({"team": row["team_name"], "tff": {k: row[k] for k in keys},
                          "computed": {k: mine[k] for k in keys}})
    return diffs


def write_outputs(out_dir: Path, outputs: dict[str, Any]) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, data in outputs.items():
        (out_dir / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
