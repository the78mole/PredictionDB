"""Abruf der freien Eingangsdaten für die Analyse des Prognosefehlers am 03.12.2026 (mit Cache).

* SMARD (Bundesnetzagentur | SMARD.de, CC BY 4.0): Stundenwerte Preis, Residuallast-, Last-,
  Wind- und PV-Prognose der ÜNB sowie Ist-Erzeugung Wind und PV.
* Energy-Charts.info (Fraunhofer ISE, CC BY 4.0): ÜNB-Day-Ahead-Prognose Wind und Last für den
  Liefertag (``/public_power_forecast``) und Day-Ahead-Preise der Nachbarzonen (``/price``,
  Lizenz laut ``license_info``: CC BY 4.0 von Bundesnetzagentur | SMARD.de).
* Eigene Champion-Prognose von GitHub Pages (CC BY 4.0, Format ``predictiondb.forecast.v1``).

Teile übernommen aus ``../samstagspreis-2026-11-07/daten.py``.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

SMARD = "https://www.smard.de/app/chart_data"
EC = "https://api.energy-charts.info"
PAGES = "https://the78mole.github.io/PredictionDB/prognose/de_lu"
TZ = "Europe/Berlin"

_CLIENT = httpx.Client(
    timeout=httpx.Timeout(30.0, read=120.0),
    follow_redirects=True,
    headers={"User-Agent": "PredictionDB-Analyse"},
)


def _get(url: str, params: dict[str, str] | None = None) -> httpx.Response:
    for versuch in range(6):
        try:
            r = _CLIENT.get(url, params=params)
        except httpx.TransportError:
            time.sleep(5 * (versuch + 1))
            continue
        if r.status_code in (429, 502, 503):
            time.sleep(10 * (versuch + 1))
            continue
        r.raise_for_status()
        return r
    raise RuntimeError(f"{url}: kein Abruf nach 6 Versuchen")


def smard_reihe(fid: int, region: str, von: str, bis: str, cache: Path) -> pd.Series:
    """Stundenwerte einer SMARD-Reihe zwischen ``von`` und ``bis`` (Ortsdatum, inklusive)."""
    ordner = cache / "smard" / f"{fid}_{region}"
    ordner.mkdir(parents=True, exist_ok=True)
    start = pd.Timestamp(von, tz=TZ)
    ende = pd.Timestamp(bis, tz=TZ) + pd.Timedelta(days=1)
    stamps = _get(f"{SMARD}/{fid}/{region}/index_hour.json").json()["timestamps"]
    stamps = sorted(int(s) for s in stamps)
    teile = []
    for i, st in enumerate(stamps):
        b0 = pd.Timestamp(st, unit="ms", tz="UTC")
        b1 = pd.Timestamp(stamps[i + 1], unit="ms", tz="UTC") if i + 1 < len(stamps) else ende
        if b1 <= start or b0 >= ende:
            continue
        datei = ordner / f"{st}.json"
        if i >= len(stamps) - 2 or not datei.exists():  # jüngste Blöcke werden noch ergänzt
            url = f"{SMARD}/{fid}/{region}/{fid}_{region}_hour_{st}.json"
            datei.write_text(_get(url).text)
        werte = json.loads(datei.read_text())["series"]
        teile.append(pd.DataFrame(werte, columns=["ms", "wert"]))
    df = pd.concat(teile).dropna().drop_duplicates("ms")
    idx = pd.to_datetime(df.ms, unit="ms", utc=True).dt.tz_convert(TZ)
    s = pd.Series(df.wert.to_numpy(float), index=pd.DatetimeIndex(idx)).sort_index()
    return s[(s.index >= start) & (s.index < ende)]


def _ec_json(pfad: str, params: dict[str, str], datei: Path) -> dict[str, Any]:
    if not datei.exists():
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_text(_get(f"{EC}/{pfad}", params).text)
    out: dict[str, Any] = json.loads(datei.read_text())
    return out


def _stundenmittel(sek: list[int], werte: list[float | None]) -> pd.Series:
    idx = pd.to_datetime(pd.Series(sek), unit="s", utc=True).dt.tz_convert(TZ)
    s = pd.Series(pd.to_numeric(pd.Series(werte), errors="coerce").to_numpy(), index=idx)
    return s.resample("1h").mean()


def ec_preis(zone: str, von: str, bis: str, cache: Path) -> tuple[pd.Series, str]:
    d = _ec_json(
        "price",
        {"bzn": zone, "start": von, "end": bis},
        cache / "ec" / f"preis_{zone}_{von}_{bis}.json",
    )
    return _stundenmittel(d["unix_seconds"], d["price"]), str(d.get("license_info", ""))


def ec_uenb_prognose(typ: str, von: str, bis: str, cache: Path) -> pd.Series:
    """ÜNB-Day-Ahead-Prognose DE (``wind_onshore``, ``wind_offshore``, ``load``) in MW je Stunde."""
    d = _ec_json(
        "public_power_forecast",
        {
            "country": "de",
            "production_type": typ,
            "forecast_type": "day-ahead",
            "start": von,
            "end": bis,
        },
        cache / "ec" / f"prognose_{typ}_{von}_{bis}.json",
    )
    return _stundenmittel(d["unix_seconds"], d["forecast_values"])


def pages_json(datei: str, cache: Path, neu: bool = False) -> dict[str, Any]:
    """Eine Pages-Datei der täglichen Prognose (``index.json`` oder ``JJJJ-MM-TT.json``)."""
    ziel = cache / "pages" / datei
    if neu or not ziel.exists():
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(_get(f"{PAGES}/{datei}").text)
    out: dict[str, Any] = json.loads(ziel.read_text())
    return out


def pages_ziel(d: dict[str, Any], ziel: str) -> pd.DataFrame:
    """Prognosereihe ``ziel`` (p10/p50/p90) einer Pages-Datei, Index Ortszeit."""
    df = pd.DataFrame(d["targets"].get(ziel, []))
    if df.empty:
        return df
    idx = pd.to_datetime(df.pop("valid_time"), utc=True).dt.tz_convert(TZ)
    df.index = pd.DatetimeIndex(idx)
    return df.astype(float)
