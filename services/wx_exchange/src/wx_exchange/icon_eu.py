"""ICON-EU des DWD täglich sichern: zugeschnittene Läufe als OCI-Artefakt in GHCR.

Der DWD hält ICON-EU auf ``opendata.dwd.de`` nur rund 24 Stunden vor. Damit eine
Trainingshistorie entsteht, holt ``wx-exchange icon-eu publish`` (Workflow ``icon-eu.yml``) jeden
fertigen Hauptlauf, schneidet ihn auf Deutschland und die Nachbarn zu und legt ihn als
``ghcr.io/the78mole/predictiondb-data/icon-eu-silver:JJJJ-MM-TT-HHz`` ab. In Modell und Gold
geht ICON-EU (noch) nicht ein.

Seit 2026 liefert der DWD ICON-EU nur noch auf dem nativen Dreiecksgitter (``unstructured_grid``,
768.608 Zellen, Pfade ``weather/nwp/v1/m/icon-eu/p/<FELD>/r/<Lauf>/s/PT<HHH>H00M.grib2``). Die
Koordinaten stehen in den Feldern ``CLAT``/``CLON`` jedes Laufs. Das Artefakt behält dieses
Gitter (kein Regridding), nur die Zellen im Ausschnitt ``BBOX``.

Aufbau eines Artefakts (ein Manifest je Lauf):

- ``grid.npz``: ``index`` (Zelle im vollen Gitter), ``lat``, ``lon``, ``hsurf``, ``fr_land`` und
  die Halbflächenhöhen ``hhl_71`` … ``hhl_75`` (Höhe der Modellflächen 71/72 über Grund ist
  ``(hhl_k + hhl_k+1) / 2 - hhl_75``, im Median etwa 164 m und 94 m).
- je Feld ``<KEY>.i16.xz``: Werte ``(wert - offset) / precision`` gerundet als int16, entlang der
  Schritte differenziert (modulo 2^16), Bytes nach High/Low getrennt, mit xz gepackt. Fehlwerte
  sind ``-32768``. Form, Schritte, Präzision und Offset stehen in den Layer-Annotationen und in
  ``run.json``; ``decode_field`` kehrt das um.
- ``run.json``: Lauf, Quelle, Lizenz, Gitter-UUID, Felder mit Schritten und Kodierung.

@relation(SWA-WXX-ICON-EU, scope=file)
"""

from __future__ import annotations

import io
import json
import logging
import lzma
import re
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx
import numpy as np
import numpy.typing as npt

from wx_exchange.artifact import PREFIX, description
from wx_exchange.oci import EMPTY, MANIFEST, Registry, digest

log = logging.getLogger(__name__)

REPOSITORY = "the78mole/predictiondb-data/icon-eu-silver"
BASE_URL = "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p"
#: Format der Artefakte; ändert sich die Kodierung, steigt die Version
ICON_EU_VERSION = "1"
ARTIFACT_TYPE = "application/vnd.predictiondb.icon-eu.v1"
FIELD_TYPE = "application/vnd.predictiondb.icon-eu.field.v1.i16+xz"
GRID_TYPE = "application/vnd.predictiondb.icon-eu.grid.v1+npz"
RUN_TYPE = "application/vnd.predictiondb.icon-eu.run.v1+json"
ATTRIBUTION = "Quelle: Deutscher Wetterdienst (ICON-EU), zugeschnitten und kodiert"
LICENSE = (
    "DWD Open Data, Nutzungsbedingungen https://www.dwd.de/EN/service/legal_notice/"
    "legal_notice_node.html; Quelle: Deutscher Wetterdienst, zugeschnitten und kodiert"
)
#: Deutschland und alle Nachbarn (FR, BE, NL, LU, CH, AT, CZ, PL, DK) samt Nord- und Ostsee,
#: dazu SE4 und Süd-Norwegen bis 58° N: (Süd, Nord, West, Ost) in Grad
BBOX = (42.0, 58.0, -5.0, 24.5)
#: Hauptläufe mit 120 h; die Zwischenläufe (03, 09, …) reichen nur 30 h weit
MAIN_HOURS = (0, 6, 12, 18)
#: Schritte, die jeder Hauptlauf für jedes Feld haben muss: stündlich bis 78 h, dann 3-stündlich
CORE_STEPS = (*range(0, 79), *range(81, 121, 3))
#: Felder mit ``hourly`` liefert der DWD stündlich bis 120 h (Wind 10 m, Böen, Strahlung)
HOURLY_STEPS = tuple(range(0, 121))
#: höchstens so viele Downloads gleichzeitig (DWD-Server, eine Datei je Feld und Schritt)
DOWNLOADS = 16
INT16_MISSING = -32768
#: Wartezeiten zwischen Wiederholungen beim DWD (Sekunden). Zusammen gut 9 min, damit ein
#: kurzer Ausfall von opendata.dwd.de (17.12.2026 21:41 UTC: Verbindungsaufbau rund eine Minute
#: lang gescheitert) nicht den ganzen Lauf abbricht.
RETRY_WAITS = (5.0, 20.0, 60.0, 180.0, 300.0)
_INT16_MAX = 32767


