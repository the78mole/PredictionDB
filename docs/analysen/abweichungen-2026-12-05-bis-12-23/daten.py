"""Abruf der freien Eingangsdaten für die Analyse der Prognoseabweichungen 05.-23.12.2026.

* SMARD (Bundesnetzagentur | SMARD.de, CC BY 4.0): Stundenwerte Preis, Last, Wind, PV und
  Residuallast (Ist) sowie die Day-Ahead-Prognosen der ÜNB.
* Eigene tägliche Champion-Prognose (CC BY 4.0, Format ``predictiondb.forecast.v1``) aus dem
  öffentlichen GHCR-Paket ``ghcr.io/the78mole/predictiondb-forecasts/de_lu`` (ein Tag je Ausgabe),
  weil GitHub Pages nur die letzten 15 Ausgaben vorhält.

``smard_reihe`` und ``pages_ziel`` übernommen aus ``../abweichungen-2026-11-30-bis-12-13/daten.py``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

SMARD = "https://www.smard.de/app/chart_data"
GHCR = "https://ghcr.io"
GHCR_REPO = "the78mole/predictiondb-forecasts/de_lu"
TZ = "Europe/Berlin"

_CLIENT = httpx.Client(
    timeout=httpx.Timeout(30.0, read=120.0),
    follow_redirects=True,
    headers={"User-Agent": "PredictionDB-Analyse"},
)


def _get(
    url: str, params: dict[str, str] | None = None, headers: dict[str, str] | None = None
) -> httpx.Response:
    for versuch in range(6):
        try:
            r = _CLIENT.get(url, params=params, headers=headers)
        except httpx.TransportError:
            time.sleep(5 * (versuch + 1))
            continue
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(10 * (versuch + 1))
            continue
        r.raise_for_status()
        return r
    raise RuntimeError(f"{url}: kein Abruf nach 6 Versuchen")


AUSGABE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _schreibe_json(datei: Path, text: str) -> None:
    """Prüft das JSON und ersetzt die Cache-Datei atomar (kein halber Stand nach Abbruch)."""
    json.loads(text)
    datei.parent.mkdir(parents=True, exist_ok=True)
    # eigener Temp-Name je Schreibvorgang, damit parallele Läufe sich nicht stören
    fd, name = tempfile.mkstemp(dir=datei.parent, prefix=f".{datei.name}.", suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    Path(name).replace(datei)


def _lies_json(datei: Path) -> Any | None:
    """Gecachte Datei oder ``None``, wenn sie fehlt oder kein gültiges JSON ist."""
    try:
        return json.loads(datei.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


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
        roh = _lies_json(datei)
        if i >= len(stamps) - 2 or roh is None:  # jüngste Blöcke werden noch ergänzt
            url = f"{SMARD}/{fid}/{region}/{fid}_{region}_hour_{st}.json"
            text = _get(url).text
            _schreibe_json(datei, text)
            roh = json.loads(text)
        werte = roh["series"]
        teile.append(pd.DataFrame(werte, columns=["ms", "wert"]))
    df = pd.concat(teile).dropna().drop_duplicates("ms")
    idx = pd.to_datetime(df.ms, unit="ms", utc=True).dt.tz_convert(TZ)
    s = pd.Series(df.wert.to_numpy(float), index=pd.DatetimeIndex(idx)).sort_index()
    return s[(s.index >= start) & (s.index < ende)]


def pages_ziel(d: dict[str, Any], ziel: str) -> pd.DataFrame:
    """Prognosereihe ``ziel`` (p10/p50/p90) einer Pages-Datei, Index Ortszeit."""
    df = pd.DataFrame(d["targets"].get(ziel, []))
    if df.empty:
        return df
    idx = pd.to_datetime(df.pop("valid_time"), utc=True).dt.tz_convert(TZ)
    df.index = pd.DatetimeIndex(idx)
    return df.astype(float)


def ghcr_prognose(ausgabe: str, cache: Path) -> tuple[dict[str, Any], str]:
    """Tägliche Prognose ``JJJJ-MM-TT`` aus GHCR (anonymer Pull) und Digest der JSON-Schicht."""
    if not AUSGABE.fullmatch(ausgabe):
        raise ValueError(f"unerwartetes Ausgabedatum: {ausgabe!r}")
    ziel = cache / "ghcr" / f"{ausgabe}.json"
    meta = cache / "ghcr" / f"{ausgabe}.digest"
    # Cache nur verwenden, wenn der Inhalt zum gespeicherten Digest passt (Paar bleibt konsistent).
    # Der Lauf hält bewusst den einmal geladenen Stand fest; lauf.json nennt die Digests.
    if ziel.exists() and meta.exists():
        roh = ziel.read_bytes()
        digest = meta.read_text().strip()
        if digest == "sha256:" + hashlib.sha256(roh).hexdigest():
            return json.loads(roh), digest
    token = _get(f"{GHCR}/token", {"scope": f"repository:{GHCR_REPO}:pull"}).json()["token"]
    auth = {"Authorization": f"Bearer {token}"}
    r = _get(
        f"{GHCR}/v2/{GHCR_REPO}/manifests/{ausgabe}",
        headers={**auth, "Accept": "application/vnd.oci.image.manifest.v1+json"},
    )
    schicht = next(
        s
        for s in r.json()["layers"]
        if s.get("annotations", {}).get("org.opencontainers.image.title") == f"{ausgabe}.json"
    )
    b = _get(f"{GHCR}/v2/{GHCR_REPO}/blobs/{schicht['digest']}", headers=auth)
    if "sha256:" + hashlib.sha256(b.content).hexdigest() != schicht["digest"]:
        raise RuntimeError(f"{ausgabe}: Digest der JSON-Schicht passt nicht")
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(str(schicht["digest"]))
    _schreibe_json(ziel, b.text)
    return json.loads(b.content), str(schicht["digest"])
