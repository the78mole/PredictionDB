"""Lineares Kostenmodell: Wind, PV, Batterie, Biomethan im Gasnetz, Elektrolyse, Prozesswärme.

Optional auch Wasserstoff-Turbinen (in den Szenarien des Berichts abgeschaltet). Biomethan:
konstanter Zufluss (als Strommenge nach BHKW-Wirkungsgrad), Gasnetz als saisonaler Speicher ohne
Grenze, Rückverstromung nur in den BHKW der Biogasanlagen.

Ein Knoten (Deutschland), stündlich, beliebig viele Wetterjahre hintereinander, Speicher
zyklisch über den ganzen Zeitraum. Kapazitäten und Fahrplan werden gemeinsam optimiert
(vollständige Voraussicht). Kosten in EUR, Leistung in GW, Energie in GWh.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import sparse

# Reihenfolge der Kapazitätsvariablen
KAP = ["pv", "wind_onshore", "wind_offshore", "batt_e", "batt_p", "elektrolyse", "h2_gt",
       "h2_gud", "h2_speicher", "waerme", "h2_absatz", "bhkw", "rsoc"]  # fmt: skip
# Stundenvariablen
STD = [
    "laden",
    "entladen",
    "soc",
    "el",
    "gt",
    "gud",
    "h2",
    "waerme",
    "fossil",
    "abregelung",
    "bio",
    "gasnetz",
    "bev",
    "p2g",
    "rsoc_strom",
    "ungedeckt",
]


def annuitaet(i: float, n: float) -> float:
    return float(i / (1 - (1 + i) ** -n))


@dataclass
class Annahmen:
    """Kosten je Jahr (EUR je kW bzw. kWh) und technische Werte."""

    kosten: dict[str, float]
    eta_batt: float = 0.86
    eta_el: float = 0.68
    eta_gt: float = 0.40
    eta_gud: float = 0.58
    wert_h2: float = 120.0  # EUR/MWh H2 (Heizwert), Absatz an die Industrie
    h2_absatz_max_gw: float = 100e3 / 8760
    wert_waerme: float = 60.0  # EUR/MWh Strom in Prozesswärme (ersetzt Erdgas + CO2)
    waerme_max_gw: float = 50.0
    fossil_eur_mwh: float = 0.0
    fossil_max_gw: float = 0.0
    untergrenze: dict[str, float] = field(default_factory=dict)
    obergrenze: dict[str, float] = field(default_factory=dict)
    aus: tuple[str, ...] = ()  # abgeschaltete Bausteine
    bio_zufluss_gw: float = 0.0  # Biomethan (Gas, Heizwert) ins Netz, konstant
    eta_bhkw: float = 0.40  # Gas -> Strom (BHKW 0,40; reversible Festoxidzelle 0,74)
    p2g: bool = False  # Strom -> Methan in derselben Anlage (reversibel)
    eta_p2g: float = 0.60  # Strom -> Methan (Heizwert)
    rsoc: bool = False  # reversible Festoxidzellen als eigener Baustein neben dem BHKW-Bestand
    eta_rsoc: float = 0.742  # Gas -> Strom der reversiblen Zelle
    ungedeckt_eur_mwh: float = 0.0  # > 0: ungedeckte Last erlaubt, mit diesen Strafkosten
    p2g_methan_max_gwh_a: float = 0.0  # Grenze durch das CO2 aus dem Biogas
    bio_fix_mrd_eur_a: float = 0.0  # Aufbereitung und Einspeisung (feste Jahreskosten)
    bev_tag: np.ndarray | None = None  # Tagesnummer je Stunde (0, 1, ...)
    bev_tag_gwh: np.ndarray | None = None  # Ladeenergie der E-Autos je Tag, frei im Tag verteilt
    bev_max_gw: float = 0.0


def kostensaetze(p: dict[str, Any]) -> dict[str, float]:
    """Jährliche Kosten je kW (bzw. kWh beim Speicher) aus CAPEX, Lebensdauer, Zins, OPEX."""
    k = {}
    for name, v in p.items():
        k[name] = v["capex"] * (
            annuitaet(v["zins"], v["jahre"]) + v.get("opex_anteil", 0.0)
        ) + v.get("opex_fix", 0.0)
    return k


@dataclass
class LP:
    """Aufgestelltes Modell: Kosten, Grenzen, Matrix (spaltenweise) und Lage der Variablen."""

    c: np.ndarray
    lb: np.ndarray
    ub: np.ndarray
    a: sparse.csc_matrix
    rlo: np.ndarray
    rhi: np.ndarray
    ik: dict[str, int]
    off: dict[str, int]
    T: int
    jahre: float


def loese(
    profile: dict[str, np.ndarray], last: np.ndarray, fest: np.ndarray, a: Annahmen
) -> dict[str, Any]:
    """Kostenminimum. ``profile`` je Technik in GW je GW Leistung (stündlich)."""
    m = baue(profile, last, fest, a)
    status, xv, sek = highs(m.c, m.lb, m.ub, m.a, m.rlo, m.rhi)
    aus = auswerten(m, xv, a)
    aus |= {"status": status, "sekunden": sek, "variablen": len(m.c), "zeilen": m.a.shape[0]}
    return aus


def baue(profile: dict[str, np.ndarray], last: np.ndarray, fest: np.ndarray, a: Annahmen) -> LP:
    """Stellt das LP für einen Zeitraum auf (ohne es zu lösen)."""
    T = len(last)
    jahre = T / 8760
    nk = len(KAP)
    ik = {n: i for i, n in enumerate(KAP)}
    off = {n: nk + j * T for j, n in enumerate(STD)}
    n = nk + len(STD) * T
    w = math.sqrt(a.eta_batt)
    k = a.kosten

    c = np.zeros(n)
    # Kapazitäten: Jahreskosten x Jahre, EUR -> Mrd. EUR (GW x 1e6 kW)
    skal = 1e6 / 1e9 * jahre
    for name in ("pv", "wind_onshore", "wind_offshore", "elektrolyse", "h2_gt", "h2_gud", "waerme",
                 "bhkw", "rsoc"):  # fmt: skip
        c[ik[name]] = k.get(name, 0.0) * skal
    c[ik["batt_e"]] = k["batt_e"] * skal  # je kWh
    c[ik["batt_p"]] = k["batt_p"] * skal
    c[ik["h2_speicher"]] = k["h2_speicher"] * skal  # je kWh H2
    c[ik["h2_absatz"]] = -a.wert_h2 * 1e3 * T / 1e9  # GW konstant -> GWh x EUR/MWh
    c[off["waerme"] : off["waerme"] + T] = -a.wert_waerme * 1e3 / 1e9
    c[off["fossil"] : off["fossil"] + T] = a.fossil_eur_mwh * 1e3 / 1e9
    # kleine Kosten für eindeutige Fahrpläne
    c[off["laden"] : off["laden"] + T] = 1e-9
    c[off["el"] : off["el"] + T] = 1e-9

    lb = np.zeros(n)
    ub = np.full(n, np.inf)
    for name, v in a.untergrenze.items():
        lb[ik[name]] = v
    for name, v in a.obergrenze.items():
        ub[ik[name]] = v
    ub[ik["h2_absatz"]] = a.h2_absatz_max_gw
    ub[off["waerme"] : off["waerme"] + T] = a.waerme_max_gw
    ub[off["fossil"] : off["fossil"] + T] = a.fossil_max_gw
    ub[off["bev"] : off["bev"] + T] = a.bev_max_gw if a.bev_tag_gwh is not None else 0.0
    ub[off["p2g"] : off["p2g"] + T] = np.inf if (a.p2g or a.rsoc) else 0.0
    c[off["ungedeckt"] : off["ungedeckt"] + T] = a.ungedeckt_eur_mwh * 1e3 / 1e9
    ub[off["ungedeckt"] : off["ungedeckt"] + T] = np.inf if a.ungedeckt_eur_mwh > 0 else 0.0
    if not a.rsoc:
        ub[ik["rsoc"]] = 0.0
        ub[off["rsoc_strom"] : off["rsoc_strom"] + T] = 0.0
    for name in a.aus:
        if name in ik:
            ub[ik[name]] = 0.0
        if name == "waerme":
            ub[off["waerme"] : off["waerme"] + T] = 0.0
    lb = np.minimum(lb, ub)

    rows: list[np.ndarray] = []
    cols: list[np.ndarray] = []
    vals: list[np.ndarray] = []
    rlo: list[np.ndarray] = []
    rhi: list[np.ndarray] = []
    r = 0
    t = np.arange(T)
    vor = (t - 1) % T

    def block(spalten: list[tuple[np.ndarray, np.ndarray | float]], lo: np.ndarray, hi: np.ndarray,
              m: int) -> None:  # fmt: skip
        nonlocal r
        zeilen = r + np.arange(m)
        for sp, v in spalten:
            vv = np.broadcast_to(np.asarray(v, dtype=float), (m,))
            rows.append(zeilen)
            cols.append(np.asarray(sp))
            vals.append(np.array(vv))
        rlo.append(lo)
        rhi.append(hi)
        r += m

    def s(name: str) -> np.ndarray:
        return off[name] + t

    def kap(name: str) -> np.ndarray:
        return np.full(T, ik[name])

    null = np.zeros(T)
    inf = np.full(T, np.inf)
    # Bilanz: Erzeugung + Entladen + Turbinen + fossil + BHKW - Laden - Elektrolyse - Wärme
    #   - Abregelung - E-Autos = Last - fest
    block([(kap("pv"), profile["pv"]), (kap("wind_onshore"), profile["wind_onshore"]),
           (kap("wind_offshore"), profile["wind_offshore"]), (s("entladen"), 1.0), (s("gt"), 1.0),
           (s("gud"), 1.0), (s("fossil"), 1.0), (s("laden"), -1.0), (s("el"), -1.0),
           (s("bio"), 1.0), (s("waerme"), -1.0), (s("abregelung"), -1.0), (s("bev"), -1.0),
           (s("p2g"), -1.0), (s("rsoc_strom"), 1.0), (s("ungedeckt"), 1.0)],
          last - fest, last - fest, T)  # fmt: skip
    # Gasnetz (Gas, Heizwert): g_t - g_{t-1} + bio_t / eta_bhkw - eta_p2g p2g_t = Zufluss
    zu = np.full(T, a.bio_zufluss_gw)
    block([(s("gasnetz"), 1.0), (off["gasnetz"] + vor, -1.0), (s("bio"), 1 / a.eta_bhkw),
           (s("p2g"), -a.eta_p2g), (s("rsoc_strom"), 1 / a.eta_rsoc)], zu, zu, T)  # fmt: skip
    # Reversible Anlage: Strom- und Gasbetrieb teilen sich die Leistung
    if a.p2g or a.rsoc:
        if a.p2g:
            block([(s("bio"), 1.0), (s("p2g"), 1.0), (kap("bhkw"), -1.0)], -inf, null, T)
        else:
            block([(s("rsoc_strom"), 1.0), (s("p2g"), 1.0), (kap("rsoc"), -1.0)], -inf, null, T)
        # Methan aus Strom begrenzt durch das CO2 des Biogases
        rows.append(np.full(T, r))
        cols.append(s("p2g"))
        vals.append(np.full(T, a.eta_p2g))
        rlo.append(np.array([-np.inf]))
        rhi.append(np.array([a.p2g_methan_max_gwh_a * jahre]))
        r += 1
    # Batterie: soc_t - soc_{t-1} - w laden + entladen / w = 0
    block([(s("soc"), 1.0), (off["soc"] + vor, -1.0), (s("laden"), -w), (s("entladen"), 1 / w)],
          null, null, T)  # fmt: skip
    # Wasserstoff: h_t - h_{t-1} - eta_el el + gt/eta_gt + gud/eta_gud + absatz = 0
    block([(s("h2"), 1.0), (off["h2"] + vor, -1.0), (s("el"), -a.eta_el), (s("gt"), 1 / a.eta_gt),
           (s("gud"), 1 / a.eta_gud), (kap("h2_absatz"), 1.0)], null, null, T)  # fmt: skip
    # E-Autos: Ladeenergie je Tag fest, Verteilung im Tag frei
    if a.bev_tag is not None and a.bev_tag_gwh is not None:
        nd = len(a.bev_tag_gwh)
        rows.append(r + np.asarray(a.bev_tag))
        cols.append(s("bev"))
        vals.append(np.ones(T))
        rlo.append(np.asarray(a.bev_tag_gwh, dtype=float))
        rhi.append(np.asarray(a.bev_tag_gwh, dtype=float))
        r += nd
    # Grenzen durch Kapazitäten: x_t - Kapazität <= 0
    for x, kp in (("soc", "batt_e"), ("laden", "batt_p"), ("entladen", "batt_p"),
                  ("el", "elektrolyse"),
                  ("gt", "h2_gt"), ("gud", "h2_gud"), ("h2", "h2_speicher"), ("waerme", "waerme"),
                  ("bio", "bhkw")):  # fmt: skip
        block([(s(x), 1.0), (kap(kp), -1.0)], -inf, null, T)

    a_m = sparse.csc_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(r, n)
    )
    return LP(c, lb, ub, a_m, np.concatenate(rlo), np.concatenate(rhi), ik, off, T, jahre)


def highs(
    c: np.ndarray, lb: np.ndarray, ub: np.ndarray, a_m: sparse.csc_matrix, rlo: np.ndarray,
    rhi: np.ndarray,
) -> tuple[str, np.ndarray, float]:  # fmt: skip
    """Löst min c x mit rlo <= A x <= rhi, lb <= x <= ub (HiGHS, Innere-Punkte-Verfahren)."""
    import highspy  # type: ignore[import-not-found,import-untyped,unused-ignore]

    n = len(c)
    r = a_m.shape[0]
    a_m = sparse.csc_matrix(a_m)
    t0 = time.time()
    hs = highspy.Highs()
    hs.setOptionValue("output_flag", False)
    hs.setOptionValue("solver", "ipm")
    hs.setOptionValue("run_crossover", "off")
    hs.setOptionValue("threads", 1)
    lp = highspy.HighsLp()
    lp.num_col_ = n
    lp.num_row_ = r
    lp.col_cost_ = c
    lp.col_lower_ = lb
    lp.col_upper_ = ub
    lp.row_lower_ = rlo
    lp.row_upper_ = rhi
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = a_m.indptr
    lp.a_matrix_.index_ = a_m.indices
    lp.a_matrix_.value_ = a_m.data
    lp.a_matrix_.num_col_ = n
    lp.a_matrix_.num_row_ = r
    hs.passModel(lp)
    hs.run()
    status = hs.modelStatusToString(hs.getModelStatus())
    if status != "Optimal":
        # IPM ohne Crossover endet selten unklar, dann mit Crossover neu
        hs.setOptionValue("run_crossover", "on")
        hs.run()
        status = hs.modelStatusToString(hs.getModelStatus())
    if status != "Optimal":
        raise RuntimeError(f"HiGHS: {status}")
    xv = np.asarray(hs.getSolution().col_value)
    return status, xv, round(time.time() - t0, 1)


def auswerten(m: LP, xv: np.ndarray, a: Annahmen) -> dict[str, Any]:
    """Leistungen, Fahrpläne und Kosten je Jahr (Mrd. EUR) aus der Lösung eines Zeitraums."""
    c, ik, off, T, jahre = m.c, m.ik, m.off, m.T, m.jahre
    aus: dict[str, Any] = {"jahre": jahre}
    aus["kap"] = {name: float(xv[ik[name]]) for name in KAP}
    aus["std"] = {name: xv[off[name] : off[name] + T] for name in STD}
    # Kosten je Jahr in Mrd. EUR
    aus["kosten"] = {name: float(c[ik[name]] * xv[ik[name]]) / jahre for name in KAP}
    aus["kosten"]["fossil"] = (
        float(c[off["fossil"] : off["fossil"] + T] @ aus["std"]["fossil"]) / jahre
    )
    aus["kosten"]["waerme_erloes"] = (
        float(c[off["waerme"] : off["waerme"] + T] @ aus["std"]["waerme"]) / jahre
    )
    aus["kosten"]["biomethan_fix"] = a.bio_fix_mrd_eur_a
    aus["kosten_gesamt"] = float(c @ xv[: len(c)]) / jahre + a.bio_fix_mrd_eur_a
    return aus