@dataclass(frozen=True)
class Field:
    """Ein Feld eines Laufs mit seiner Kodierung."""

    key: str
    path: str
    unit: str
    precision: float
    offset: float = 0.0
    title: str = ""
    hourly: bool = False

    @property
    def expected(self) -> tuple[int, ...]:
        """Pflichtschritte dieses Felds in einem Hauptlauf."""
        return HOURLY_STEPS if self.hourly else CORE_STEPS


#: Wind (10 m, Böen, Modellflächen 72 ≈ 94 m und 71 ≈ 164 m über Grund) und PV (Direkt- und
#: Diffusstrahlung als Mittel seit Laufbeginn, Bewölkung, Temperatur, Schnee auf Modulen),
#: dazu Luftdruck auf Meereshöhe für die Großwetterlage (Flaute, Dunkelflaute)
FIELDS: tuple[Field, ...] = (
    Field("U_10M", "U_10M", "m/s", 0.1, title="Wind U 10 m", hourly=True),
    Field("V_10M", "V_10M", "m/s", 0.1, title="Wind V 10 m", hourly=True),
    Field(
        "VMAX_10M",
        "VMAX_10M",
        "m/s",
        0.1,
        title="Böen 10 m, Maximum seit letztem Schritt",
        hourly=True,
    ),
    Field("U_ML72", "U/lvt1/150/lv1/72", "m/s", 0.1, title="Wind U Modellfläche 72 (~94 m)"),
    Field("V_ML72", "V/lvt1/150/lv1/72", "m/s", 0.1, title="Wind V Modellfläche 72 (~94 m)"),
    Field("U_ML71", "U/lvt1/150/lv1/71", "m/s", 0.1, title="Wind U Modellfläche 71 (~164 m)"),
    Field("V_ML71", "V/lvt1/150/lv1/71", "m/s", 0.1, title="Wind V Modellfläche 71 (~164 m)"),
    Field("T_2M", "T_2M", "K", 0.05, 273.15, title="Temperatur 2 m"),
    Field(
        "ASWDIR_S",
        "ASWDIR_S",
        "W/m2",
        0.5,
        title="Direktstrahlung, Mittel seit Laufbeginn",
        hourly=True,
    ),
    Field(
        "ASWDIFD_S",
        "ASWDIFD_S",
        "W/m2",
        0.5,
        title="Diffusstrahlung, Mittel seit Laufbeginn",
        hourly=True,
    ),
    Field("CLCT", "CLCT", "%", 0.5, title="Gesamtbedeckung"),
    Field("H_SNOW", "H_SNOW", "m", 0.005, title="Schneehöhe"),
    Field("PMSL", "PMSL", "Pa", 10.0, 101325.0, title="Luftdruck auf Meereshöhe (Großwetterlage)"),
)
#: statische Felder des Gitters (Schritt 0 jedes Laufs)
GRID_FIELDS = {
    "lat": "CLAT",
    "lon": "CLON",
    "hsurf": "HSURF",
    "fr_land": "FR_LAND",
    **{f"hhl_{k}": f"HHL/lvt1/150/lv1/{k}" for k in range(71, 76)},
}


