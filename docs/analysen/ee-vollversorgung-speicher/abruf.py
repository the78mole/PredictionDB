"""Rohdaten für ee-vollversorgung-speicher laden (nur lokal in einen Cache, nicht ins Repo).

Quelle: Energy-Charts (Fraunhofer ISE), Lizenz CC BY 4.0 (Upstream: SMARD/Bundesnetzagentur für
DE, ENTSO-E Transparency Platform für die Nachbarländer).

- /public_power je Land für 2025, für DE zusätzlich 2021 bis 2024 (Wetterjahre)
- /cbet (kommerzieller Außenhandel je Grenze) je Land für 2025
- /installed_power jährlich je Land
- /public_power DE für Oktober und November 2026 (Teil 3)

Aufruf aus dem Repository-Wurzelverzeichnis::

    uv run --no-project python -I docs/analysen/ee-vollversorgung-speicher/abruf.py --cache /tmp/eev
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

EC = "https://api.energy-charts.info"
LAENDER = ("de", "at", "be", "ch", "cz", "dk", "fr", "nl", "no", "pl", "se")
JAHR = 2025
DE_JAHRE = (2021, 2022, 2023, 2024, 2025)


def hole(url: str) -> bytes:
    fehler: Exception | None = None
    for versuch in range(5):
        try:
            with urllib.request.urlopen(url, timeout=600) as r:
                data: bytes = r.read()
                return data
        except Exception as exc:  # Netzfehler: bis zu 5 Versuche mit Pause
            fehler = exc
            time.sleep(10 * (versuch + 1))
    assert fehler is not None
    raise fehler


def zeit(jahr: int) -> str:
    # ganze Jahre in Ortszeit plus einen Tag Rand, geschnitten wird in auswertung.py
    return f"start={jahr - 1}-12-31T00:00Z&end={jahr + 1}-01-01T23:59Z"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    args = ap.parse_args()
    ziel = args.cache / "ec"
    ziel.mkdir(parents=True, exist_ok=True)
    auftraege: dict[str, str] = {}
    for land in LAENDER:
        jahre = DE_JAHRE if land == "de" else (JAHR,)
        for jahr in jahre:
            auftraege[f"public_power_{land}_{jahr}"] = (
                f"{EC}/public_power?country={land}&{zeit(jahr)}"
            )
        auftraege[f"cbet_{land}_{JAHR}"] = f"{EC}/cbet?country={land}&{zeit(JAHR)}"
        auftraege[f"installed_power_{land}"] = (
            f"{EC}/installed_power?country={land}&time_step=yearly"
        )
    # Nachtrag (Teil 3): Oktober und November 2026 in Viertelstunden, Ortszeit
    auftraege["public_power_de_2026_okt_nov"] = (
        f"{EC}/public_power?country=de&start=2026-09-30T22:00Z&end=2026-11-30T23:00Z"
    )
    for name, url in auftraege.items():
        datei = ziel / f"{name}.json"
        if datei.exists() and datei.stat().st_size > 0:
            continue
        inhalt = hole(url)
        json.loads(inhalt)  # nur vollständiges JSON in den Cache
        tmp = datei.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_bytes(inhalt)
        tmp.replace(datei)
        print(name, len(inhalt), flush=True)


if __name__ == "__main__":
    main()
