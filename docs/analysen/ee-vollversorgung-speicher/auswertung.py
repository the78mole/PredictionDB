"""Erneuerbaren-Zubau für eine Vollversorgung mit einer Woche Batteriespeicher.

Einmalige Auswertung vom 30.11.2026, Auftrag und Parameter in ``job.yaml`` (docs/ARCHITEKTUR.md
7.9), Laufprotokoll in ``tabellen/lauf.json``.

Gesucht ist der kleinste Faktor f, mit dem die stündliche Wind- und PV-Erzeugung 2025 skaliert
werden muss, damit zusammen mit den übrigen Erneuerbaren (Biomasse, Wasser, Geothermie, Ist-Profil)
und einem Batteriespeicher von 168 h mittlerer Last in keiner Stunde des Jahres Last ungedeckt
bleibt. Der Ladestand am Jahresende muss den am Jahresanfang erreichen (zyklisch).

- Teil 1: Deutschland allein, ohne Austausch. Bei unbegrenzter Speicherleistung und einem
  einzigen Speicher ist "laden, was übrig ist, entladen, was fehlt" optimal; f folgt per
  Bisektion.
- Teil 2: Deutschland und zehn Nachbarländer mit demselben Faktor. Kupferplatte (ein Knoten)
  wie Teil 1, Netz mit Kuppelleistungen und flexibles Speicherwasser als lineares Programm.

Aufruf aus dem Repository-Wurzelverzeichnis::

    uv run --no-project python -I docs/analysen/ee-vollversorgung-speicher/abruf.py --cache /tmp/eev
    uv run --no-project --with pandas --with numpy --with scipy --with highspy \\
        --with matplotlib --with pyyaml \\
        python docs/analysen/ee-vollversorgung-speicher/auswertung.py --cache /tmp/eev
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import highspy  # type: ignore[import-not-found,import-untyped,unused-ignore]
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from scipy import sparse

HIER = Path(__file__).resolve().parent
TZ = "Europe/Berlin"
JOB_PFAD = HIER / "job.yaml"
JOB: dict[str, Any] = yaml.safe_load(JOB_PFAD.read_text())
_M = JOB["method"]
_I = JOB["inputs"]["energy_charts"]
LAENDER: list[str] = list(_I["laender"])
JAHR = int(_I["jahr"])
WETTERJAHRE: list[int] = [int(j) for j in _I["wetterjahre_de"]]
JAHR_START = pd.Timestamp(f"{JAHR}-01-01", tz=TZ).tz_convert("UTC")
JAHR_ENDE = pd.Timestamp(f"{JAHR + 1}-01-01", tz=TZ).tz_convert("UTC")
VARIABEL: list[str] = list(_M["variabel"])
FEST: list[str] = list(_M["fest_erneuerbar"])
DAUER_H = float(_M["speicher"]["dauer_h"])
ETA = float(_M["speicher"]["wirkungsgrad"])
ETAS = [float(x) for x in _M["sensitivitaet"]["wirkungsgrad"]]
DAUERN: list[float] = [
    math.inf if x == "unbegrenzt" else float(x) for x in _M["sensitivitaet"]["dauer_h"]
]
WIND_FAKTOREN = [float(x) for x in _M["sensitivitaet"]["mix"]["wind_faktor"]]
NAME = {
    "de": "Deutschland", "at": "Österreich", "be": "Belgien", "ch": "Schweiz",
    "cz": "Tschechien", "dk": "Dänemark", "fr": "Frankreich", "nl": "Niederlande",
    "no": "Norwegen", "pl": "Polen", "se": "Schweden",
}  # fmt: skip
#: Länderbezeichnungen in /cbet
CBET = {
    "Austria": "at", "Belgium": "be", "Switzerland": "ch", "Czech Republic": "cz",
    "Denmark": "dk", "France": "fr", "Germany": "de", "Netherlands": "nl", "Norway": "no",
    "Poland": "pl", "Sweden": "se",
}  # fmt: skip
FARBE = {
    "de": "#1f5fa8",
    "region": "#c2502d",
    "grau": "#888888",
    "pv": "#e0a800",
    "wind": "#3a8f5c",
}
BLAU = FARBE["de"]
#: Teil 2 als LP: (Name, mit Kuppelleistung, Speicherwasser flexibel, Kernkraft Nachbarn, je Land)
TEIL2_LP = [
    ("gemeinsam_kupferplatte_wasser_flexibel", False, True, False, False),
    ("gemeinsam_kuppelleistung_wasser_flexibel", True, True, False, False),
    ("je_land_kupferplatte_wasser_flexibel", False, True, False, True),
    ("je_land_kuppelleistung", True, False, False, True),
    ("je_land_kuppelleistung_wasser_flexibel", True, True, False, True),
    ("je_land_kuppelleistung_wasser_flexibel_kernkraft", True, True, True, True),
]
HAUPT = "je_land_kuppelleistung_wasser_flexibel"
ROT = FARBE["region"]

FEHLEND: dict[str, int] = {}


# --------------------------------------------------------------------------- Daten


def lade_public_power(cache: Path, land: str, jahr: int) -> pd.DataFrame:
    """Stundenmittel in GW, Ortsjahr ``jahr``; Lücken linear in der Zeit gefüllt (gezählt)."""
    d = json.loads((cache / "ec" / f"public_power_{land}_{jahr}.json").read_text())
    idx = pd.to_datetime(np.asarray(d["unix_seconds"], dtype="int64"), unit="s", utc=True)
    df = pd.DataFrame(
        {p["name"]: np.asarray([np.nan if v is None else v for v in p["data"]], dtype=float)
         for p in d["production_types"]},
        index=idx,
    )  # fmt: skip
    df = df[~df.index.duplicated()].sort_index() / 1000.0  # MW -> GW
    start = pd.Timestamp(f"{jahr}-01-01", tz=TZ).tz_convert("UTC")
    ende = pd.Timestamp(f"{jahr + 1}-01-01", tz=TZ).tz_convert("UTC")
    std = df.resample("1h").mean()
    voll = pd.date_range(start, ende, freq="1h", inclusive="left")
    std = std.reindex(voll)
    for spalte in ["Load", *VARIABEL, *FEST, "Nuclear"]:
        if spalte in std:
            n = int(std[spalte].isna().sum())
            if n:
                FEHLEND[f"{land}_{jahr}_{spalte}"] = n
            # nur kurze Lücken füllen (bis 6 h), längere bleiben leer und zählen als 0
            std[spalte] = std[spalte].interpolate(limit=6, limit_direction="both")
    return std


def spalte(df: pd.DataFrame, namen: list[str]) -> np.ndarray:
    werte = np.zeros(len(df))
    for n in namen:
        if n in df:
            werte += df[n].fillna(0.0).clip(lower=0.0).to_numpy()
    return werte


def _reihen_kapazitaet(d: dict[str, Any]) -> list[dict[str, Any]]:
    """Reihen für Wind und PV aus /installed_power; PV bevorzugt AC, sonst DC (z. B. CH)."""
    nach_name = {p["name"]: p for p in d["production_types"]}
    aus = []
    for name in VARIABEL:
        kandidaten = ["Solar AC", "Solar DC", "Solar"] if name == "Solar" else [name]
        for k in kandidaten:
            if k in nach_name and any(v is not None for v in nach_name[k]["data"]):
                aus.append({"name": name, "data": nach_name[k]["data"]})
                break
    return aus


def kapazitaet(cache: Path, land: str, jahr: int) -> dict[str, float]:
    """Mittlere installierte Leistung im Jahr (Mittel aus Ende Vorjahr und Ende Jahr), GW."""
    d = json.loads((cache / "ec" / f"installed_power_{land}.json").read_text())
    zeiten = [str(t) for t in d["time"]]
    aus: dict[str, float] = {}
    for p in _reihen_kapazitaet(d):
        name = p["name"]
        werte = []
        for j in (jahr - 1, jahr):
            if str(j) in zeiten:
                v = p["data"][zeiten.index(str(j))]
                if v is not None:
                    werte.append(float(v))
        aus[name] = float(np.mean(werte)) if werte else 0.0
    return aus


def kapazitaet_heute(cache: Path, land: str) -> dict[str, float]:
    """Letzter vorhandener Jahreswert der installierten Leistung (Stand heute), GW."""
    d = json.loads((cache / "ec" / f"installed_power_{land}.json").read_text())
    aus: dict[str, float] = {}
    for p in _reihen_kapazitaet(d):
        name = p["name"]
        werte = [float(v) for v in p["data"] if v is not None]
        aus[name] = werte[-1] if werte else 0.0
    return aus


def grenzen(cache: Path) -> pd.DataFrame:
    """Höchster stündlicher kommerzieller Austausch 2025 je Grenze und Richtung (GW)."""
    zeilen: dict[tuple[str, str], float] = {}
    for land in LAENDER:
        d = json.loads((cache / "ec" / f"cbet_{land}_{JAHR}.json").read_text())
        idx = pd.to_datetime(np.asarray(d["unix_seconds"], dtype="int64"), unit="s", utc=True)
        for c in d["countries"]:
            nach = CBET.get(c["name"])
            if nach is None:
                continue
            s = pd.Series([np.nan if v is None else v for v in c["data"]], index=idx, dtype=float)
            s = s.resample("1h").mean()
            s = s[(s.index >= JAHR_START) & (s.index < JAHR_ENDE)]
            # positiv = Import nach ``land``
            imp, exp = float(s.max()), float(-s.min())
            for (a, b), wert in (((nach, land), imp), ((land, nach), exp)):
                zeilen[(a, b)] = max(zeilen.get((a, b), 0.0), max(wert, 0.0))
    df = pd.DataFrame(
        [{"von": a, "nach": b, "kapazitaet_gw": round(v, 3)} for (a, b), v in zeilen.items()]
    )
    return df.sort_values(["von", "nach"]).reset_index(drop=True)


class Land:
    def __init__(self, cache: Path, land: str, jahr: int) -> None:
        self.land = land
        df = lade_public_power(cache, land, jahr)
        self.index = df.index
        if df["Load"].isna().any():
            raise ValueError(f"{land} {jahr}: Last hat Lücken über 6 h")
        self.last = df["Load"].clip(lower=0.0).to_numpy()
        self.solar = spalte(df, ["Solar"])
        self.wind = spalte(df, ["Wind onshore", "Wind offshore"])
        self.wind_on = spalte(df, ["Wind onshore"])
        self.wind_off = spalte(df, ["Wind offshore"])
        self.speicherwasser = spalte(df, ["Hydro water reservoir"])
        self.fest_ohne_sw = spalte(df, [n for n in FEST if n != "Hydro water reservoir"])
        self.kern = spalte(df, ["Nuclear"])
        self.kap = kapazitaet(cache, land, jahr)
        self.kap_heute = kapazitaet_heute(cache, land)

    @property
    def fest(self) -> np.ndarray:
        return np.asarray(self.fest_ohne_sw + self.speicherwasser, dtype=float)

    @property
    def variabel(self) -> np.ndarray:
        return np.asarray(self.solar + self.wind, dtype=float)


# --------------------------------------------------------------------------- Teil 1


def _durchlauf(u: list[float], s0: float, e: float, w: float) -> tuple[float, float]:
    """Ein Jahr Greedy-Speicher ab Ladestand ``s0``: (ungedeckte Energie, Ladestand am Ende)."""
    soc = s0
    defizit = 0.0
    for x in u:
        if x > 0:
            soc = min(e, soc + x * w)
        else:
            bedarf = -x / w
            if soc >= bedarf:
                soc -= bedarf
            else:
                defizit += bedarf - soc
                soc = 0.0
    return defizit, soc


def simuliere(ueberschuss: np.ndarray, e: float, eta: float, spur: bool = False) -> dict[str, Any]:
    """Greedy-Speicher, zyklisch. ``ueberschuss`` = Erzeugung - Last (GW, stündlich).

    Der Ladestand am Jahresende g(s0) steigt mit dem Startwert s0 mit Steigung 0 oder 1, also
    fällt g(s0) - s0. Ein zyklischer Betrieb ohne Defizit gibt es genau dann, wenn beim
    kleinsten Startwert ohne Defizit (s_min) das Jahr mindestens mit s_min endet.
    """
    w = math.sqrt(eta)
    u = ueberschuss.tolist()
    if math.isinf(e):
        laden = sum(x for x in u if x > 0) * w
        entladen = -sum(x for x in u if x < 0) / w
        return {"defizit": max(entladen - laden, 0.0)}
    defizit, ende = _durchlauf(u, e, e, w)
    start = e
    if defizit <= 1e-6 and ende < e - 1e-6:
        lo, hi = 0.0, e
        while hi - lo > 1e-5 * e:
            mid = 0.5 * (lo + hi)
            if _durchlauf(u, mid, e, w)[0] <= 1e-6:
                hi = mid
            else:
                lo = mid
        start = hi
        _, ende = _durchlauf(u, start, e, w)
        # Jahresende unter dem Start: zyklisch nicht haltbar, Fehlbetrag als Defizit zählen
        defizit = max(start - ende - 2e-5 * e, 0.0)
        if spur and defizit == 0.0 and ende > start:
            # für Verlauf und Kennzahlen den zyklischen Startwert (Ende = Start) suchen
            lo, hi = start, e
            while hi - lo > 1e-5 * e:
                mid = 0.5 * (lo + hi)
                if _durchlauf(u, mid, e, w)[1] >= mid:
                    lo = mid
                else:
                    hi = mid
            start = lo
    aus: dict[str, Any] = {"defizit": defizit, "soc_start": start}
    if spur:
        soc = start
        socs, lade, entl, abr = [], [], [], []
        for x in u:
            if x > 0:
                neu = min(e, soc + x * w)
                lade.append((neu - soc) / w)
                abr.append(x - (neu - soc) / w)
                entl.append(0.0)
            else:
                bedarf = -x / w
                neu = max(soc - bedarf, 0.0)
                entl.append((soc - neu) * w)
                lade.append(0.0)
                abr.append(0.0)
            soc = neu
            socs.append(soc)
        aus |= {
            "soc": np.asarray(socs),
            "laden": np.asarray(lade),
            "entladen": np.asarray(entl),
            "abregelung": np.asarray(abr),
        }
    return aus


def kleinster_faktor(
    var: np.ndarray, fest: np.ndarray, last: np.ndarray, e: float, eta: float,
    hoch: float = 200.0,
) -> float:  # fmt: skip
    """Kleinstes f mit Defizit 0 (Bisektion auf 0,1 % genau)."""

    def ok(f: float) -> bool:
        return bool(simuliere(f * var + fest - last, e, eta)["defizit"] < 1e-6)

    if not ok(hoch):
        return math.inf
    lo, hi = 0.0, hoch
    while hi - lo > 1e-3 * hi:
        mid = 0.5 * (lo + hi)
        lo, hi = (lo, mid) if ok(mid) else (mid, hi)
    return hi


def kennzahlen(
    var: np.ndarray, fest: np.ndarray, last: np.ndarray, e: float, eta: float, f: float,
    kap: float, kap_heute: float,
) -> dict[str, Any]:  # fmt: skip
    s = simuliere(f * var + fest - last, e, eta, spur=True)
    erz_var = float((f * var).sum())
    return {
        "faktor": round(f, 3),
        "wind_pv_gw_installiert": round(f * kap, 1),
        "faktor_auf_park_heute": round(f * kap / kap_heute, 3),
        "wind_pv_twh": round(erz_var / 1000, 1),
        "last_twh": round(float(last.sum()) / 1000, 1),
        "speicher_twh": round(e / 1000, 2),
        "abregelung_twh": round(float(s["abregelung"].sum()) / 1000, 1),
        "abregelung_anteil_wind_pv": round(float(s["abregelung"].sum()) / erz_var, 3),
        "verluste_twh": round(float(s["laden"].sum() - s["entladen"].sum()) / 1000, 1),
        "ueberschuss_twh": round(
            float(s["abregelung"].sum() + s["laden"].sum() - s["entladen"].sum()) / 1000, 1
        ),
        "ueberschuss_anteil_wind_pv": round(
            float(s["abregelung"].sum() + s["laden"].sum() - s["entladen"].sum()) / erz_var, 3
        ),
        "lade_gw_max": round(float(s["laden"].max()), 1),
        "entlade_gw_max": round(float(s["entladen"].max()), 1),
        "vollzyklen": round(float(s["entladen"].sum()) / e, 1),
        "ladestand_min_anteil": round(float(s["soc"].min()) / e, 3),
    }


# --------------------------------------------------------------------------- Teil 2 (LP)


def lp_netz(
    laender: list[Land], kanten: pd.DataFrame | None, eta: float, dauer_h: float,
    wasser_flexibel: bool, kern: bool, je_land: bool = False,
) -> dict[str, Any]:  # fmt: skip
    """Lineares Programm über ein Jahr, stündlich, zyklischer Speicher.

    ``kanten`` None = ein Knoten (Kupferplatte), sonst ein Knoten je Land mit Grenzleistungen.
    ``je_land`` False: ein gemeinsamer Faktor f für Wind + PV aller Länder, Ziel min f.
    ``je_land`` True: ein Faktor je Land (mindestens 1), jedes Land erzeugt im Jahr mindestens
    seinen eigenen Verbrauch (bilanzielle Selbstversorgung), Ziel min Wind- + PV-Energie gesamt.
    """
    T = len(laender[0].last)
    nf = len(laender) if je_land else 1
    fi = {x.land: (i if je_land else 0) for i, x in enumerate(laender)}

    def kn(x: Land) -> dict[str, Any]:
        return {"vars": [(fi[x.land], x.variabel)], "fest_ohne_sw": x.fest_ohne_sw,
                "sw": x.speicherwasser, "kern": x.kern if x.land != "de" else 0 * x.kern,
                "last": x.last, "name": x.land}  # fmt: skip

    knoten: list[dict[str, Any]]
    if kanten is None:
        einzeln = [kn(x) for x in laender]
        knoten = [{
            "name": "region",
            "vars": [v for k in einzeln for v in k["vars"]],
            "fest_ohne_sw": sum(k["fest_ohne_sw"] for k in einzeln),
            "sw": sum(k["sw"] for k in einzeln),
            "kern": sum(k["kern"] for k in einzeln),
            "last": sum(k["last"] for k in einzeln),
        }]  # fmt: skip
    else:
        knoten = [kn(x) for x in laender]
    w = math.sqrt(eta)
    monat = laender[0].index.tz_convert(TZ).month.to_numpy()
    # Variablen: f (nf) | je Knoten ch, dis, soc, [h] | je gerichteter Kante x
    off: dict[tuple[str, int], int] = {}
    n = nf
    for k, kd in enumerate(knoten):
        for art in ("ch", "dis", "soc"):
            off[(art, k)] = n
            n += T
        if wasser_flexibel and float(np.max(kd["sw"])) > 0.01:
            off[("h", k)] = n
            n += T
    kl: list[tuple[int, int, float]] = []
    if kanten is not None:
        pos = {kd["name"]: i for i, kd in enumerate(knoten)}
        for j, r in enumerate(kanten.itertuples()):
            off[("x", j)] = n
            n += T
            kl.append((pos[str(r.von)], pos[str(r.nach)], float(r.kapazitaet_gw)))
    lb = np.zeros(n)
    ub = np.full(n, np.inf)
    if je_land:
        lb[:nf] = 1.0
    rows: list[np.ndarray] = []
    cols: list[np.ndarray] = []
    vals: list[np.ndarray] = []
    rlo: list[np.ndarray] = []
    rhi: list[np.ndarray] = []
    r = 0
    t = np.arange(T)
    bilanz: list[tuple[int, int]] = []  # (erste Zeile, Anzahl) der Bilanzzeilen je Knoten
    for k, kd in enumerate(knoten):
        e = dauer_h * float(np.mean(kd["last"]))
        fest = kd["fest_ohne_sw"] + (kd["kern"] if kern else 0)
        if ("h", k) not in off:
            fest = fest + kd["sw"]
        # Bilanz: sum f_i var_i + h + dis - ch + zufluss - abfluss >= last - fest
        z = r + t
        for i, prof in kd["vars"]:
            rows.append(z)
            cols.append(np.full(T, i))
            vals.append(np.asarray(prof, dtype=float))
        rows += [z, z]
        cols += [off[("dis", k)] + t, off[("ch", k)] + t]
        vals += [np.ones(T), -np.ones(T)]
        if ("h", k) in off:
            rows.append(z)
            cols.append(off[("h", k)] + t)
            vals.append(np.ones(T))
        for j, (a, b, _) in enumerate(kl):
            if b == k:
                rows.append(z)
                cols.append(off[("x", j)] + t)
                vals.append(np.ones(T))
            if a == k:
                rows.append(z)
                cols.append(off[("x", j)] + t)
                vals.append(-np.ones(T))
        bilanz.append((r, T))
        rlo.append(kd["last"] - fest)
        rhi.append(np.full(T, np.inf))
        r += T
        # Speicher: soc_t - soc_{t-1} - w ch_t + dis_t / w = 0, zyklisch
        z = r + t
        rows += [z, z, z, z]
        cols += [off[("soc", k)] + t, off[("soc", k)] + (t - 1) % T,
                 off[("ch", k)] + t, off[("dis", k)] + t]  # fmt: skip
        vals += [np.ones(T), -np.ones(T), np.full(T, -w), np.full(T, 1 / w)]
        rlo.append(np.zeros(T))
        rhi.append(np.zeros(T))
        r += T
        ub[off[("soc", k)] : off[("soc", k)] + T] = e
        if ("h", k) in off:
            ub[off[("h", k)] : off[("h", k)] + T] = float(np.max(kd["sw"]))
            for m in range(1, 13):
                maske = monat == m
                rows.append(np.full(int(maske.sum()), r))
                cols.append(off[("h", k)] + t[maske])
                vals.append(np.ones(int(maske.sum())))
                # Monatsenergie wie 2025 muss erzeugt werden (zählt so auch in der Jahresbilanz)
                monatsenergie = float(kd["sw"][maske].sum())
                rlo.append(np.array([monatsenergie]))
                rhi.append(np.array([monatsenergie]))
                r += 1
    if je_land:  # bilanzielle Selbstversorgung je Land
        for x in laender:
            fest_j = float((x.fest + (x.kern if kern and x.land != "de" else 0)).sum())
            rows.append(np.array([r]))
            cols.append(np.array([fi[x.land]]))
            vals.append(np.array([float(x.variabel.sum())]))
            rlo.append(np.array([float(x.last.sum()) - fest_j]))
            rhi.append(np.array([np.inf]))
            r += 1
    for j, (_, _, cap) in enumerate(kl):
        ub[off[("x", j)] : off[("x", j)] + T] = cap
    a = sparse.csc_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(r, n)
    )
    c = np.zeros(n)
    if je_land:
        c[:nf] = [float(x.variabel.sum()) / 1000 for x in laender]  # TWh
    else:
        c[0] = 1.0
    t0 = time.time()
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("solver", "ipm")
    h.setOptionValue("run_crossover", "off")
    h.setOptionValue("threads", 1)
    lp = highspy.HighsLp()
    lp.num_col_ = n
    lp.num_row_ = r
    lp.col_cost_ = c
    lp.col_lower_ = lb
    lp.col_upper_ = ub
    lp.row_lower_ = np.concatenate(rlo)
    lp.row_upper_ = np.concatenate(rhi)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = a.indptr
    lp.a_matrix_.index_ = a.indices
    lp.a_matrix_.value_ = a.data
    lp.a_matrix_.num_col_ = n
    lp.a_matrix_.num_row_ = r
    h.passModel(lp)
    h.run()
    status = h.modelStatusToString(h.getModelStatus())
    if status != "Optimal":
        raise RuntimeError(f"HiGHS: {status} (je_land={je_land}, kanten={kanten is not None})")
    loesung = h.getSolution()
    xv = np.asarray(loesung.col_value)
    zeilen_wert = np.asarray(loesung.row_value)
    untergrenze = np.concatenate(rlo)
    # Überschuss in den Bilanzzeilen = nicht nutzbare Erzeugung (Abregelung)
    abregelung = sum(
        float(np.clip(zeilen_wert[a : a + m] - untergrenze[a : a + m], 0, None).sum())
        for a, m in bilanz
    )
    aus: dict[str, Any] = {
        "faktor": float(xv[0]),
        "faktoren": {x.land: float(xv[fi[x.land]]) for x in laender},
        "status": status,
        "sekunden": round(time.time() - t0, 1),
        "variablen": n,
        "nebenbedingungen": r,
        "abregelung_twh": abregelung / 1000,
    }
    lade = sum(xv[off[("ch", k)] : off[("ch", k)] + T] for k in range(len(knoten)))
    entl = sum(xv[off[("dis", k)] : off[("dis", k)] + T] for k in range(len(knoten)))
    aus["lade_gw_max"] = float(np.max(lade))
    aus["entlade_gw_max"] = float(np.max(entl))
    aus["laden_twh"] = float(np.sum(lade)) / 1000
    aus["entladen_twh"] = float(np.sum(entl)) / 1000
    aus["wind_pv_twh"] = (
        sum(aus["faktoren"][x.land] * float(x.variabel.sum()) for x in laender) / 1000
    )
    if kl:
        aus["fluss"] = {j: xv[off[("x", j)] : off[("x", j)] + T] for j in range(len(kl))}
    aus["soc"] = sum(xv[off[("soc", k)] : off[("soc", k)] + T] for k in range(len(knoten)))
    return aus


# --------------------------------------------------------------------------- Teil 3

#: Farben angelehnt an Energy-Charts
EC_FARBE = {
    "Laufwasser": "#3a4ad1",
    "Biomasse": "#3daf6a",
    "Geothermie": "#5a4c9c",
    "Speicherwasser": "#a9c4f5",
    "Wind Offshore": "#9fb59a",
    "Wind Onshore": "#d3e3cf",
    "Solar": "#ffd88a",
    "Batterie entladen": "#3f9fd8",
    "Batterie laden": "#9fd0ee",
    "Abregelung": "#e9e9e9",
}
EC_QUELLE = {
    "Laufwasser": "Hydro Run-of-River",
    "Biomasse": "Biomass",
    "Geothermie": "Geothermal",
    "Speicherwasser": "Hydro water reservoir",
    "Wind Offshore": "Wind offshore",
    "Wind Onshore": "Wind onshore",
    "Solar": "Solar",
}


def lade_okt_nov(cache: Path) -> pd.DataFrame:
    """Viertelstundenwerte DE in GW, 1.10. bis 30.11.2026 Ortszeit, Lücken linear gefüllt."""
    t3 = _M["teil3"]
    d = json.loads((cache / "ec" / f"{t3['datei']}.json").read_text())
    idx = pd.to_datetime(np.asarray(d["unix_seconds"], dtype="int64"), unit="s", utc=True)
    df = pd.DataFrame(
        {p["name"]: np.asarray([np.nan if v is None else v for v in p["data"]], dtype=float)
         for p in d["production_types"]},
        index=idx,
    )  # fmt: skip
    df = df[~df.index.duplicated()].sort_index() / 1000.0
    start = pd.Timestamp(str(t3["von"]), tz=TZ).tz_convert("UTC")
    ende = pd.Timestamp(str(t3["bis_exklusiv"]), tz=TZ).tz_convert("UTC")
    voll = pd.date_range(start, ende, freq="15min", inclusive="left")
    df = df.reindex(voll)
    for sp in ["Load", *EC_QUELLE.values()]:
        if sp in df:
            n = int(df[sp].isna().sum())
            if n:
                FEHLEND[f"de_2026_okt_nov_{sp}"] = n
            df[sp] = df[sp].interpolate(limit=24, limit_direction="both").clip(lower=0.0)
        else:
            df[sp] = 0.0
    return df


def speicher_fahrplan(
    ueberschuss: np.ndarray, e: float, eta: float, dt_h: float, start: float
) -> dict[str, np.ndarray]:
    """Greedy-Speicher in Schritten von ``dt_h`` Stunden, Leistung unbegrenzt (GW, GWh)."""
    w = math.sqrt(eta)
    soc = start
    n = len(ueberschuss)
    socs, lade, entl, abr, fehl = (np.zeros(n) for _ in range(5))
    for i, x in enumerate(ueberschuss.tolist()):
        if x > 0:
            neu = min(e, soc + x * w * dt_h)
            lade[i] = (neu - soc) / w / dt_h
            abr[i] = x - lade[i]
        else:
            bedarf = -x / w * dt_h
            neu = max(soc - bedarf, 0.0)
            entl[i] = (soc - neu) * w / dt_h
            fehl[i] = -x - entl[i]
        soc = neu
        socs[i] = soc
    return {"soc": socs, "laden": lade, "entladen": entl, "abregelung": abr, "fehlt": fehl}


def ec_diagramm(
    df: pd.DataFrame, plan: dict[str, np.ndarray], e: float, titel: str, unter: str, pfad: Path,
    tick_tage: int, gas_e: float = 0.0,
) -> None:  # fmt: skip
    """Gestapelte Erzeugung, Batterie, Last und Füllstand im Stil von Energy-Charts."""
    x = df.index.tz_convert(TZ).tz_localize(None)
    fig, (ax, ax2) = plt.subplots(
        2, 1, figsize=(13, 7.6), sharex=True, gridspec_kw={"height_ratios": [3, 1.1]}
    )
    for a in (ax, ax2):
        a.set_facecolor("white")
        a.grid(axis="y", color="#e5e5e5", lw=0.8)
        a.grid(axis="x", visible=False)
        for r in ("top", "right", "left"):
            a.spines[r].set_visible(False)
        a.tick_params(axis="y", length=0, labelsize=9, colors="#444444")
        a.tick_params(axis="x", labelsize=9, colors="#444444")
    # Erzeugung, die die Last deckt oder den Speicher lädt, unten; Abregelung als Rest darüber
    reihen = [(k, df[k].to_numpy()) for k in EC_QUELLE if float(df[k].abs().sum()) > 0]
    unten = np.zeros(len(df))
    for k, v in reihen:
        ax.fill_between(x, unten, unten + v, color=EC_FARBE[k], lw=0, label=k, step=None)
        unten = unten + v
    ax.fill_between(x, unten, unten + plan["entladen"], color=EC_FARBE["Batterie entladen"],
                    lw=0, label="Batterie entladen")  # fmt: skip
    ax.fill_between(x, 0, -plan["laden"], color=EC_FARBE["Batterie laden"], lw=0,
                    label="Batterie laden")  # fmt: skip
    if plan["fehlt"].max() > 0.01:
        ax.fill_between(x, unten + plan["entladen"], unten + plan["entladen"] + plan["fehlt"],
                        color="#d62728", lw=0, label="ungedeckt")  # fmt: skip
    ax.plot(x, df["last"].to_numpy(), color="#222222", lw=1.3, label="Last")
    ax.axhline(0, color="#999999", lw=0.8)
    ax.set_ylabel("Leistung (GW)", fontsize=10, color="#444444")
    ax.set_title(titel, fontsize=15, color="#333333", pad=24)
    ax.text(0.5, 1.01, unter, transform=ax.transAxes, ha="center", va="bottom", fontsize=10,
            color="#555555")  # fmt: skip
    ax2.fill_between(x, 0, 100 * plan["soc"] / e, color="#3f9fd8", alpha=0.35, lw=0)
    ax2.plot(x, 100 * plan["soc"] / e, color="#1f6fa8", lw=1.3, label="Batterie")
    if gas_e > 0 and "gas_soc" in plan:
        ax2.plot(x, 100 * plan["gas_soc"] / gas_e, color="#2e8b57", lw=1.3,
                 label=f"Biogasspeicher (100 % = {gas_e:.0f} GWh)")  # fmt: skip
        ax2.legend(loc="lower right", fontsize=8, frameon=False)
    ax2.set_ylim(0, 105)
    ax2.set_yticks([0, 25, 50, 75, 100])
    ax2.set_ylabel(f"Füllstand (%)\n100 % = {e / 1000:.1f} TWh", fontsize=10, color="#444444")
    sek = ax2.secondary_yaxis("right", functions=(lambda p: p * e / 100_000,
                                                  lambda t: t * 100_000 / e))  # fmt: skip
    sek.set_ylabel("TWh", fontsize=10, color="#444444")
    sek.tick_params(labelsize=9, colors="#444444", length=0)
    sek.spines["right"].set_visible(False)
    tage = pd.date_range(x[0].normalize(), x[-1], freq=f"{tick_tage}D")
    ax2.set_xticks(tage, [t.strftime("%d.%m.%Y") for t in tage])
    ax2.set_xlabel("Datum (Ortszeit)", fontsize=10, color="#444444")
    ax2.set_xlim(x[0], x[-1])
    hand, lab = ax.get_legend_handles_labels()
    fig.legend(hand, lab, loc="lower center", ncol=6, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(pfad, dpi=150)
    plt.close(fig)


def teil3(cache: Path, de: Land, f: float, tab: Path, gra: Path) -> dict[str, Any]:
    """Park aus Teil 1 mit dem Wetter und der Last von Oktober und November 2026."""
    t3 = _M["teil3"]
    df = lade_okt_nov(cache)
    dt_h = 0.25
    # Gleicher Anlagenpark wie in Teil 1 (f x Leistung 2025 je Technik). Die Erzeugung 2026
    # stammt vom Park heute, also je Technik mit f x Leistung 2025 / Leistung heute skalieren.
    sk = {
        "Solar": f * de.kap["Solar"] / de.kap_heute["Solar"],
        "Wind onshore": f * de.kap["Wind onshore"] / de.kap_heute["Wind onshore"],
        "Wind offshore": f * de.kap["Wind offshore"] / de.kap_heute["Wind offshore"],
    }
    roh = df.copy()
    for k, v in sk.items():
        df[k] = df[k] * v
    out = pd.DataFrame(index=df.index)
    for name, quelle in EC_QUELLE.items():
        out[name] = df[quelle]
    out["last"] = df["Load"]
    ee = out[list(EC_QUELLE)].sum(axis=1).to_numpy()
    e = DAUER_H * float(de.last.mean())  # wie Teil 1: 1 Woche mittlere Last 2025
    start = float(t3["ladestand_start"]) * e
    plan = speicher_fahrplan(ee - out["last"].to_numpy(), e, ETA, dt_h, start)
    i_min = int(np.argmin(plan["soc"]))
    ortszeit = out.index.tz_convert(TZ)
    zus = {
        "von": str(ortszeit[0]), "bis": str(ortszeit[-1] + pd.Timedelta("15min")),
        "viertelstunden": len(out),
        "faktor_park": round(f, 3),
        "skalierung_solar": round(sk["Solar"], 3),
        "skalierung_wind_onshore": round(sk["Wind onshore"], 3),
        "skalierung_wind_offshore": round(sk["Wind offshore"], 3),
        "wind_pv_gw_installiert": round(
            f * (de.kap["Solar"] + de.kap["Wind onshore"] + de.kap["Wind offshore"]), 1),
        "last_twh": round(float(out["last"].sum()) * dt_h / 1000, 2),
        "ee_ist_twh": round(float(roh[list(EC_QUELLE.values())].sum().sum()) * dt_h / 1000, 2),
        "ee_szenario_twh": round(float(ee.sum()) * dt_h / 1000, 2),
        "speicher_twh": round(e / 1000, 2),
        "wirkungsgrad": ETA,
        "ladestand_start_anteil": float(t3["ladestand_start"]),
        "ladestand_ende_anteil": round(float(plan["soc"][-1]) / e, 3),
        "ladestand_min_anteil": round(float(plan["soc"][i_min]) / e, 3),
        "ladestand_min_zeit": str(ortszeit[i_min]),
        "lade_gw_max": round(float(plan["laden"].max()), 1),
        "entlade_gw_max": round(float(plan["entladen"].max()), 1),
        "laden_twh": round(float(plan["laden"].sum()) * dt_h / 1000, 2),
        "entladen_twh": round(float(plan["entladen"].sum()) * dt_h / 1000, 2),
        "abregelung_twh": round(float(plan["abregelung"].sum()) * dt_h / 1000, 2),
        "ungedeckt_twh": round(float(plan["fehlt"].sum()) * dt_h / 1000, 3),
        "ungedeckt_viertelstunden": int((plan["fehlt"] > 1e-6).sum()),
        "last_gw_max": round(float(out["last"].max()), 1),
    }  # fmt: skip
    # Was hätte für diese zwei Monate gereicht (Start voll)? Faktor bzw. Speichergröße
    var26 = (df["Solar"] + df["Wind onshore"] + df["Wind offshore"]).to_numpy()
    rest26 = ee - var26
    last26 = out["last"].to_numpy()

    def fehlt(fx: float, ex: float) -> float:
        u = fx / f * var26 + rest26 - last26
        return float(speicher_fahrplan(u, ex, ETA, dt_h, ex)["fehlt"].sum())

    lo, hi = f, 4 * f
    while hi - lo > 1e-3 * hi:
        mid = 0.5 * (lo + hi)
        lo, hi = (lo, mid) if fehlt(mid, e) < 1e-6 else (mid, hi)
    zus["faktor_noetig_okt_nov"] = round(hi, 3)
    lo, hi = e, 4 * e
    while hi - lo > 1e-3 * hi:
        mid = 0.5 * (lo + hi)
        lo, hi = (lo, mid) if fehlt(f, mid) < 1e-6 else (mid, hi)
    zus["speicher_noetig_twh_bei_faktor"] = round(hi / 1000, 2)
    zus["ungedeckt_gw_max"] = round(float(plan["fehlt"].max()), 1)
    pd.DataFrame([zus]).T.rename(columns={0: "wert"}).rename_axis("kennzahl").to_csv(
        tab / "teil3_zusammenfassung.csv"
    )
    # Tageswerte
    tag = pd.DataFrame(
        {"last_gwh": out["last"] * dt_h, "ee_gwh": ee * dt_h,
         "laden_gwh": plan["laden"] * dt_h, "entladen_gwh": plan["entladen"] * dt_h,
         "abregelung_gwh": plan["abregelung"] * dt_h, "ungedeckt_gwh": plan["fehlt"] * dt_h},
        index=ortszeit,
    ).resample("D").sum().round(1)  # fmt: skip
    tag["ladestand_ende_anteil"] = (
        pd.Series(plan["soc"] / e, index=ortszeit).resample("D").last().round(3)
    )
    tag["entlade_gw_max"] = pd.Series(plan["entladen"], index=ortszeit).resample("D").max().round(1)
    tag.index = tag.index.strftime("%Y-%m-%d")
    tag.index.name = "tag"
    tag.to_csv(tab / "teil3_tage.csv")
    # Wochen mit der geringsten EE-Erzeugung (7 Tage ab Mitternacht, nicht überlappend)
    ee_tag = tag["ee_gwh"]
    roll = ee_tag.rolling(7).sum().shift(-6).dropna()
    wochen: list[tuple[str, float]] = []
    for t0, wert in roll.sort_values().items():
        d0 = pd.Timestamp(str(t0))
        if all(abs((d0 - pd.Timestamp(w)).days) >= 7 for w, _ in wochen):
            wochen.append((str(t0), float(wert)))
        if len(wochen) == int(t3["detailwochen"]):
            break
    wz = []
    ec_diagramm(
        out, plan, e,
        "Nettostromerzeugung Deutschland Oktober und November 2026, Szenario 100 % erneuerbar",
        f"Wetter und Last 2026, Wind und PV {zus['wind_pv_gw_installiert']:.0f} GW "
        f"(Faktor {f:.2f} aus Teil 1), Batterie {e / 1000:.1f} TWh, Wirkungsgrad {ETA:.0%}",
        gra / "teil3_okt_nov.png", 7,
    )  # fmt: skip
    for nr, (t0, wert) in enumerate(wochen, start=1):
        a = pd.Timestamp(t0, tz=TZ)
        b = a + pd.Timedelta(days=7)
        m = (ortszeit >= a) & (ortszeit < b)
        sub = {k: v[m] for k, v in plan.items()}
        i0 = int(np.argmax(m))  # Ladestand vor der ersten Viertelstunde der Woche
        soc_vorher = float(plan["soc"][i0 - 1]) if i0 > 0 else start
        wz.append({
            "nr": nr, "von": a.strftime("%Y-%m-%d"),
            "bis": (b - pd.Timedelta("1D")).strftime("%Y-%m-%d"),
            "ee_szenario_twh": round(wert / 1000, 2),
            "ee_ist_twh": round(
                float(roh.loc[m, list(EC_QUELLE.values())].sum().sum()) * dt_h / 1000, 2),
            "last_twh": round(float(out.loc[m, "last"].sum()) * dt_h / 1000, 2),
            "deckung_ee_anteil": round(wert / (float(out.loc[m, "last"].sum()) * dt_h), 3),
            "ladestand_anfang_anteil": round(soc_vorher / e, 3),
            "ladestand_ende_anteil": round(float(sub["soc"][-1]) / e, 3),
            "ladestand_min_anteil": round(float(sub["soc"].min()) / e, 3),
            "entladen_twh": round(float(sub["entladen"].sum()) * dt_h / 1000, 2),
            "entlade_gw_max": round(float(sub["entladen"].max()), 1),
            "lade_gw_max": round(float(sub["laden"].max()), 1),
            "ungedeckt_twh": round(float(sub["fehlt"].sum()) * dt_h / 1000, 3),
        })  # fmt: skip
        ec_diagramm(
            out.loc[m], sub, e,
            f"Woche mit wenig Wind und Sonne: {a:%d.%m.} bis {(b - pd.Timedelta('1D')):%d.%m.%Y}",
            f"Szenario 100 % erneuerbar, Wind und PV {zus['wind_pv_gw_installiert']:.0f} GW, "
            f"Batterie {e / 1000:.1f} TWh, Wirkungsgrad {ETA:.0%}",
            gra / f"teil3_woche_{nr}.png", 1,
        )  # fmt: skip
    pd.DataFrame(wz).to_csv(tab / "teil3_detailwochen.csv", index=False)
    print(json.dumps(zus, indent=1, ensure_ascii=False), pd.DataFrame(wz).to_string())
    return {"zusammenfassung": zus, "wochen": wz}


# --------------------------------------------------------------------------- Teil 4


def lp_biogas(
    var: np.ndarray, fest: np.ndarray, last: np.ndarray, zufluss: float, e: float, eta: float,
    p_gas: float, g_gas: float, dt: float, f_fest: float | None = None,
    start: tuple[float, float] | None = None,
) -> dict[str, Any]:  # fmt: skip
    """Ein Knoten mit Batterie und flexiblem Biogas (konstanter Gaszufluss, Gasspeicher).

    ``f_fest`` None: kleinstes f, Speicher zyklisch. Sonst f fest, Startfüllstände ``start``
    (Batterie, Gas in GWh), Ziel kleinste ungedeckte Energie. Kleine Kosten auf Laden,
    Bei festem f machen kleine Kosten den Fahrplan eindeutig (siehe unten).
    """
    T = len(last)
    w = math.sqrt(eta)
    o_ch, o_dis, o_soc, o_g, o_gs, o_u, o_r = (1 + k * T for k in range(7))
    n = 1 + 7 * T
    lb = np.zeros(n)
    ub = np.full(n, np.inf)
    ub[o_soc : o_soc + T] = e
    ub[o_g : o_g + T] = p_gas
    ub[o_gs : o_gs + T] = g_gas
    if f_fest is None:
        ub[o_u : o_u + T] = 0.0
    else:
        lb[0] = ub[0] = f_fest
    t = np.arange(T)
    rows, cols, vals, rlo, rhi = [], [], [], [], []
    # Bilanz: f var + g + dis - ch + u >= last - fest
    z = t
    for c, v in ((np.zeros(T, int), var), (o_g + t, 1.0), (o_dis + t, 1.0), (o_ch + t, -1.0),
                 (o_u + t, 1.0)):  # fmt: skip
        rows.append(z)
        cols.append(c)
        vals.append(np.broadcast_to(np.asarray(v, dtype=float), (T,)).copy())
    rlo.append(last - fest)
    rhi.append(np.full(T, np.inf))
    zyklisch = f_fest is None
    s0 = (0.0, 0.0) if start is None else start
    # Batterie: soc_t - soc_{t-1} - w ch dt + dis dt / w = 0
    z = T + t
    rows += [z, z, z]
    cols += [o_soc + t, o_ch + t, o_dis + t]
    vals += [np.ones(T), np.full(T, -w * dt), np.full(T, dt / w)]
    m = t if zyklisch else t[1:]
    rows.append(T + m)
    cols.append(o_soc + (m - 1) % T)
    vals.append(-np.ones(len(m)))
    b = np.zeros(T)
    if not zyklisch:
        b[0] = s0[0]
    rlo.append(b)
    rhi.append(b)
    # Gas: gs_t - gs_{t-1} + g dt = zufluss dt
    z = 2 * T + t
    rows += [z, z]
    cols += [o_gs + t, o_g + t]
    vals += [np.ones(T), np.full(T, dt)]
    rows.append(2 * T + m)
    cols.append(o_gs + (m - 1) % T)
    vals.append(-np.ones(len(m)))
    b = np.full(T, zufluss * dt)
    if not zyklisch:
        b[0] += s0[1]
    rlo.append(b)
    rhi.append(b)
    # Rampe des Biogases: r_t >= |g_t - g_{t-1}| (nur mit Kosten bei festem f)
    for vz, z in ((1.0, 3 * T + t[1:]), (-1.0, 4 * T + t[1:])):
        rows += [z, z, z]
        cols += [o_r + t[1:], o_g + t[1:], o_g + t[:-1]]
        vals += [np.ones(T - 1), np.full(T - 1, -vz), np.full(T - 1, vz)]
    for _ in range(2):
        rlo.append(np.zeros(T))
        rhi.append(np.full(T, np.inf))
    a = sparse.csc_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(5 * T, n)
    )
    c = np.zeros(n)
    c[0] = 1.0
    c[o_u : o_u + T] = 1.0 * dt
    if not zyklisch:
        # Fahrplan eindeutig machen: Restenergie am Ende hat einen kleinen Wert, Laden kostet
        # sehr wenig (kein gleichzeitiges Laden und Entladen), Batterie entladen etwas mehr als
        # Biogas (Gas zuerst, die Batterie hat Verluste)
        c[o_ch : o_ch + T] = 1e-6 * dt
        c[o_dis : o_dis + T] = 1e-5 * dt
        c[o_soc + T - 1] = -5e-6
        c[o_r : o_r + T] = 1e-7  # ruhiger Biogas-Fahrplan
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    # gleiche Thread-Zahl wie lp_netz: HiGHS legt den Thread-Pool beim ersten Lauf je Prozess
    # fest, eine abweichende Zahl in einem späteren Modell endet ohne Status
    h.setOptionValue("threads", 1)
    lp = highspy.HighsLp()
    lp.num_col_ = n
    lp.num_row_ = 5 * T
    lp.col_cost_ = c
    lp.col_lower_ = lb
    lp.col_upper_ = ub
    lp.row_lower_ = np.concatenate(rlo)
    lp.row_upper_ = np.concatenate(rhi)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = a.indptr
    lp.a_matrix_.index_ = a.indices
    lp.a_matrix_.value_ = a.data
    lp.a_matrix_.num_col_ = n
    lp.a_matrix_.num_row_ = 5 * T
    h.passModel(lp)
    h.run()
    status = h.modelStatusToString(h.getModelStatus())
    if status != "Optimal":
        raise RuntimeError(f"HiGHS Biogas: {status}")
    xv = np.asarray(h.getSolution().col_value)
    spalten = (("laden", o_ch), ("entladen", o_dis), ("soc", o_soc), ("gas", o_g),
               ("gas_soc", o_gs), ("fehlt", o_u))  # fmt: skip
    sl = {k: xv[o : o + T] for k, o in spalten}
    sl = {k: np.clip(v, 0, None) for k, v in sl.items()}
    sl["abregelung"] = np.clip(xv[0] * var + fest + sl["gas"] + sl["entladen"] - sl["laden"]
                               + sl["fehlt"] - last, 0, None)  # fmt: skip
    return {"faktor": float(xv[0]), **sl}


def teil4(cache: Path, de: Land, f_basis: float, tab: Path, gra: Path) -> dict[str, Any]:
    """Biogas flexibel: Leistung = Überbau x mittlere Erzeugung, Gasspeicher in Stunden."""
    t4 = _M["teil4"]
    e = DAUER_H * float(de.last.mean())
    roh = lade_public_power(cache, "de", JAHR)
    bio_ist = roh["Biomass"].fillna(0.0).clip(lower=0.0).to_numpy()
    zufluss = float(bio_ist.mean())
    fest_ohne_bio = de.fest - bio_ist
    zeilen = []
    for v in t4["varianten"]:
        ueb, std = float(v["ueberbau"]), float(v["gasspeicher_h"])
        r = lp_biogas(de.variabel, fest_ohne_bio, de.last, zufluss, e, ETA, ueb * zufluss,
                      std * zufluss, 1.0)  # fmt: skip
        f = r["faktor"]
        zeilen.append({
            "ueberbau": ueb, "gasspeicher_h": std,
            "biogas_gw": round(ueb * zufluss, 1), "gasspeicher_gwh": round(std * zufluss, 0),
            "faktor": round(f, 3),
            "aenderung_ggu_teil1": round(f / f_basis - 1, 3),
            "wind_pv_gw_installiert": round(
                f * (de.kap["Solar"] + de.kap["Wind onshore"] + de.kap["Wind offshore"]), 1),
            "lade_gw_max": round(float(r["laden"].max()), 1),
            "entlade_gw_max": round(float(r["entladen"].max()), 1),
            "biogas_gw_max": round(float(r["gas"].max()), 1),
            "biogas_twh": round(float(r["gas"].sum()) / 1000, 1),
        })  # fmt: skip
    df4 = pd.DataFrame(zeilen)
    df4.to_csv(tab / "teil4_jahr.csv", index=False)
    print(df4.to_string(), flush=True)
    haupt = next(z for z in zeilen if z["ueberbau"] == float(t4["ueberbau"])
                 and z["gasspeicher_h"] == float(t4["gasspeicher_h"]))  # fmt: skip

    # Oktober und November 2026, Park aus Teil 1 (f_basis) und aus Teil 4
    t3 = _M["teil3"]
    df = lade_okt_nov(cache)
    dt_h = 0.25
    sk = {k: de.kap[k] / de.kap_heute[k] for k in ("Solar", "Wind onshore", "Wind offshore")}
    var26 = (
        sk["Solar"] * df["Solar"]
        + sk["Wind onshore"] * df["Wind onshore"]
        + sk["Wind offshore"] * df["Wind offshore"]
    ).to_numpy()  # Park 2025 (f = 1)
    bio26 = df["Biomass"].to_numpy()
    zufluss26 = float(bio26.mean())
    fest26 = (df[[EC_QUELLE[k] for k in EC_QUELLE if k not in ("Solar", "Wind Onshore",
              "Wind Offshore", "Biomasse")]].sum(axis=1)).to_numpy()  # fmt: skip
    last26 = df["Load"].to_numpy()
    p_gas = float(t4["ueberbau"]) * zufluss26
    g_gas = float(t4["gasspeicher_h"]) * zufluss26
    s_batt = float(t3["ladestand_start"]) * e
    ortszeit = df.index.tz_convert(TZ)
    ergebnisse = []
    plaene = {}
    for name, f, flex, gas0 in (("kontrolle_biomasse_ist", f_basis, False, 0.0),
                                ("faktor_teil1", f_basis, True, g_gas),
                                ("faktor_teil1_gasspeicher_start_leer", f_basis, True, 0.0),
                                ("faktor_teil4", float(haupt["faktor"]), True, g_gas)):  # fmt: skip
        if flex:
            r = lp_biogas(var26 * f, fest26, last26, zufluss26, e, ETA, p_gas, g_gas, dt_h,
                          f_fest=1.0, start=(s_batt, gas0))  # fmt: skip
        else:
            r = lp_biogas(var26 * f, fest26 + bio26, last26, 0.0, e, ETA, 0.0, 0.0, dt_h,
                          f_fest=1.0, start=(s_batt, 0.0))  # fmt: skip
        plaene[name] = r
        i_min = int(np.argmin(r["soc"]))
        ergebnisse.append({
            "park": name, "faktor": round(f, 3), "gasspeicher_start_gwh": round(gas0, 0),
            "biogas_gw": round(p_gas, 1) if flex else 0.0,
            "gasspeicher_gwh": round(g_gas, 0) if flex else 0.0,
            "ungedeckt_twh": round(float(r["fehlt"].sum()) * dt_h / 1000, 3),
            "ungedeckt_gw_max": round(float(r["fehlt"].max()), 1),
            "ladestand_min_anteil": round(float(r["soc"][i_min]) / e, 3),
            "ladestand_min_zeit": str(ortszeit[i_min]),
            "ladestand_ende_anteil": round(float(r["soc"][-1]) / e, 3),
            "lade_gw_max": round(float(r["laden"].max()), 1),
            "entlade_gw_max": round(float(r["entladen"].max()), 1),
            "biogas_gw_max": round(float(r["gas"].max()), 1),
            "gasspeicher_leer_viertelstunden": int((r["gas_soc"] < 0.01 * g_gas).sum())
            if flex else 0,
        })  # fmt: skip
    df4b = pd.DataFrame(ergebnisse)
    df4b.to_csv(tab / "teil4_okt_nov.csv", index=False)
    print(df4b.to_string(), flush=True)

    # Diagramme mit dem Park aus Teil 1, Biomasse durch flexibles Biogas ersetzt
    r = plaene["faktor_teil1"]
    out = pd.DataFrame(index=df.index)
    for name, quelle in EC_QUELLE.items():
        out[name] = df[quelle]
    for k, q in (("Solar", "Solar"), ("Wind Onshore", "Wind onshore"),
                 ("Wind Offshore", "Wind offshore")):  # fmt: skip
        out[k] = df[q] * f_basis * sk[q]
    out["Biomasse"] = r["gas"]
    out["last"] = last26
    unter = (f"Biogas {p_gas:.0f} GW ({float(t4['ueberbau']):g}-fach), Gasspeicher "
             f"{g_gas / 1000:.2f} TWh ({float(t4['gasspeicher_h']):g} h), Batterie "
             f"{e / 1000:.1f} TWh, Wind und PV wie Teil 1")  # fmt: skip
    ec_diagramm(out, r, e, "Oktober und November 2026 mit flexiblem Biogas", unter,
                gra / "teil4_okt_nov.png", 7, gas_e=g_gas)  # fmt: skip
    wochen = pd.read_csv(tab / "teil3_detailwochen.csv")
    a = pd.Timestamp(str(wochen.loc[wochen.nr == 1, "von"].iloc[0]), tz=TZ)
    b = a + pd.Timedelta(days=7)
    m = (ortszeit >= a) & (ortszeit < b)
    ec_diagramm(out.loc[m], {k: v[m] for k, v in r.items() if isinstance(v, np.ndarray)}, e,
                f"Schwächste Woche mit flexiblem Biogas: {a:%d.%m.} bis "
                f"{(b - pd.Timedelta('1D')):%d.%m.%Y}", unter, gra / "teil4_woche_1.png", 1,
                gas_e=g_gas)  # fmt: skip
    return {
        "jahr": zeilen,
        "okt_nov": ergebnisse,
        "zufluss_gw_2025": zufluss,
        "zufluss_gw_okt_nov_2026": zufluss26,
    }


# --------------------------------------------------------------------------- Ablauf


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    args = ap.parse_args()
    gestartet = datetime.now(UTC)
    tab = HIER / "tabellen"
    gra = HIER / "grafiken"
    tab.mkdir(exist_ok=True)
    gra.mkdir(exist_ok=True)

    laender = [Land(args.cache, land, JAHR) for land in LAENDER]
    de = laender[0]
    T = len(de.last)

    # ---- Länderübersicht
    zeilen = []
    for x in laender:
        kap_wind = x.kap.get("Wind onshore", 0) + x.kap.get("Wind offshore", 0)
        zeilen.append({
            "land": x.land, "name": NAME[x.land],
            "last_twh": round(x.last.sum() / 1000, 1),
            "last_mittel_gw": round(x.last.mean(), 1),
            "pv_twh": round(x.solar.sum() / 1000, 1),
            "wind_twh": round(x.wind.sum() / 1000, 1),
            "wasser_bio_twh": round(x.fest.sum() / 1000, 1),
            "davon_speicherwasser_twh": round(x.speicherwasser.sum() / 1000, 1),
            "kernkraft_twh": round(x.kern.sum() / 1000, 1),
            "pv_gw": round(x.kap.get("Solar", 0), 1),
            "wind_gw": round(kap_wind, 1),
            "pv_gw_heute": round(x.kap_heute.get("Solar", 0), 1),
            "wind_gw_heute": round(
                x.kap_heute.get("Wind onshore", 0) + x.kap_heute.get("Wind offshore", 0), 1
            ),
            "ee_anteil_last": round((x.variabel + x.fest).sum() / x.last.sum(), 3),
        })  # fmt: skip
    df_l = pd.DataFrame(zeilen)
    summe = df_l.select_dtypes("number").sum()
    summe["ee_anteil_last"] = round(
        float((df_l.pv_twh + df_l.wind_twh + df_l.wasser_bio_twh).sum() / df_l.last_twh.sum()), 3
    )
    df_l = pd.concat(
        [df_l, pd.DataFrame([{"land": "summe", "name": "Gebiet gesamt", **summe.round(1)}])]
    )
    df_l.to_csv(tab / "laender_2025.csv", index=False)
    print(df_l.to_string())

    kap_de = de.kap["Solar"] + de.kap["Wind onshore"] + de.kap["Wind offshore"]
    kh = de.kap_heute
    kap_de_heute = kh["Solar"] + kh["Wind onshore"] + kh["Wind offshore"]
    e_de = DAUER_H * de.last.mean()

    # ---- Teil 1: Varianten
    t1 = []
    for eta in ETAS:
        f = kleinster_faktor(de.variabel, de.fest, de.last, e_de, eta)
        k = kennzahlen(de.variabel, de.fest, de.last, e_de, eta, f, kap_de, kap_de_heute)
        t1.append({"variante": f"basis_eta_{eta:.2f}", "wirkungsgrad": eta, **k})
    # nur Wind bzw. nur PV skaliert
    for name, var, fest_extra, kap, kap_h in (
        ("nur_wind", de.wind, de.solar, de.kap["Wind onshore"] + de.kap["Wind offshore"],
         kh["Wind onshore"] + kh["Wind offshore"]),
        ("nur_pv", de.solar, de.wind, de.kap["Solar"], kh["Solar"]),
    ):  # fmt: skip
        f = kleinster_faktor(var, de.fest + fest_extra, de.last, e_de, ETA, hoch=2000.0)
        zeile: dict[str, Any] = {"variante": name, "wirkungsgrad": ETA}
        if math.isfinite(f):
            zeile |= kennzahlen(var, de.fest + fest_extra, de.last, e_de, ETA, f, kap, kap_h)
        else:
            zeile["faktor"] = "inf"
        t1.append(zeile)
    df_t1 = pd.DataFrame(t1)
    df_t1.to_csv(tab / "teil1_varianten.csv", index=False)
    print(df_t1.to_string())
    f_basis = float(df_t1.loc[df_t1.variante == f"basis_eta_{ETA:.2f}", "faktor"].iloc[0])

    # ---- Teil 3: Oktober und November 2026 mit dem Park aus Teil 1
    erg3 = teil3(args.cache, de, f_basis, tab, gra)
    erg4 = teil4(args.cache, de, f_basis, tab, gra)

    # ---- Vergleich mit dem Batteriebestand heute (von Hand übernommen, Quelle in job.yaml)
    man = JOB["inputs"]["manual"]["batterien_de"]
    pd.DataFrame([{
        "groesse": "batteriebestand_de", "leistung_gw": float(man["leistung_gw"]),
        "energie_gwh": float(man["energie_gwh"]), "stand": str(man["stand"]),
        "speicher_szenario_gwh": round(e_de, 0),
        "verhaeltnis_energie": round(e_de / float(man["energie_gwh"]), 0),
    }]).to_csv(tab / "vergleich_batterien.csv", index=False)  # fmt: skip

    # ---- Speicherdauer (DE und Kupferplatte)
    reg_var: np.ndarray = np.sum([x.variabel for x in laender], axis=0)
    reg_fest: np.ndarray = np.sum([x.fest for x in laender], axis=0)
    reg_last: np.ndarray = np.sum([x.last for x in laender], axis=0)
    reg_kern: np.ndarray = np.sum([x.kern for x in laender if x.land != "de"], axis=0)
    sd = []
    for eta in ETAS:
        for dauer in DAUERN:
            f_de = kleinster_faktor(de.variabel, de.fest, de.last, dauer * de.last.mean(), eta)
            f_re = kleinster_faktor(reg_var, reg_fest, reg_last, dauer * reg_last.mean(), eta)
            sd.append({
                "wirkungsgrad": eta,
                "dauer_h": "unbegrenzt" if math.isinf(dauer) else int(dauer),
                "energie_de_twh": round(dauer * float(de.last.mean()) / 1000, 1)
                if math.isfinite(dauer) else "unbegrenzt",
                "faktor_de": round(f_de, 3),
                "faktor_kupferplatte": round(f_re, 3),
            })  # fmt: skip
    df_sd = pd.DataFrame(sd)
    df_sd.to_csv(tab / "teil1_speicherdauer.csv", index=False)
    print(df_sd.to_string())

    # ---- Mix: Windfaktor fest, kleinster PV-Faktor
    mix = []
    for fw in WIND_FAKTOREN:
        fp = kleinster_faktor(de.solar, de.fest + fw * de.wind, de.last, e_de, ETA, hoch=500.0)
        gw = (
            fw * (de.kap["Wind onshore"] + de.kap["Wind offshore"]) + fp * de.kap["Solar"]
            if math.isfinite(fp) else math.inf
        )  # fmt: skip
        mix.append({
            "wind_faktor": fw, "pv_faktor": round(fp, 2) if math.isfinite(fp) else "inf",
            "wind_gw": round(fw * (de.kap["Wind onshore"] + de.kap["Wind offshore"]), 1),
            "pv_gw": round(fp * de.kap["Solar"], 1) if math.isfinite(fp) else "inf",
            "summe_gw": round(gw, 1) if math.isfinite(gw) else "inf",
            "wind_pv_twh": round((fw * de.wind.sum() + fp * de.solar.sum()) / 1000, 1)
            if math.isfinite(fp) else "inf",
        })  # fmt: skip
    df_mix = pd.DataFrame(mix)
    df_mix.to_csv(tab / "teil1_mix.csv", index=False)
    print(df_mix.to_string())

    # ---- Wetterjahre mit dem Anlagenpark und der Last 2025
    wj = []
    for jahr in WETTERJAHRE:
        x = de if jahr == JAHR else Land(args.cache, "de", jahr)
        sk = {k: de.kap[k] / x.kap[k] for k in ("Solar", "Wind onshore", "Wind offshore")}
        var = (
            sk["Solar"] * x.solar
            + sk["Wind onshore"] * x.wind_on
            + sk["Wind offshore"] * x.wind_off
        )
        last = x.last * de.last.sum() / x.last.sum()
        fest = x.fest * de.fest.sum() / x.fest.sum()
        f = kleinster_faktor(var, fest, last, e_de, ETA)
        wj.append({
            "wetterjahr": jahr, "faktor": round(f, 3),
            "wind_pv_twh_bei_f1": round(var.sum() / 1000, 1),
            "stunden": len(last),
        })  # fmt: skip
    df_wj = pd.DataFrame(wj)
    df_wj.to_csv(tab / "teil1_wetterjahre.csv", index=False)
    print(df_wj.to_string())

    # ---- Teil 2
    kanten = grenzen(args.cache)
    kap_reg = sum(
        x.kap.get("Solar", 0) + x.kap.get("Wind onshore", 0) + x.kap.get("Wind offshore", 0)
        for x in laender
    )
    kap_reg_heute = sum(
        x.kap_heute.get("Solar", 0)
        + x.kap_heute.get("Wind onshore", 0)
        + x.kap_heute.get("Wind offshore", 0)
        for x in laender
    )
    t2: list[dict[str, Any]] = []
    e_reg = DAUER_H * reg_last.mean()
    for kern, kname in ((False, ""), (True, "_kernkraft")):
        fest = reg_fest + reg_kern if kern else reg_fest
        f = kleinster_faktor(reg_var, fest, reg_last, e_reg, ETA)
        k = kennzahlen(reg_var, fest, reg_last, e_reg, ETA, f, kap_reg, kap_reg_heute)
        t2.append({"variante": f"gemeinsam_kupferplatte{kname}", "verfahren": "greedy", **k,
                   "faktor_de": round(f, 3), "de_wind_pv_gw": round(f * kap_de, 1),
                   "faktor_de_auf_park_heute": round(f * kap_de / kap_de_heute, 3)})  # fmt: skip
    ergebnisse_lp: dict[str, dict[str, Any]] = {}
    with ProcessPoolExecutor(max_workers=4) as pool:
        auftraege = {
            name: pool.submit(
                lp_netz, laender, kanten if kn else None, ETA, DAUER_H, flex, kern, je
            )
            for name, kn, flex, kern, je in TEIL2_LP
        }
        for name, fut in auftraege.items():
            ergebnisse_lp[name] = fut.result()
    for name, _, _, _, je in TEIL2_LP:
        r = ergebnisse_lp[name]
        print(name, {k: v for k, v in r.items() if k not in ("fluss", "soc")}, flush=True)
        f_de = r.get("faktoren", {}).get("de", math.inf)
        ueb = (
            r.get("abregelung_twh", math.nan)
            + r.get("laden_twh", math.nan)
            - r.get("entladen_twh", math.nan)
        )
        kap_f = sum(
            r["faktoren"][x.land] * (x.kap.get("Solar", 0) + x.kap.get("Wind onshore", 0)
                                     + x.kap.get("Wind offshore", 0))
            for x in laender
        ) if "faktoren" in r else math.inf  # fmt: skip
        t2.append({
            "variante": name, "verfahren": "lp",
            "faktor": round(r["faktor"], 3) if not je else "je_land",
            "wind_pv_gw_installiert": round(kap_f, 1),
            "wind_pv_twh": round(r.get("wind_pv_twh", math.nan), 1),
            "last_twh": round(reg_last.sum() / 1000, 1), "speicher_twh": round(e_reg / 1000, 2),
            "faktor_auf_park_heute": round(kap_f / kap_reg_heute, 3),
            # Abregelung und Speicherverluste sind im LP gegeneinander austauschbar
            "ueberschuss_twh": round(ueb, 1),
            "ueberschuss_anteil_wind_pv": round(ueb / r.get("wind_pv_twh", math.nan), 3),
            "faktor_de": round(f_de, 3), "de_wind_pv_gw": round(f_de * kap_de, 1),
            "faktor_de_auf_park_heute": round(f_de * kap_de / kap_de_heute, 3),
            "sekunden": r.get("sekunden"),
        })  # fmt: skip
    # Kontrolle: LP für DE allein muss den Greedy-Wert treffen
    r_de = lp_netz([de], None, ETA, DAUER_H, False, False)
    f_kontrolle = round(r_de["faktor"], 3)
    t2.append({"variante": "kontrolle_de_allein_lp", "verfahren": "lp",
               "faktor": f_kontrolle, "faktor_de": f_kontrolle})  # fmt: skip
    df_t2 = pd.DataFrame(t2)
    df_t2.to_csv(tab / "teil2_varianten.csv", index=False)
    print(df_t2.to_string())

    # Faktoren je Land in den Varianten mit eigenem Faktor
    fj = pd.DataFrame(
        {name: {x: round(v, 3) for x, v in r["faktoren"].items()}
         for name, r in ergebnisse_lp.items() if name.startswith("je_land") and "faktoren" in r}
    )  # fmt: skip
    fj.index.name = "land"
    fj["bilanz_untergrenze"] = [
        round(max(1.0, (x.last.sum() - x.fest.sum()) / x.variabel.sum()), 3) for x in laender
    ]
    fj.to_csv(tab / "teil2_faktoren_je_land.csv")
    print(fj.to_string())

    # Grenzen: Auslastung in der Hauptvariante
    fl = ergebnisse_lp[HAUPT].get("fluss", {})
    gz = kanten.copy()
    gz["mittel_gw"] = [round(float(np.mean(fl[j])), 2) if j in fl else None for j in range(len(gz))]
    gz["stunden_am_limit"] = [
        int(np.sum(fl[j] >= gz.kapazitaet_gw[j] * 0.999 - 1e-3)) if j in fl else None
        for j in range(len(gz))
    ]
    gz["energie_twh"] = [
        round(float(np.sum(fl[j])) / 1000, 1) if j in fl else None for j in range(len(gz))
    ]
    gz.to_csv(tab / "teil2_grenzen.csv", index=False)

    # ---- Grafiken
    zeit = de.index.tz_convert(TZ)
    # 1 Speicherdauer
    fig, ax = plt.subplots(figsize=(8, 4.6))
    d = df_sd[df_sd.wirkungsgrad == ETA]
    xs = [str(v) if v != "unbegrenzt" else "∞" for v in d.dauer_h]
    beschr = {"24": "1 Tag", "72": "3 Tage", "168": "1 Woche", "336": "2 Wochen", "720": "1 Monat",
              "2160": "3 Monate", "∞": "unbegrenzt"}  # fmt: skip
    ax.plot(range(len(d)), d.faktor_de.astype(float), "o-", color=BLAU, label="Deutschland allein")
    ax.plot(range(len(d)), d.faktor_kupferplatte.astype(float), "s-", color=ROT,
            label="DE + 10 Nachbarn, Kupferplatte")  # fmt: skip
    for i, (a, b) in enumerate(
        zip(d.faktor_de.astype(float), d.faktor_kupferplatte.astype(float), strict=True)
    ):
        oben_de = 7 if a >= b else -14
        ax.annotate(f"{a:.1f}", (i, a), textcoords="offset points", xytext=(0, oben_de),
                    ha="center", fontsize=8, color=BLAU)  # fmt: skip
        ax.annotate(f"{b:.1f}", (i, b), textcoords="offset points", xytext=(0, -7 - oben_de),
                    ha="center", fontsize=8, color=ROT)  # fmt: skip
    ax.axvline(xs.index("168"), color=FARBE["grau"], ls=":", lw=1)
    ax.set_xticks(range(len(d)), [beschr[x] for x in xs])
    ax.set_ylabel("Faktor auf Wind + PV 2025")
    ax.set_xlabel("Speicherenergie in Stunden mittlerer Last")
    ax.set_title(f"Nötiger Zubau nach Speichergröße (Wirkungsgrad {ETA:.0%}, Wetter 2025)")
    ax.set_yscale("log")
    ax.set_yticks([1, 2, 3, 5, 10, 20, 50], ["1", "2", "3", "5", "10", "20", "50"])
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(gra / "speicherdauer.png", dpi=150)
    plt.close(fig)

    # 2 Mix
    fig, ax = plt.subplots(figsize=(7, 4.6))
    m = df_mix[df_mix.pv_faktor != "inf"]
    ax.plot(m.wind_faktor.astype(float), m.pv_faktor.astype(float), "o-", color=BLAU)
    for _, r in m.iterrows():
        ax.annotate(f"{float(r.summe_gw):.0f} GW", (float(r.wind_faktor), float(r.pv_faktor)),
                    textcoords="offset points", xytext=(6, 4), fontsize=8)  # fmt: skip
    ax.plot([f_basis], [f_basis], "*", ms=14, color=ROT, label=f"gleicher Faktor {f_basis:.1f}")
    ax.set_xlabel("Faktor Wind (an Land + See) auf 2025")
    ax.set_ylabel("nötiger Faktor PV auf 2025")
    ax.set_title("Deutschland allein: Kombinationen mit 1 Woche Speicher")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(gra / "mix.png", dpi=150)
    plt.close(fig)

    # 3 Ladestand
    s_de = simuliere(f_basis * de.variabel + de.fest - de.last, e_de, ETA, spur=True)
    f_reg = float(df_t2.loc[df_t2.variante == "gemeinsam_kupferplatte", "faktor"].iloc[0])
    s_re = simuliere(f_reg * reg_var + reg_fest - reg_last, e_reg, ETA, spur=True)
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(zeit, 100 * s_de["soc"] / e_de, color=BLAU, lw=0.8,
            label=f"Deutschland allein, f = {f_basis:.1f}")  # fmt: skip
    ax.plot(zeit, 100 * s_re["soc"] / e_reg, color=ROT, lw=0.8,
            label=f"DE + Nachbarn, Kupferplatte, f = {f_reg:.1f}")  # fmt: skip
    ax.set_ylabel("Ladestand in % (100 % = 1 Woche Last)")
    ax.set_title("Ladestand des Speichers über das Jahr 2025")
    ax.set_ylim(-3, 103)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(gra / "ladestand.png", dpi=150)
    plt.close(fig)

    # 4 Faktoren je Land (Teil 2, je Land)
    fig, ax = plt.subplots(figsize=(9, 4.4))
    reihen = [
        ("bilanz_untergrenze", "Untergrenze: Jahreserzeugung = Jahresverbrauch", FARBE["grau"]),
        (HAUPT, "Netz mit Kuppelleistungen, Speicherwasser flexibel", BLAU),
        ("je_land_kuppelleistung_wasser_flexibel_kernkraft", "dazu Kernkraft der Nachbarn", ROT),
    ]
    breite = 0.27
    for i, (sp, lab, farbe) in enumerate(reihen):
        ax.bar(np.arange(len(fj)) + (i - 1) * breite, fj[sp].astype(float), breite,
               label=lab, color=farbe)  # fmt: skip
    ax.axhline(f_basis, color=BLAU, ls=":", lw=1)
    ax.annotate(f"DE allein {f_basis:.2f}", (len(fj) - 0.5, f_basis), xytext=(0, 3),
                textcoords="offset points", ha="right", fontsize=8, color=BLAU)  # fmt: skip
    ax.set_xticks(range(len(fj)), [NAME[x] for x in fj.index], rotation=30, ha="right")
    ax.set_ylabel("Faktor auf Wind + PV 2025 des Landes")
    ax.set_title("Teil 2: nötiger Zubau je Land bei gemeinsamer Versorgung")
    ax.grid(alpha=0.3, axis="y")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(gra / "faktoren_je_land.png", dpi=150)
    plt.close(fig)

    # 5 Wochenbilanz DE
    wo = pd.DataFrame(
        {"last": de.last, "ee_ist": de.variabel + de.fest,
         "ee_f": f_basis * de.variabel + de.fest},
        index=zeit,
    ).resample("W-MON", label="left", closed="left").sum() / 1000  # fmt: skip
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar(wo.index, wo.ee_f, width=5, color=FARBE["wind"], alpha=0.6,
           label=f"Erneuerbare mit f = {f_basis:.1f}")  # fmt: skip
    ax.bar(wo.index, wo.ee_ist, width=5, color=FARBE["wind"], label="Erneuerbare 2025 (Ist)")
    ax.plot(wo.index, wo["last"], color="black", lw=1.5, label="Last")
    ax.set_ylabel("TWh je Woche")
    ax.set_title("Deutschland 2025: Wochenenergie Last und Erneuerbare")
    ax.grid(alpha=0.3, axis="y")
    ax.legend(loc="upper center", ncol=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(gra / "wochenbilanz.png", dpi=150)
    plt.close(fig)

    # ---- Laufprotokoll
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=HIER, check=False
    )
    eingaben = sorted((args.cache / "ec").glob("*.json"))
    info = {
        "job": JOB["id"],
        "job_sha256": sha256(JOB_PFAD),
        "git_commit": commit.stdout.strip() or None,
        "gestartet": gestartet.isoformat(timespec="seconds"),
        "beendet": datetime.now(UTC).isoformat(timespec="seconds"),
        "zeitraum": {
            "jahr": JAHR,
            "von": de.index[0].isoformat(),
            "bis_exklusiv": (de.index[-1] + pd.Timedelta("1h")).isoformat(),
            "wetterjahre_de": WETTERJAHRE,
            "teil3": [erg3["zusammenfassung"]["von"], erg3["zusammenfassung"]["bis"]],
        },
        "umfang": {
            "stunden": T,
            "teil3_viertelstunden": erg3["zusammenfassung"]["viertelstunden"],
            "laender": len(laender),
            "grenzen_gerichtet": len(kanten),
            "lp_variablen_max": max(int(r.get("variablen", 0)) for r in ergebnisse_lp.values()),
        },
        "fehlende_stundenwerte_interpoliert": FEHLEND,
        "eingangsdateien_sha256": {p.name: sha256(p) for p in eingaben},
        "annahmen": [
            "Wind und PV jedes Landes linear mit f skaliert (gleiches Profil wie 2025; die 2025"
            " schon abgeregelten Mengen fehlen in den Profilen)",
            "Biomasse, Lauf- und Speicherwasser, Geothermie mit Ist-Profil 2025",
            "Speicherleistung unbegrenzt, Verluste nur über den Wirkungsgrad",
            "Kein Austausch mit Ländern außerhalb des Gebiets (IT, ES, GB, ...)",
            "Kuppelleistung = höchster stündlicher kommerzieller Austausch 2025 je Richtung,"
            " Netz innerhalb der Länder als Kupferplatte, keine Übertragungsverluste",
            "Last wie 2025 (keine zusätzliche Elektrifizierung)",
        ],
        "teil4_gaszufluss_gw": {
            "2025": round(erg4["zufluss_gw_2025"], 3),
            "okt_nov_2026": round(erg4["zufluss_gw_okt_nov_2026"], 3),
        },
        "solver": "HiGHS (highspy), Innere-Punkte-Verfahren ohne Crossover",
    }
    (tab / "lauf.json").write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in info.items() if k != "eingangsdateien_sha256"}, indent=1,
                     ensure_ascii=False))  # fmt: skip


if __name__ == "__main__":
    main()