# --- Kodierung ----------------------------------------------------------------------------------


def _shuffle(a: npt.NDArray[np.int16]) -> bytes:
    b = np.ascontiguousarray(a.astype("<i2")).view(np.uint8).reshape(*a.shape, 2)
    return np.ascontiguousarray(np.moveaxis(b, -1, 0)).tobytes()


def _unshuffle(data: bytes, shape: tuple[int, int]) -> npt.NDArray[np.int16]:
    b = np.frombuffer(data, dtype=np.uint8).reshape(2, *shape)
    out: npt.NDArray[np.int16] = (
        np.ascontiguousarray(np.moveaxis(b, 0, -1)).view("<i2").reshape(shape).astype(np.int16)
    )
    return out


def encode_field(values: npt.NDArray[np.floating[Any]], spec: Field) -> bytes:
    """Werte ``[Schritt, Zelle]`` als int16-Differenzen, byteweise getrennt, xz-gepackt.

    @relation(SWR-WXX-091, scope=function)
    """
    if values.ndim != 2:
        raise ValueError("erwartet [Schritt, Zelle]")
    missing = ~np.isfinite(values)
    scaled = np.round((np.where(missing, spec.offset, values) - spec.offset) / spec.precision)
    over = np.abs(scaled) > _INT16_MAX
    if over.any():
        # nur bei unsinnigen Werten; lieber kappen als den ganzen Lauf verlieren
        log.warning("%s: %d Werte außerhalb des int16-Bereichs gekappt", spec.key, over.sum())
        scaled = np.clip(scaled, -_INT16_MAX, _INT16_MAX)
    q = scaled.astype(np.int16)
    q[missing] = INT16_MISSING
    # modulo 2^16: Überlauf der Differenz ist gewollt, cumsum in int16 hebt ihn wieder auf
    d = np.diff(q, axis=0, prepend=np.zeros((1, q.shape[1]), dtype=np.int16))
    return lzma.compress(_shuffle(d), preset=6)


def decode_field(data: bytes, shape: tuple[int, int], spec: Field) -> npt.NDArray[np.float32]:
    """Umkehrung von ``encode_field``; Fehlwerte werden ``NaN``.

    @relation(SWR-WXX-091, scope=function)
    """
    d = _unshuffle(lzma.decompress(data), shape)
    q = np.cumsum(d, axis=0, dtype=np.int16)
    out = (q.astype(np.float64) * spec.precision + spec.offset).astype(np.float32)
    out[q == INT16_MISSING] = np.nan
    return out


# --- Quelle ------------------------------------------------------------------------------------


class Source(Protocol):
    def runs(self) -> list[datetime]: ...

    def steps(self, path: str, run: datetime) -> list[int]: ...

    def get(self, path: str, run: datetime, step: int) -> bytes: ...


def run_dir(run: datetime) -> str:
    return run.strftime("%Y-%m-%dT%H:%M")


_RUN = re.compile(r'href="(\d{4}-\d{2}-\d{2}T\d{2})(?:%3A|:)00/"')
_STEP = re.compile(r'href="PT(\d{3})H00M\.grib2"')


