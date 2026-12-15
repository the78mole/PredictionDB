"""Befehle ``wx-exchange icon-eu …``: ICON-EU des DWD je Lauf in GHCR sichern.

Beispiele::

    # Actions (icon-eu.yml): alle fertigen Hauptläufe, die in GHCR noch fehlen
    wx-exchange icon-eu publish
    wx-exchange icon-eu publish --hours 0,6

    # nur messen, nichts hochladen (Größe je Lauf)
    wx-exchange icon-eu publish --dry-run --limit 1

@relation(SWA-WXX-CLI, scope=file)
"""

from __future__ import annotations

import argparse
import json
import os

import httpx

from wx_exchange import icon_eu
from wx_exchange.oci import Registry

USER_AGENT = "PredictionDB wx-exchange (+https://github.com/the78mole/PredictionDB)"


def _hours(text: str) -> tuple[int, ...]:
    hours = tuple(int(h) for h in text.split(",") if h.strip())
    if not hours or any(h not in icon_eu.MAIN_HOURS for h in hours):
        raise argparse.ArgumentTypeError(f"erlaubt: {icon_eu.MAIN_HOURS}")
    return hours


def add_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """@relation(SWR-WXX-090, scope=function)"""
    ip = sub.add_parser("icon-eu", help="ICON-EU (DWD) je Hauptlauf in GHCR sichern")
    ip.add_argument("--icon-eu-repository", default=icon_eu.REPOSITORY)
    cmd = ip.add_subparsers(dest="cmd", required=True)
    p = cmd.add_parser("publish", help="fertige Hauptläufe vom DWD holen und nach GHCR")
    p.add_argument(
        "--hours",
        type=_hours,
        default=icon_eu.MAIN_HOURS,
        metavar="HH,…",
        help="Laufzeiten (Standard 0,6,12,18)",
    )
    p.add_argument("--limit", type=int, help="höchstens so viele Läufe")
    p.add_argument("--dry-run", action="store_true", help="nur bauen und Größe melden")


def main(args: argparse.Namespace) -> int:
    """@relation(SWR-WXX-090, scope=function)"""
    timeout = httpx.Timeout(120.0, connect=15.0)
    with (
        httpx.Client(
            timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT}
        ) as dwd,
        httpx.Client(timeout=timeout) as client,
    ):
        registry = Registry(
            args.registry,
            args.icon_eu_repository,
            client,
            username=os.environ.get("WX_EXCHANGE_USERNAME"),
            password=os.environ.get("WX_EXCHANGE_TOKEN") or None,
            read_only=args.dry_run,
        )
        publisher = icon_eu.IconEuPublisher(registry, icon_eu.DwdSource(dwd), hours=args.hours)
        results = publisher.publish(dry_run=args.dry_run, limit=args.limit)
    print(json.dumps([r.as_dict() for r in results], indent=1))
    return 1 if any(r.status == "failed" for r in results) else 0
