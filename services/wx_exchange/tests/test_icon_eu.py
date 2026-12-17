"""ICON-EU des DWD je Lauf in GHCR (``wx_exchange.icon_eu``)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import numpy as np
import pytest

from wx_exchange import icon_eu
from wx_exchange.oci import Registry
from wx_exchange.testing import FakeRegistry

RUN = datetime(2026, 12, 15, 0, tzinfo=UTC)
#: 6 Zellen, davon 3 im Ausschnitt (Breite, Länge)
LAT = np.array([50.0, 30.0, 52.0, 60.0, 45.0, 50.0])
LON = np.array([10.0, 10.0, 0.0, 10.0, 20.0, 40.0])
INSIDE = [0, 2, 4]


def value(path: str, step: int) -> np.ndarray:
    if path == "CLAT":
        return LAT
    if path == "CLON":
        return LON
    return np.arange(6, dtype=np.float64) + step * 0.3 + len(path)


@dataclass
class FakeSource:
    runs_: list[datetime]
    #: fehlende Schritte je Pfad
    gaps: dict[str, set[int]] = field(default_factory=dict)
    gets: int = 0

    def runs(self) -> list[datetime]:
        return self.runs_

    def steps(self, path: str, run: datetime) -> list[int]:
        return [s for s in range(121) if s not in self.gaps.get(path, set())]

    def get(self, path: str, run: datetime, step: int) -> bytes:
        self.gets += 1
        return f"{path}|{step}".encode()


def fake_decode(data: bytes) -> tuple[np.ndarray, dict[str, Any]]:
    path, step = data.decode().split("|")
    return value(path, int(step)), {"grid_type": "unstructured_grid", "grid_uuid": "u", "points": 6}


def registry(fake: FakeRegistry, *, write: bool = True) -> Registry:
    client = httpx.Client(transport=httpx.MockTransport(fake))
    return Registry(fake.host, fake.repository, client, "bot", "secret" if write else None, (0.0,))


def publisher(fake: FakeRegistry, source: FakeSource, now: datetime) -> icon_eu.IconEuPublisher:
    return icon_eu.IconEuPublisher(
        registry(fake), source, decode=fake_decode, workers=2, clock=lambda: now
    )


def test_encode_roundtrip_with_missing_and_wrap() -> None:
    """@relation(SWR-WXX-091, scope=function)"""
    spec = icon_eu.Field("T_2M", "T_2M", "K", 0.05, 273.15)
    rng = np.random.default_rng(1)
    values = 273.15 + rng.normal(0, 20, size=(7, 50))
    values[0, 0] = 273.15 + 1600.0  # fast am Rand von int16: Differenzen laufen über
    values[1, 0] = 273.15 - 1600.0
    values[3, 5] = np.nan
    data = icon_eu.encode_field(values, spec)
    out = icon_eu.decode_field(data, values.shape, spec)
    assert np.isnan(out[3, 5])
    ok = np.isfinite(values)
    assert np.abs(out[ok] - values[ok]).max() <= spec.precision / 2 + 1e-3
    # unsinnige Werte werden gekappt statt den Lauf zu verwerfen
    big = icon_eu.encode_field(np.full((1, 2), 273.15 + 2000.0), spec)
    assert icon_eu.decode_field(big, (1, 2), spec)[0, 0] == pytest.approx(273.15 + 1638.35)


def test_tag() -> None:
    """@relation(SWR-WXX-090, scope=function)"""
    assert icon_eu.tag(RUN.replace(hour=6)) == "2026-12-15-06z"
    assert icon_eu.parse_tag("2026-12-15-06z") == RUN.replace(hour=6)
    assert icon_eu.parse_tag("2026-12-15-03z") is None


def test_publish_pending_complete_and_skip() -> None:
    """@relation(SWR-WXX-090, SWR-WXX-091, scope=function)"""
    fake = FakeRegistry(repository="owner/data/icon-eu-silver")
    runs = [RUN - timedelta(hours=3), RUN, RUN + timedelta(hours=6)]
    # der 06Z-Lauf ist noch nicht ganz da
    source = FakeSource(runs, gaps={"T_2M": {100, 120}})
    young = RUN + timedelta(hours=10)
    res = publisher(fake, FakeSource(runs), young).publish()
    # 21Z ist kein Hauptlauf; 00Z fertig; 06Z ohne Lücke ebenfalls
    assert [r.status for r in res] == ["published", "published"]
    del fake.manifests["2026-12-15-06z"]

    res = publisher(fake, source, young).publish()
    assert [(icon_eu.tag(r.run), r.status) for r in res] == [("2026-12-15-06z", "pending")]
    assert res[0].missing == {"T_2M": [120]}  # 100 ist kein Pflichtschritt (3-stündlich ab 78)

    m = fake.manifest("2026-12-15-00z")
    titles = [d["annotations"]["org.opencontainers.image.title"] for d in m["layers"]]
    assert titles[0] == "grid.npz" and titles[-1] == "run.json"
    assert len(titles) == len(icon_eu.FIELDS) + 2
    assert m["annotations"]["org.predictiondb.complete"] == "true"
    assert len(m["annotations"]["org.opencontainers.image.description"]) <= 512

    info, arrays = icon_eu.load_run(registry(fake, write=False), RUN)
    assert info["grid"]["points"] == 3 and info["missing"] == {}
    assert arrays["grid.index"].tolist() == INSIDE
    assert np.allclose(arrays["grid.lat"], LAT[INSIDE])
    u = arrays["U_10M"]
    assert u.shape == (121, 3)
    assert np.allclose(u[7], value("U_10M", 7)[INSIDE], atol=0.05)

    # alt genug: unvollständig veröffentlichen
    late = publisher(fake, source, RUN + timedelta(hours=6 + 19)).publish()
    assert [(r.status, r.detail) for r in late] == [("published", "unvollständig")]
    m6 = fake.manifest("2026-12-15-06z")
    assert m6["annotations"]["org.predictiondb.complete"] == "false"
    info6, _ = icon_eu.load_run(registry(fake, write=False), RUN + timedelta(hours=6))
    assert info6["missing"] == {"T_2M": [120]}
    assert info6["fields"]["T_2M"]["steps"][-1] == 119

    # nichts mehr zu tun
    gets = source.gets
    assert publisher(fake, source, RUN + timedelta(hours=30)).publish() == []
    assert source.gets == gets


def test_dwd_listing() -> None:
    """@relation(SWR-WXX-090, scope=function)"""
    runs_html = (
        '<a href="../">../</a>\n<a href="2026-12-14T06%3A00/">2026-12-14T06:00/</a>\n'
        '<a href="2026-12-15T00%3A00/">2026-12-15T00:00/</a>\n'
    )
    steps_html = '<a href="PT000H00M.grib2">x</a><a href="PT120H00M.grib2">x</a>'

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/CLAT/r/"):
            return httpx.Response(200, text=runs_html)
        if path.endswith("/s/") and "/T_2M/" in path:
            return httpx.Response(200, text=steps_html)
        return httpx.Response(404)

    src = icon_eu.DwdSource(httpx.Client(transport=httpx.MockTransport(handler)))
    assert src.runs() == [RUN - timedelta(hours=18), RUN]
    assert src.steps("T_2M", RUN) == [0, 120]
    assert src.steps("H_SNOW", RUN) == []


def test_failed_download_stays_pending_and_grid_checked() -> None:
    """@relation(SWR-WXX-090, scope=function)"""
    fake = FakeRegistry(repository="owner/data/icon-eu-silver")
    source = FakeSource([RUN])

    def flaky(data: bytes) -> tuple[np.ndarray, dict[str, Any]]:
        path, step = data.decode().split("|")
        if path == "CLCT" and step == "5":
            raise RuntimeError("ecCodes: Ende der Nachricht")
        if path == "H_SNOW" and step == "7":
            return np.zeros(6), {"grid_uuid": "anderes", "points": 6}
        return fake_decode(data)

    def pub(now: datetime) -> icon_eu.IconEuPublisher:
        return icon_eu.IconEuPublisher(
            registry(fake), source, decode=flaky, workers=2, clock=lambda: now
        )

    res = pub(RUN + timedelta(hours=4)).publish()
    assert [r.status for r in res] == ["pending"]
    assert res[0].missing == {"CLCT": [5], "H_SNOW": [7]}
    assert fake.manifest_puts() == 0

    res = pub(RUN + timedelta(hours=19)).publish()
    assert [(r.status, r.detail) for r in res] == [("published", "unvollständig")]
    info, _ = icon_eu.load_run(registry(fake, write=False), RUN)
    assert info["missing"] == {"CLCT": [5], "H_SNOW": [7]}
    layer = fake.manifest("2026-12-15-00z")["layers"][1]["annotations"]
    assert layer["org.predictiondb.run"] == RUN.isoformat()
    assert fake.manifest("2026-12-15-00z")["annotations"]["org.predictiondb.attribution"]

    # Tag ist inzwischen da (paralleler Lauf): nicht überschreiben
    puts = fake.manifest_puts()
    again = pub(RUN + timedelta(hours=19))
    assert again.publish_run(RUN).status == "exists"
    assert fake.manifest_puts() == puts


def test_hourly_fields_need_all_steps() -> None:
    """@relation(SWR-WXX-090, scope=function)"""
    fake = FakeRegistry(repository="owner/data/icon-eu-silver")
    source = FakeSource([RUN], gaps={"U_10M": {100}, "T_2M": {100}})
    res = publisher(fake, source, RUN + timedelta(hours=4)).publish()
    assert res[0].status == "pending" and res[0].missing == {"U_10M": [100]}


def test_dwd_retries_connect_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ein kurzer Ausfall beim DWD bricht die Verzeichnisliste nicht ab.

    @relation(SWR-WXX-090, scope=function)
    """
    waits: list[float] = []
    monkeypatch.setattr("wx_exchange.icon_eu.time.sleep", waits.append)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls <= 3:
            raise httpx.ConnectTimeout("timed out", request=request)
        return httpx.Response(200, text='<a href="2026-12-15T00%3A00/">x</a>')

    src = icon_eu.DwdSource(httpx.Client(transport=httpx.MockTransport(handler)))
    assert src.runs() == [RUN]
    assert waits == list(icon_eu.RETRY_WAITS[:3])