@dataclass
class DwdSource:
    """Verzeichnislisten und Dateien von ``opendata.dwd.de``."""

    client: httpx.Client
    base: str = BASE_URL

    def _get(self, url: str) -> httpx.Response:
        """GET mit Wiederholung bei Netzfehlern und 5xx; die letzte Antwort zählt."""
        for wait in RETRY_WAITS:
            try:
                r = self.client.get(url)
            except httpx.TransportError as e:
                log.warning("DWD %s: %s", url, e)
            else:
                if r.status_code < 500:
                    return r
                log.warning("DWD %s: HTTP %d", url, r.status_code)
            time.sleep(wait)
        return self.client.get(url)

    def runs(self) -> list[datetime]:
        r = self._get(f"{self.base}/CLAT/r/")
        r.raise_for_status()
        return sorted(
            datetime.strptime(m, "%Y-%m-%dT%H").replace(tzinfo=UTC) for m in _RUN.findall(r.text)
        )

    def steps(self, path: str, run: datetime) -> list[int]:
        r = self._get(f"{self.base}/{path}/r/{run_dir(run)}/s/")
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return sorted({int(s) for s in _STEP.findall(r.text)})

    def get(self, path: str, run: datetime, step: int) -> bytes:
        r = self._get(f"{self.base}/{path}/r/{run_dir(run)}/s/PT{step:03d}H00M.grib2")
        r.raise_for_status()
        return r.content


Decoder = Callable[[bytes], tuple[npt.NDArray[np.float64], dict[str, Any]]]


def decode_grib(data: bytes) -> tuple[npt.NDArray[np.float64], dict[str, Any]]:
    """Werte und Kopf einer GRIB2-Nachricht (ecCodes)."""
    import eccodes as ec

    h = ec.codes_new_from_message(data)
    try:
        values = np.asarray(ec.codes_get_values(h), dtype=np.float64)
        missing = ec.codes_get_double(h, "missingValue")
        if ec.codes_get_long(h, "bitmapPresent"):
            values[values == missing] = np.nan
        meta = {
            "grid_type": ec.codes_get_string(h, "gridType"),
            "grid_uuid": ec.codes_get_string(h, "uuidOfHGrid")
            if ec.codes_is_defined(h, "uuidOfHGrid")
            else "",
            "points": int(ec.codes_get_long(h, "numberOfDataPoints")),
        }
    finally:
        ec.codes_release(h)
    return values, meta


# --- Artefakt ----------------------------------------------------------------------------------


def tag(run: datetime) -> str:
    """``2026-12-15 00 UTC`` → ``2026-12-15-00z``.

    @relation(SWR-WXX-090, scope=function)
    """
    return run.strftime("%Y-%m-%d-%Hz")


_TAG = re.compile(r"\A(\d{4}-\d{2}-\d{2})-(00|06|12|18)z\Z")


def parse_tag(text: str) -> datetime | None:
    m = _TAG.match(text)
    if not m:
        return None
    return datetime.strptime(f"{m.group(1)}T{m.group(2)}", "%Y-%m-%dT%H").replace(tzinfo=UTC)


def _descriptor(media: str, data: bytes, title: str, **extra: str) -> dict[str, Any]:
    return {
        "mediaType": media,
        "digest": digest(data),
        "size": len(data),
        "annotations": {"org.opencontainers.image.title": title, **extra},
    }


@dataclass
class RunResult:
    run: datetime
    status: str  # published | exists | pending | failed | dry-run
    detail: str = ""
    bytes: int = 0
    missing: dict[str, list[int]] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "run": self.run.isoformat(),
            "tag": tag(self.run),
            "status": self.status,
            "detail": self.detail,
            "bytes": self.bytes,
            "missing": self.missing,
        }


