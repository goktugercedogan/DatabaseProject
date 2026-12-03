"""Command line: python -m scraper --help"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from . import config
from .pipeline import Options, Run


def parse_weeks(text: str) -> list[int]:
    weeks: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            weeks.extend(range(int(a), int(b) + 1))
        elif part:
            weeks.append(int(part))
    bad = [w for w in weeks if not 1 <= w <= config.SEASON_WEEKS]
    if bad:
        raise argparse.ArgumentTypeError(f"weeks must be 1-{config.SEASON_WEEKS}: {bad}")
    return sorted(set(weeks))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m scraper",
        description="Scrape Süper Lig data from tff.org (+ positions from Wikipedia) into JSON files.")
    ap.add_argument("--weeks", type=parse_weeks, default=None,
                    help="weeks to scrape, e.g. '1-34' (default) or '13,14'")
    ap.add_argument("--clubs", type=lambda s: [int(x) for x in s.split(",")], default=None,
                    help="only these TFF club ids, e.g. '3604,3590' (for testing)")
    ap.add_argument("--max-matches", type=int, default=None, help="cap on match pages")
    ap.add_argument("--max-players", type=int, default=None, help="cap on player pages")
    ap.add_argument("--skip-players", action="store_true", help="do not fetch player pages")
    ap.add_argument("--skip-wiki", action="store_true", help="do not fetch positions from Wikipedia")
    ap.add_argument("--offline", action="store_true", help="use only cached pages")
    ap.add_argument("--refresh", action="store_true", help="ignore the cache and refetch everything")
    ap.add_argument("--out", type=Path, default=config.OUTPUT_DIR, help="output folder")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    opts = Options(clubs=args.clubs, max_matches=args.max_matches, max_players=args.max_players,
                   skip_players=args.skip_players, skip_wiki=args.skip_wiki,
                   offline=args.offline, refresh=args.refresh, out_dir=args.out)
    if args.weeks:
        opts.weeks = args.weeks
    report = Run(opts).run()
    summary = {k: v for k, v in report.items()
               if k not in ("unmatched_squad_players", "errors", "standings_check")}
    check = report.get("standings_check")
    summary["standings_check"] = check if isinstance(check, str) else f"{len(check)} teams differ"
    summary["errors"] = len(report["errors"])
    if isinstance(report["unmatched_squad_players"], list):
        summary["unmatched_squad_players"] = len(report["unmatched_squad_players"])
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Output written to {opts.out_dir}")
    return 1 if report["errors"] or isinstance(check, list) else 0


if __name__ == "__main__":
    raise SystemExit(main())
