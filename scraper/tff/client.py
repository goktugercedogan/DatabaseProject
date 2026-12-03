"""Fetches tff.org pages through the shared Fetcher and parses them."""
from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

from .. import config
from ..http import Fetcher
from . import parsers

LEAGUE_PAGE = 198
MATCH_PAGE = 29
CLUB_PAGE = 28
PLAYER_PAGE = 30


def url(page_id: int, **params: Any) -> str:
    query = "&".join([f"pageId={page_id}"] + [f"{k}={v}" for k, v in params.items()])
    return f"{config.TFF_BASE}?{query}"


class TFFClient:
    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher

    def week(self, week: int) -> dict[str, Any]:
        body = self.fetcher.get(url(LEAGUE_PAGE, hafta=week), max_age=config.MAX_AGE_WEEK_PAGE)
        result = parsers.parse_week(body)
        if result["week"] is not None and result["week"] != week:
            raise ValueError(f"Asked TFF for week {week} but the page shows week {result['week']}")
        for m in result["matches"]:
            m["week"] = week
        return result

    def standings(self, week: int) -> list[dict[str, Any]]:
        """League table as it stood after ``week`` (each week page shows the
        table up to that week). Same page as week(), so usually cached."""
        body = self.fetcher.get(url(LEAGUE_PAGE, hafta=week), max_age=config.MAX_AGE_WEEK_PAGE)
        return parsers.parse_standings(body)

    def match(self, match_id: int, *, played: bool) -> dict[str, Any]:
        max_age = config.MAX_AGE_PLAYED_MATCH if played else config.MAX_AGE_SCHEDULED_MATCH
        body = self.fetcher.get(url(MATCH_PAGE, macId=match_id), max_age=max_age)
        return parsers.parse_match(body, match_id)

    def player(self, player_id: int) -> dict[str, Any]:
        body = self.fetcher.get(url(PLAYER_PAGE, kisiId=player_id), max_age=config.MAX_AGE_PLAYER)
        return parsers.parse_player(body, player_id)

    def club(self, club_id: int) -> dict[str, Any]:
        body = self.fetcher.get(url(CLUB_PAGE, kulupID=club_id), max_age=config.MAX_AGE_CLUB)
        return parsers.parse_club(body, club_id)

    def squad(self, club_id: int) -> list[dict[str, Any]]:
        """Current professional, active (Faal) squad. Needs a form submission."""
        cache_key = f"POST squad kulupID={club_id}"
        if not self.fetcher.is_cached(cache_key, config.MAX_AGE_SQUAD):
            # The form must come from a fresh page so its hidden state is valid.
            page_url = url(CLUB_PAGE, kulupID=club_id)
            page = self.fetcher.get(page_url, max_age=0)
            form = parsers.squad_form(page)
            if form is None:
                raise ValueError(f"No squad form on club page {club_id}")
            action, data = form
            post_url = urljoin(page_url, action) if action else page_url
            body = self.fetcher.post(post_url, data, max_age=0, cache_key=cache_key)
        else:
            body = self.fetcher.post("", {}, max_age=config.MAX_AGE_SQUAD, cache_key=cache_key)
        return parsers.parse_squad(body)