@dataclass
class IconEuPublisher:
    """Holt fertige Hauptläufe, schneidet sie zu und legt sie als Artefakt ab."""

    registry: Registry | None
    source: Source
    decode: Decoder = decode_grib
    fields: tuple[Field, ...] = FIELDS
    bbox: tuple[float, float, float, float] = BBOX
    hours: tuple[int, ...] = MAIN_HOURS
    workers: int = DOWNLOADS
    source_url: str = "https://github.com/the78mole/PredictionDB"
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    #: Läufe, die so alt sind, gehen auch unvollständig ins Archiv (bevor der DWD sie löscht)
    give_up_after: timedelta = timedelta(hours=18)

    def candidates(self, existing: Iterable[str]) -> list[datetime]:
        """Hauptläufe auf dem Server, die in GHCR noch fehlen, älteste zuerst.

        @relation(SWR-WXX-090, scope=function)
        """
        have = set(existing)
        return [r for r in self.source.runs() if r.hour in self.hours and tag(r) not in have]

    def missing_steps(self, run: datetime) -> tuple[dict[str, list[int]], dict[str, list[int]]]:
        """Vorhandene und fehlende Pflichtschritte je Feld."""
        listed: dict[str, list[int]] = {}
        missing: dict[str, list[int]] = {}
        for spec in self.fields:
            steps = self.source.steps(spec.path, run)
            listed[spec.key] = steps
            gap = sorted(set(spec.expected) - set(steps))
            if gap:
                missing[spec.key] = gap
        return listed, missing

    def _fetch(
        self,
        jobs: list[tuple[str, int]],
        run: datetime,
        index: npt.NDArray[np.int32],
        points: int,
        grid_uuid: str,
    ) -> list[npt.NDArray[np.float64] | None]:
        """Schritte laden und gleich zuschneiden (ein volles Feld hat 768.608 Zellen).

        Jede Nachricht muss auf demselben Gitter liegen wie ``CLAT``/``CLON`` (Zellzahl und
        ``uuidOfHGrid``), sonst gilt der Schritt als fehlend.
        """

        def one(job: tuple[str, int]) -> npt.NDArray[np.float64] | None:
            path, step = job
            try:
                values, meta = self.decode(self.source.get(path, run, step))
            except Exception as e:  # auch ecCodes-Fehler: der Schritt gilt als fehlend
                log.warning("ICON-EU %s %s +%d h: %s", tag(run), path, step, e)
                return None
            if values.shape[0] != points or meta.get("grid_uuid", "") != grid_uuid:
                log.warning(
                    "ICON-EU %s %s +%d h: anderes Gitter (%d Zellen, %s)",
                    tag(run),
                    path,
                    step,
                    values.shape[0],
                    meta.get("grid_uuid"),
                )
                return None
            return values[index]

        with ThreadPoolExecutor(self.workers) as ex:
            return list(ex.map(one, jobs))

    def build(self, run: datetime) -> tuple[list[tuple[dict[str, Any], bytes]], dict[str, Any]]:
        """Layer und Laufbeschreibung eines Laufs.

        @relation(SWR-WXX-090, SWR-WXX-091, scope=function)
        """
        listed, missing = self.missing_steps(run)
        # Gitter
        grid_raw = {}
        meta0: dict[str, Any] = {}
        for name, path in GRID_FIELDS.items():
            values, meta = self.decode(self.source.get(path, run, 0))
            grid_raw[name] = values
            meta0 = meta0 or meta
            if meta.get("grid_uuid") != meta0.get("grid_uuid") or len(values) != len(
                grid_raw["lat"]
            ):
                raise RuntimeError(f"{path}: anderes Gitter als CLAT")
        lat = grid_raw["lat"]
        # Länge auf [-180, 180) bringen, falls der DWD einmal 0-360° liefert
        lon = (grid_raw["lon"] + 180.0) % 360.0 - 180.0
        grid_raw["lon"] = lon
        points = int(lat.shape[0])
        grid_uuid = str(meta0.get("grid_uuid", ""))
        s, n, w, e = self.bbox
        index = np.flatnonzero((lat >= s) & (lat <= n) & (lon >= w) & (lon <= e)).astype(np.int32)
        if index.size == 0:
            raise RuntimeError("keine Zelle im Ausschnitt")
        buf = io.BytesIO()
        arrays: dict[str, Any] = {"index": index}
        arrays.update({k: v[index].astype(np.float32) for k, v in grid_raw.items()})
        np.savez_compressed(buf, **arrays)
        grid_bytes = buf.getvalue()
        layers: list[tuple[dict[str, Any], bytes]] = [
            (
                _descriptor(
                    GRID_TYPE,
                    grid_bytes,
                    "grid.npz",
                    **{
                        f"{PREFIX}run": run.isoformat(),
                        f"{PREFIX}grid_uuid": grid_uuid,
                        f"{PREFIX}points": str(index.size),
                    },
                ),
                grid_bytes,
            )
        ]
        field_meta: dict[str, Any] = {}
        for spec in self.fields:
            steps = listed[spec.key]
            if not steps:
                continue
            got = self._fetch([(spec.path, st) for st in steps], run, index, points, grid_uuid)
            rows = []
            kept: list[int] = []
            for st, row in zip(steps, got, strict=True):
                if row is None:
                    missing.setdefault(spec.key, []).append(st)
                    continue
                rows.append(row)
                kept.append(st)
            if not rows:
                continue
            data = encode_field(np.stack(rows), spec)
            info = {
                "steps": kept,
                "shape": [len(kept), int(index.size)],
                "unit": spec.unit,
                "precision": spec.precision,
                "offset": spec.offset,
                "title": spec.title,
                "dwd_path": spec.path,
            }
            field_meta[spec.key] = info
            layers.append(
                (
                    _descriptor(
                        FIELD_TYPE,
                        data,
                        f"{spec.key}.i16.xz",
                        **{
                            f"{PREFIX}run": run.isoformat(),
                            f"{PREFIX}model": "icon-eu",
                            f"{PREFIX}icon_eu_version": ICON_EU_VERSION,
                            f"{PREFIX}steps": ",".join(str(st) for st in kept),
                            f"{PREFIX}shape": f"{len(kept)},{index.size}",
                            f"{PREFIX}precision": repr(spec.precision),
                            f"{PREFIX}offset": repr(spec.offset),
                            f"{PREFIX}unit": spec.unit,
                        },
                    ),
                    data,
                )
            )
        missing = {k: sorted(set(v)) for k, v in missing.items() if v}
        run_info = {
            "version": ICON_EU_VERSION,
            "model": "icon-eu",
            "run": run.isoformat(),
            "source": BASE_URL,
            "license": LICENSE,
            "grid": {
                "type": meta0.get("grid_type", ""),
                "uuid": meta0.get("grid_uuid", ""),
                "points_full": meta0.get("points", 0),
                "points": int(index.size),
                "bbox": {"south": s, "north": n, "west": w, "east": e},
            },
            "encoding": "int16, Differenz entlang der Schritte, Bytes getrennt (high/low), xz",
            "fields": field_meta,
            "missing": missing,
            "built": self.clock().isoformat(timespec="seconds"),
        }
        run_bytes = json.dumps(run_info, indent=1, sort_keys=True).encode()
        layers.append((_descriptor(RUN_TYPE, run_bytes, "run.json"), run_bytes))
        return layers, run_info

    def manifest(
        self, run: datetime, layers: list[dict[str, Any]], info: dict[str, Any]
    ) -> dict[str, Any]:
        complete = "false" if info["missing"] else "true"
        return {
            "schemaVersion": 2,
            "mediaType": MANIFEST,
            "artifactType": ARTIFACT_TYPE,
            "config": EMPTY,
            "layers": layers,
            "annotations": {
                "org.opencontainers.image.source": self.source_url,
                "org.opencontainers.image.licenses": "LicenseRef-DWD-OpenData",
                "org.opencontainers.image.description": description(
                    "ICON-EU (DWD) je Hauptlauf, natives Gitter zugeschnitten auf Deutschland "
                    "und Nachbarn (42-58° N, 5° W-24,5° O), Wind 10 m/94 m/164 m, Böen, "
                    "Strahlung, Bewölkung, Temperatur, Schnee, Druck; "
                    "Quelle: Deutscher Wetterdienst."
                ),
                "org.opencontainers.image.created": info["built"],
                f"{PREFIX}attribution": ATTRIBUTION,
                f"{PREFIX}model": "icon-eu",
                f"{PREFIX}run": run.isoformat(),
                f"{PREFIX}bbox": ",".join(str(v) for v in self.bbox),
                f"{PREFIX}icon_eu_version": ICON_EU_VERSION,
                f"{PREFIX}complete": complete,
                f"{PREFIX}points": str(info["grid"]["points"]),
            },
        }

    def publish_run(self, run: datetime, *, dry_run: bool = False) -> RunResult:
        """Einen Lauf veröffentlichen, wenn er fertig ist (oder bald vom Server verschwindet).

        @relation(SWR-WXX-090, SWR-WXX-091, scope=function)
        """
        _, missing = self.missing_steps(run)
        old = self.clock() - run >= self.give_up_after
        if missing and not old:
            n = sum(len(v) for v in missing.values())
            return RunResult(run, "pending", f"{n} Pflichtschritte fehlen noch", missing=missing)
        layers, info = self.build(run)
        if info["missing"] and not old:
            # Download oder Dekodieren gescheitert: beim nächsten Start noch einmal versuchen
            n = sum(len(v) for v in info["missing"].values())
            return RunResult(run, "pending", f"{n} Schritte nicht geladen", missing=info["missing"])
        if not info["fields"]:
            return RunResult(run, "failed", "kein Feld geladen", missing=info["missing"])
        size = sum(len(b) for _, b in layers)
        if dry_run or self.registry is None:
            return RunResult(run, "dry-run", bytes=size, missing=info["missing"])
        if self.registry.manifest(tag(run)) is not None:
            # ein anderer Lauf des Workflows war schneller; nichts überschreiben
            return RunResult(run, "exists", "inzwischen veröffentlicht")
        for _, data in layers:
            self.registry.push_blob(data)
        self.registry.put_manifest(tag(run), self.manifest(run, [d for d, _ in layers], info))
        detail = "unvollständig" if info["missing"] else ""
        return RunResult(run, "published", detail, bytes=size, missing=info["missing"])

    def publish(self, *, dry_run: bool = False, limit: int | None = None) -> list[RunResult]:
        """Alle fehlenden Hauptläufe (älteste zuerst).

        @relation(SWR-WXX-090, scope=function)
        """
        existing = self.registry.tags() if self.registry is not None else []
        out: list[RunResult] = []
        for run in self.candidates(existing)[:limit]:
            try:
                res = self.publish_run(run, dry_run=dry_run)
            except Exception as e:  # ein Lauf darf die anderen nicht aufhalten
                log.exception("ICON-EU %s", tag(run))
                res = RunResult(run, "failed", f"{type(e).__name__}: {e}")
            log.info("ICON-EU %s: %s %s", tag(run), res.status, res.detail)
            out.append(res)
        return out


def load_run(
    registry: Registry, run: datetime
) -> tuple[dict[str, Any], dict[str, npt.NDArray[Any]]]:
    """Einen Lauf aus GHCR lesen: ``run.json`` und je Feld ``[Schritt, Zelle]`` plus Gitter.

    @relation(SWR-WXX-091, scope=function)
    """
    manifest = registry.manifest(tag(run))
    if manifest is None:
        raise KeyError(tag(run))
    blobs = {
        d["annotations"]["org.opencontainers.image.title"]: registry.blob(d["digest"])
        for d in manifest["layers"]
    }
    info: dict[str, Any] = json.loads(blobs["run.json"])
    with np.load(io.BytesIO(blobs["grid.npz"])) as z:
        arrays: dict[str, npt.NDArray[Any]] = {f"grid.{k}": z[k] for k in z.files}
    specs = {f.key: f for f in FIELDS}
    for key, meta in info["fields"].items():
        spec = specs.get(key) or Field(key, meta["dwd_path"], meta["unit"], meta["precision"])
        spec = Field(key, spec.path, meta["unit"], float(meta["precision"]), float(meta["offset"]))
        shape = (int(meta["shape"][0]), int(meta["shape"][1]))
        arrays[key] = decode_field(blobs[f"{key}.i16.xz"], shape, spec)
    return info, arrays
