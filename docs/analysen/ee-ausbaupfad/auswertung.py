"""Faktor 3,5 und kostengünstiger Ausbaupfad für Wind, PV und Batteriespeicher.

Baut auf ../ee-vollversorgung-speicher auf (Daten, Funktionen und Cache von dort). Rechnung für
Deutschland allein, stündlich, Last wie 2025.

Aufruf aus dem Wurzelverzeichnis des Repositories (Cache wie in der Hauptanalyse):
    uv run --no-project --with pandas --with numpy --with scipy --with highspy \
        --with matplotlib --with pyyaml \
        python docs/analysen/ee-ausbaupfad/auswertung.py --cache /tmp/eev
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml  # type: ignore[import-untyped,unused-ignore]

HIER = Path(__file__).resolve().parent
JOB_PFAD = HIER / "job.yaml"
JOB: dict[str, Any] = yaml.safe_load(JOB_PFAD.read_text())
_spec = importlib.util.spec_from_file_location(
    "eev", HIER.parent / "ee-vollversorgung-speicher" / "auswertung.py"
)
assert _spec is not None and _spec.loader is not None
h: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(h)
_spec_m = importlib.util.spec_from_file_location("modell", HIER / "modell.py")
assert _spec_m is not None and _spec_m.loader is not None
modell: Any = importlib.util.module_from_spec(_spec_m)
sys.modules["modell"] = modell
_spec_m.loader.exec_module(modell)

ETA = float(h.ETA)
W = math.sqrt(ETA)
JAHRE = [int(j) for j in JOB["inputs"]["energy_charts"]["jahre"]]
F_A = float(JOB["method"]["teil_a"]["faktor"])
MAN: dict[str, Any] = JOB["inputs"]["manual"]
ETA_BHKW = 0.40
BIO_ANTEIL = float(MAN["biogas_anteil_biomasse"])
TECH = ["pv", "wind_onshore", "wind_offshore"]
EC_NAME = {"pv": "Solar", "wind_onshore": "Wind onshore", "wind_offshore": "Wind offshore"}


# --------------------------------------------------------------------------- Kosten


def annuitaet(i: float, n: int) -> float:
    return i / (1 - (1 + i) ** -n)


def kostensaetze(e_batt: float = 55.0) -> dict[str, float]:
    """Jährliche Kosten in EUR je kW bzw. kWh (real, 2035) für Wind, PV und Batterie (Teil A)."""
    ise = JOB["inputs"]["manual"]["ise_2024"]
    n, i, o = ise["lebensdauer_a"], ise["wacc_real"], ise["opex_fix_eur_kw_a"]
    capex = {"pv": 650.0, "wind_onshore": 1450.0, "wind_offshore": 2500.0}
    k = {t: capex[t] * annuitaet(i[t], n[t]) + o[t] for t in capex}
    k["batterie_kwh"] = e_batt * (annuitaet(i["batterie"], n["batterie"]) + 0.015)
    return k


def lp_parameter(e_batt: float = 55.0, elektrolyse: float = 900.0) -> dict[str, dict[str, float]]:
    """CAPEX (EUR/kW bzw. EUR/kWh), Zins, Lebensdauer und OPEX je Baustein für modell.py."""
    ise = JOB["inputs"]["manual"]["ise_2024"]
    n, i, o = ise["lebensdauer_a"], ise["wacc_real"], ise["opex_fix_eur_kw_a"]
    p: dict[str, dict[str, float]] = {
        "pv": {"capex": 650.0, "zins": i["pv"], "jahre": n["pv"], "opex_fix": o["pv"]},
        "wind_onshore": {"capex": 1450.0, "zins": i["wind_onshore"], "jahre": n["wind_onshore"],
                         "opex_fix": o["wind_onshore"]},
        "wind_offshore": {"capex": 2500.0, "zins": i["wind_offshore"],
                          "jahre": n["wind_offshore"], "opex_fix": o["wind_offshore"]},
        "batt_e": {"capex": e_batt, "zins": i["batterie"], "jahre": n["batterie"],
                   "opex_anteil": 0.015},
        "batt_p": {"capex": 100.0, "zins": i["batterie"], "jahre": n["batterie"],
                   "opex_anteil": 0.015},
        "elektrolyse": {"capex": elektrolyse, "zins": 0.06, "jahre": 20, "opex_anteil": 0.03},
        "h2_speicher": {"capex": 0.0, "zins": 0.06, "jahre": 40,
                        "opex_fix": float(MAN["h2_kaverne_eur_kwh_a"])},
        "waerme": {"capex": 150.0, "zins": 0.06, "jahre": 20, "opex_anteil": 0.02},
        "bhkw": {"capex": float(MAN["bhkw_flex_eur_kw_el"]), "zins": 0.06, "jahre": 15},
        # in den Varianten abgeschaltet
        "h2_gt": {"capex": 800.0, "zins": 0.069, "jahre": 30},
        "h2_gud": {"capex": 1700.0, "zins": 0.069, "jahre": 30},
        "h2_absatz": {"capex": 0.0, "zins": 0.06, "jahre": 20},
    }  # fmt: skip
    return p


def biomethan_fix(zufluss_gw: float, eur_kw_gas: float = 2000.0) -> float:
    """Mrd. EUR je Jahr für Aufbereitung und Einspeisung des Biogases (Zufluss als Strom)."""
    gas_kw = zufluss_gw / ETA_BHKW * 1e6
    return gas_kw * eur_kw_gas * (annuitaet(0.06, 20) + 0.03) / 1e9


# --------------------------------------------------------------------------- Simulation


def speicher_min(u: np.ndarray) -> float:
    """Kleinster Speicher (GWh) ohne Defizit, zyklisch (Sequent-Peak über zwei Jahre)."""
    g = np.where(u > 0, u * W, u / W)
    if g.sum() < 0:
        return math.inf
    k = 0.0
    kmax = 0.0
    for x in np.concatenate([g, g]).tolist():
        k -= x
        if k < 0.0:
            k = 0.0
        elif k > kmax:
            kmax = k
    return kmax


def betrieb(u: np.ndarray, e: float) -> dict[str, float]:
    """Greedy-Betrieb mit Speicher e (GWh), zweiter von zwei Jahresdurchläufen (Start voll)."""
    soc = e
    erg: dict[str, float] = {}
    ul = u.tolist()
    for durchlauf in range(2):
        rest = rest_max = abr = lade_max = entl_max = laden = 0.0
        for x in ul:
            if x > 0:
                neu = min(e, soc + x * W)
                p = (neu - soc) / W
                laden += p
                abr += x - p
                if p > lade_max:
                    lade_max = p
            else:
                neu = max(soc + x / W, 0.0)
                p = (soc - neu) * W
                if p > entl_max:
                    entl_max = p
                fehlt = -x - p
                if fehlt > 1e-9:
                    rest += fehlt
                    if fehlt > rest_max:
                        rest_max = fehlt
            soc = neu
        if durchlauf == 1:
            erg = {"rest_gwh": rest, "rest_gw_max": rest_max, "abregelung_gwh": abr,
                   "lade_gw_max": lade_max, "entlade_gw_max": entl_max,
                   "laden_gwh": laden}  # fmt: skip
    return erg


class Wetter:
    """Erzeugung je GW installierter Leistung und Last eines Jahres."""

    def __init__(self, land: Any) -> None:
        self.jahr = int(land.index[0].tz_convert(h.TZ).year)
        self.last = np.asarray(land.last, dtype=float)
        self.fest = np.asarray(land.fest, dtype=float)
        self.je_gw = {
            "pv": land.solar / land.kap["Solar"],
            "wind_onshore": land.wind_on / land.kap["Wind onshore"],
            "wind_offshore": land.wind_off / land.kap["Wind offshore"],
        }

    def u(self, gw: dict[str, float]) -> np.ndarray:
        erz = self.fest + sum(gw[t] * self.je_gw[t] for t in TECH)
        return np.asarray(erz - self.last, dtype=float)


def park(k25: dict[str, float], fw: float, fp: float) -> dict[str, float]:
    return {"pv": fp * k25["pv"], "wind_onshore": fw * k25["wind_onshore"],
            "wind_offshore": fw * k25["wind_offshore"]}  # fmt: skip


# --------------------------------------------------------------------------- Teile


def teil_a(wetter: list[Wetter], k25: dict[str, float], tab: Path) -> dict[int, float]:
    gw = park(k25, F_A, F_A)
    zeilen = []
    e_min: dict[int, float] = {}
    for wx in wetter:
        u = wx.u(gw)
        e = speicher_min(u)
        e_min[wx.jahr] = e
        b = betrieb(u, e)
        erz = float((u + wx.last).sum())
        wp = float(sum(gw[t] * wx.je_gw[t].sum() for t in TECH))
        zeilen.append({
            "wetterjahr": wx.jahr, "faktor": F_A, "wind_pv_gw": round(sum(gw.values()), 1),
            "wind_pv_twh": round(wp / 1000, 1), "erzeugung_twh": round(erz / 1000, 1),
            "last_twh": round(wx.last.sum() / 1000, 1),
            "speicher_twh": round(e / 1000, 2),
            "speicher_tage": round(e / (wx.last.mean() * 24), 2),
            "lade_gw_max": round(b["lade_gw_max"], 1),
            "entlade_gw_max": round(b["entlade_gw_max"], 1),
            "abregelung_twh": round(b["abregelung_gwh"] / 1000, 1),
            "abregelung_anteil_wind_pv": round(b["abregelung_gwh"] / wp, 3),
            "vollzyklen": round(b["laden_gwh"] * W / e, 1) if e > 0 else None,
            "invest_na_ion_mrd_eur": round(e * 1e6 * 55 / 1e9, 1),
        })  # fmt: skip
    pd.DataFrame(zeilen).to_csv(tab / "faktor_3_5_wetterjahre.csv", index=False)
    print(pd.DataFrame(zeilen).to_string(), flush=True)
    return e_min


def teil_a_okt_nov(cache: Path, de: Any, e_2025: float, e_rob: float, tab: Path, gra: Path) -> None:
    df = h.lade_okt_nov(cache)
    dt_h = 0.25
    for t in TECH:
        df[EC_NAME[t]] = df[EC_NAME[t]] * F_A * de.kap[EC_NAME[t]] / de.kap_heute[EC_NAME[t]]
    out = pd.DataFrame(index=df.index)
    for name, quelle in h.EC_QUELLE.items():
        out[name] = df[quelle]
    out["last"] = df["Load"]
    ee = out[list(h.EC_QUELLE)].sum(axis=1).to_numpy()
    u = ee - out["last"].to_numpy()
    zeilen = []
    plaene = {}
    for name, e in (("speicher_2025", e_2025), ("speicher_robust", e_rob)):
        plan = h.speicher_fahrplan(u, e, ETA, dt_h, e)
        plaene[name] = plan
        i = int(np.argmin(plan["soc"]))
        zeilen.append({
            "speicher": name, "speicher_twh": round(e / 1000, 2),
            "ee_twh": round(float(ee.sum()) * dt_h / 1000, 1),
            "last_twh": round(float(out["last"].sum()) * dt_h / 1000, 1),
            "ungedeckt_twh": round(float(plan["fehlt"].sum()) * dt_h / 1000, 3),
            "ladestand_min_anteil": round(float(plan["soc"][i]) / e, 3),
            "ladestand_min_zeit": str(out.index[i].tz_convert(h.TZ)),
            "ladestand_ende_anteil": round(float(plan["soc"][-1]) / e, 3),
            "lade_gw_max": round(float(plan["laden"].max()), 1),
            "entlade_gw_max": round(float(plan["entladen"].max()), 1),
            "abregelung_twh": round(float(plan["abregelung"].sum()) * dt_h / 1000, 1),
        })  # fmt: skip
    pd.DataFrame(zeilen).to_csv(tab / "faktor_3_5_okt_nov.csv", index=False)
    print(pd.DataFrame(zeilen).to_string(), flush=True)
    h.ec_diagramm(
        out, plaene["speicher_2025"], e_2025,
        "Oktober und November 2026 mit Faktor 3,5",
        f"Wind und PV 3,5 x Leistung 2025, Batterie {e_2025 / 1000:.1f} TWh "
        "(kleinster Speicher für 2025), Wirkungsgrad 86 %",
        gra / "faktor_3_5_okt_nov.png", 7,
    )  # fmt: skip


def speicher_ueber_faktor(
    wetter: list[Wetter], k25: dict[str, float], tab: Path, gra: Path
) -> None:
    fs = [round(x, 2) for x in np.arange(2.0, 6.01, 0.1)]
    zeilen = []
    for f in fs:
        z: dict[str, Any] = {"faktor": f}
        for wx in wetter:
            z[f"speicher_twh_{wx.jahr}"] = round(speicher_min(wx.u(park(k25, f, f))) / 1000, 3)
        z["speicher_twh_robust"] = max(z[f"speicher_twh_{wx.jahr}"] for wx in wetter)
        zeilen.append(z)
    d = pd.DataFrame(zeilen).replace([np.inf], np.nan)
    d.to_csv(tab / "speicher_ueber_faktor.csv", index=False)
    fig, ax = plt.subplots(figsize=(9, 5))
    for wx in wetter:
        ax.plot(d.faktor, d[f"speicher_twh_{wx.jahr}"], lw=1.2, label=str(wx.jahr),
                color="#1f4e79" if wx.jahr == 2025 else None)  # fmt: skip
    ax.plot(d.faktor, d.speicher_twh_robust, color="black", lw=2.2, ls="--",
            label="alle Wetterjahre (größter)")  # fmt: skip
    ax.set_yscale("log")
    ax.set_ylim(0.3, 300)
    for f, txt in ((2.661, "2,66 (Hauptanalyse)"), (F_A, "3,5")):
        ax.axvline(f, color="grey", lw=0.8, ls=":")
        ax.text(f + 0.03, 200, txt, fontsize=9, color="grey")
    ax.axhline(8.93, color="#c0504d", lw=0.8)
    ax.text(5.0, 9.6, "1 Woche = 8,9 TWh", color="#c0504d", fontsize=9)
    ax.set_xlabel("Faktor auf Wind und PV (Leistung 2025, Mix wie 2025)")
    ax.set_ylabel("nötiger Speicher (TWh, log)")
    ax.set_title("Kleinster Speicher für 100 % Erneuerbare, Deutschland allein")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=9)
    fig.tight_layout()
    fig.savefig(gra / "speicher_ueber_faktor.png", dpi=150)
    plt.close(fig)


# ----------------------------------------------------------------- Kostenmodell (Teil B, C)

BESTAND: dict[str, float] = {}  # Leistung Ende 2026 (GW), in main gesetzt
OBERGRENZE = {"pv": 1000.0, "wind_onshore": 200.0, "wind_offshore": 70.0}
# Monatsanteile der Heizgradtage (Deutschland, langjährig, gerundet)
HEIZ_MONAT = np.array([18, 15.5, 13, 8.5, 4, 1, 0.5, 0.5, 2.5, 7.5, 12, 17]) / 100
H2_STUFEN = {"h2_55": 55.0, "h2_265": 265.0, "h2_388": 388.0, "h2_565": 565.0}


class Fall:
    """Stündliche Zeitreihen für das Kostenmodell über ein oder mehrere Wetterjahre."""

    def __init__(self, laender: dict[int, Any], jahre: list[int], cache: Path,
                 elektr: float = 0.0) -> None:  # fmt: skip
        ws = [Wetter(laender[j]) for j in jahre]
        self.jahre = jahre
        self.profile = {t: np.concatenate([np.asarray(w.je_gw[t], dtype=float) for w in ws])
                        for t in TECH}  # fmt: skip
        bio = []
        for j in jahre:
            b = h.lade_public_power(cache, "de", j)["Biomass"].fillna(0.0).clip(lower=0.0)
            b = np.asarray(b, dtype=float)
            assert len(b) == len(laender[j].last), "Biomasse-Reihe passt nicht zur Last"
            bio.append(b)
        self.bio_flex = BIO_ANTEIL * np.concatenate(bio)
        self.fest_voll = np.concatenate([w.fest for w in ws])
        self.fest_ohne_bio = self.fest_voll - self.bio_flex
        self.zufluss = float(self.bio_flex.mean())
        idx = pd.DatetimeIndex(np.concatenate([laender[j].index.tz_convert(h.TZ) for j in jahre]))
        self.index = idx
        last = np.concatenate([w.last for w in ws])
        self.elektr = elektr
        mon = idx.month.to_numpy() - 1
        jahr_m = idx.year.to_numpy() * 12 + mon
        _, inv_m, n_m = np.unique(jahr_m, return_inverse=True, return_counts=True)
        n_j = len(idx) / len(jahre)
        wp_gwh = 1000.0 * MAN["elektrifizierung_twh"]["waermepumpen"]
        wp = wp_gwh * (0.85 * HEIZ_MONAT[mon] / n_m[inv_m] + 0.15 / n_j)
        self.wp = elektr * wp
        self.last = last + self.wp
        tag = idx.year.to_numpy() * 1000 + idx.day_of_year.to_numpy()
        _, self.tag = np.unique(tag, return_inverse=True)
        n_tage = int(self.tag.max()) + 1
        bev_gwh = 1000.0 * MAN["elektrifizierung_twh"]["e_autos"] * elektr * len(jahre)
        self.bev_tag_gwh = np.full(n_tage, bev_gwh / n_tage)

    def last_twh_a(self) -> float:
        return float(self.last.sum() + self.bev_tag_gwh.sum()) / 1000 / len(self.jahre)


def annahmen(fall: Fall, variante: str, *, e_batt: float = 55.0, el: float = 900.0,
             h2_wert: float = 120.0, bio_eur: float = 2000.0, waerme: bool = True,
             off_max: float = 70.0, h2_ziel_twh: float | None = None,
             fossil_eur: float = 0.0, fossil_gw: float = 0.0,
             unter: dict[str, float] | None = None, reversibel: bool = False,
             rsoc_eur: float = 2500.0) -> tuple[Any, np.ndarray]:  # fmt: skip
    """Annahmen für modell.loese und die feste Erzeugung (mit oder ohne Biogas)."""
    par = lp_parameter(e_batt, el)
    rev = MAN["reversible_festoxid"]
    if reversibel:
        par["bhkw"] = {"capex": rsoc_eur, "zins": 0.06, "jahre": 15, "opex_anteil": 0.03}
    k = modell.kostensaetze(par)
    u = dict(BESTAND) | (unter or {})
    o = dict(OBERGRENZE) | {"wind_offshore": off_max}
    aus: tuple[str, ...] = ("h2_gt", "h2_gud")
    fest = fall.fest_ohne_bio
    zufluss = fall.zufluss
    if variante == "nur_batterie":
        aus += ("elektrolyse", "h2_speicher", "h2_absatz", "waerme", "bhkw")
        fest = fall.fest_voll
        zufluss = 0.0
    elif variante == "biomethan":
        aus += ("elektrolyse", "h2_speicher", "h2_absatz", "waerme")
    if not waerme:
        aus += ("waerme",)
    if zufluss > 0 and not reversibel:
        u.setdefault("bhkw", float(MAN["biogas_bhkw_bestand_gw"]))
    gas = zufluss / ETA_BHKW  # Biogas als Gasleistung (Heizwert)
    h2_max = 100e3 / 8760
    if h2_ziel_twh is not None:
        h2_wert = 0.0
        h2_max = h2_ziel_twh * 1e3 / 8760
        u["h2_absatz"] = h2_max
    elektr = fall.elektr > 0
    a = modell.Annahmen(
        kosten=k, wert_h2=h2_wert, h2_absatz_max_gw=h2_max, fossil_eur_mwh=fossil_eur,
        fossil_max_gw=fossil_gw, untergrenze=u, obergrenze=o, aus=aus,
        bio_zufluss_gw=gas,
        eta_bhkw=float(rev["eta_strom"]) if reversibel else ETA_BHKW,
        p2g=reversibel,
        eta_p2g=float(rev["eta_methan"]),
        p2g_methan_max_gwh_a=gas * 8760 * float(rev["co2_je_ch4"]),
        bio_fix_mrd_eur_a=biomethan_fix(zufluss, bio_eur) if zufluss else 0.0,
        bev_tag=fall.tag if elektr else None, bev_tag_gwh=fall.bev_tag_gwh if elektr else None,
        bev_max_gw=100.0,
        # Strafkosten machen das LP immer lösbar; das Innere-Punkte-Verfahren meldete bei festem
        # Wasserstoffabsatz sonst fälschlich "Infeasible" (mit Schlupf: null ungedeckt)
        ungedeckt_eur_mwh=10000.0,
    )  # fmt: skip
    return a, fest


def rechne(fall: Fall, variante: str, **kw: Any) -> dict[str, Any]:
    a, fest = annahmen(fall, variante, **kw)
    r: dict[str, Any] = modell.loese(fall.profile, fall.last, fest, a)
    r["annahmen"] = a
    return r


def zeile(name: str, fall: Fall, r: dict[str, Any], **extra: Any) -> dict[str, Any]:
    n = len(fall.jahre)
    kp, sd, ko = r["kap"], r["std"], r["kosten"]
    last = fall.last_twh_a()
    el_twh = float(sd["el"].sum()) / 1000 / n
    erloes = ko["waerme_erloes"] + ko["h2_absatz"]
    wp = sum(kp[t] * fall.profile[t].sum() for t in TECH) / 1000 / n
    return {
        "variante": name, "status": r["status"], **extra,
        "wetterjahre": f"{fall.jahre[0]}-{fall.jahre[-1]}" if n > 1 else str(fall.jahre[0]),
        "last_twh": round(last, 1),
        "pv_gw": round(kp["pv"], 1), "wind_onshore_gw": round(kp["wind_onshore"], 1),
        "wind_offshore_gw": round(kp["wind_offshore"], 1),
        "wind_pv_gw": round(sum(kp[t] for t in TECH), 1), "wind_pv_twh": round(wp, 1),
        "batterie_twh": round(kp["batt_e"] / 1000, 3), "batterie_gw": round(kp["batt_p"], 1),
        "bhkw_gw": round(kp["bhkw"], 1),
        "biomethan_strom_twh": round(float(sd["bio"].sum()) / 1000 / n, 1),
        "strom_zu_methan_twh": round(float(sd["p2g"].sum()) / 1000 / n, 1),
        "gasnetz_hub_twh": round(float(sd["gasnetz"].max() - sd["gasnetz"].min()) / 1000, 1),
        "elektrolyse_gw": round(kp["elektrolyse"], 1),
        "elektrolyse_vlh": (
            round(el_twh * 1000 / kp["elektrolyse"]) if kp["elektrolyse"] > 0.1 else None),
        "h2_twh": round(el_twh * modell.Annahmen(kosten={}).eta_el, 1),
        "h2_speicher_twh": round(kp["h2_speicher"] / 1000, 1),
        "waerme_gw": round(kp["waerme"], 1),
        "waerme_twh": round(float(sd["waerme"].sum()) / 1000 / n, 1),
        "abregelung_twh": round(float(sd["abregelung"].sum()) / 1000 / n, 1),
        "fossil_twh": round(float(sd["fossil"].sum()) / 1000 / n, 1),
        "ungedeckt_twh": round(float(sd["ungedeckt"].sum()) / 1000 / n, 3),
        "fossil_gw_max": round(float(sd["fossil"].max()), 1),
        "kosten_mrd_eur_a": round(r["kosten_gesamt"], 1),
        "erloese_mrd_eur_a": round(-erloes, 1),
        "kosten_brutto_mrd_eur_a": round(r["kosten_gesamt"] - erloes, 1),
        "kosten_eur_mwh_last": round(r["kosten_gesamt"] * 1e9 / (last * 1e6), 1),
        "invest_batterie_mrd_eur": round(kp["batt_e"] * 1e6 * 55 / 1e9, 0),
        "rechenzeit_s": r["sekunden"],
    }  # fmt: skip


def _lauf(auftrag: tuple[str, list[int], float, dict[str, Any], str]) -> dict[str, Any]:
    """Ein LP in einem eigenen Prozess (für den Pool)."""
    name, jahre, elektr, kw, variante = auftrag
    fall = Fall(_POOL["laender"], jahre, _POOL["cache"], elektr)
    try:
        r = rechne(fall, variante, **kw)
    except RuntimeError as e:  # z. B. Wasserstoffziel innerhalb der Flächengrenzen unerreichbar
        print(name, kw, "keine Lösung:", e, flush=True)
        return {"variante": name, **kw, "status": str(e)}
    z = zeile(name, fall, r, **{k: v for k, v in kw.items() if k != "unter"})
    if name in ("hauptvariante", "elektrifiziert"):
        z["_std"] = {k: r["std"][k] for k in ("laden", "entladen", "soc", "el", "waerme", "bio",
                                              "abregelung", "bev", "p2g")}  # fmt: skip
        z["_kap"] = r["kap"]
        z["_index"] = fall.index
        z["_last"] = fall.last
        z["_fest"] = fall.fest_ohne_bio
        z["_prof"] = {t: fall.profile[t] for t in TECH}
    print(name, kw, r["sekunden"], "s", round(r["kosten_gesamt"], 1), flush=True)
    return z


_POOL: dict[str, Any] = {}


def _init(laender: dict[int, Any], cache: Path, bestand: dict[str, float]) -> None:
    _POOL["laender"] = laender
    _POOL["cache"] = cache
    BESTAND.update(bestand)


def teil_b(
    laender: dict[int, Any], cache: Path, tab: Path, gra: Path, prozesse: int
) -> pd.DataFrame:
    from multiprocessing import get_context

    alle = JAHRE
    # lange Läufe (Elektrifizierung, fünf Wetterjahre) zuerst
    auftraege: list[tuple[str, list[int], float, dict[str, Any], str]] = [
        (f"elektrifiziert_{name}", alle, 1.0, {"h2_ziel_twh": ziel}, "hauptvariante")
        for name, ziel in reversed(H2_STUFEN.items())
    ]
    auftraege += [
        ("elektrifiziert", alle, 1.0, {}, "hauptvariante"),
        ("reversibel", alle, 1.0, {"reversibel": True}, "hauptvariante"),
        ("hauptvariante", alle, 0.0, {}, "hauptvariante"),
        ("biomethan", alle, 0.0, {}, "biomethan"),
        ("nur_batterie", alle, 0.0, {}, "nur_batterie"),
    ]
    sens: list[tuple[str, dict[str, Any]]] = [
        ("basis", {}), ("batterie_44", {"e_batt": 44.0}), ("batterie_65", {"e_batt": 65.0}),
        ("h2_wert_80", {"h2_wert": 80.0}), ("h2_wert_160", {"h2_wert": 160.0}),
        ("elektrolyse_600", {"el": 600.0}), ("elektrolyse_1300", {"el": 1300.0}),
        ("biomethan_1500", {"bio_eur": 1500.0}), ("biomethan_4000", {"bio_eur": 4000.0}),
        ("ohne_prozesswaerme", {"waerme": False}), ("see_max_40", {"off_max": 40.0}),
        ("reversibel_1500", {"reversibel": True, "rsoc_eur": 1500.0}),
        ("reversibel_2500", {"reversibel": True, "rsoc_eur": 2500.0}),
        ("reversibel_4000", {"reversibel": True, "rsoc_eur": 4000.0}),
    ]  # fmt: skip
    for name, kw in sens:
        auftraege.append((f"sens_{name}", [2025], 1.0, kw, "hauptvariante"))
    ctx = get_context("fork")
    with ctx.Pool(prozesse, initializer=_init, initargs=(laender, cache, dict(BESTAND))) as pool:
        erg = pool.map(_lauf, auftraege, chunksize=1)
    haupt = [z for z in erg if not z["variante"].startswith("sens_")]
    d = pd.DataFrame([{k: v for k, v in z.items() if not k.startswith("_")} for z in haupt])
    d.to_csv(tab / "kostenoptimum.csv", index=False)
    s = pd.DataFrame([{k: v for k, v in z.items() if not k.startswith("_")}
                      for z in erg if z["variante"].startswith("sens_")])  # fmt: skip
    s["variante"] = s["variante"].str.removeprefix("sens_")
    s.to_csv(tab / "sensitivitaeten.csv", index=False)
    print(d.to_string(), flush=True)
    print(s.to_string(), flush=True)
    _bild_kostenoptimum(d, gra)
    hv = next(z for z in erg if z["variante"] == "elektrifiziert")
    _bild_fahrplan(hv, gra)
    return d


def _bild_kostenoptimum(d: pd.DataFrame, gra: Path) -> None:
    namen = {"nur_batterie": "nur Batterie", "biomethan": "+ Biomethan\nim Gasnetz",
             "hauptvariante": "+ Elektrolyse\nund Prozesswärme", "elektrifiziert":
             "+ E-Autos und\nWärmepumpen", "elektrifiziert_h2_55": "+ H2 55 TWh",
             "reversibel": "+ reversible\nBiogasanlagen",
             "elektrifiziert_h2_265": "+ H2 265 TWh", "elektrifiziert_h2_388": "+ H2 388 TWh",
             "elektrifiziert_h2_565": "+ H2 565 TWh"}  # fmt: skip
    d = d.set_index("variante").loc[[n for n in namen if n in set(d.variante)]]
    x = np.arange(len(d))
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True,
                                  gridspec_kw={"height_ratios": [1.4, 1]})  # fmt: skip
    unten = np.zeros(len(d))
    for spalte, farbe, lab in (("pv_gw", "#ffd27f", "PV"),
                               ("wind_onshore_gw", "#9fc5a0", "Wind an Land"),
                               ("wind_offshore_gw", "#4f8a6b", "Wind auf See")):  # fmt: skip
        ax.bar(x, d[spalte], bottom=unten, color=farbe, label=lab)
        unten += d[spalte].to_numpy()
    ax.bar(x + 0.3, d["elektrolyse_gw"], width=0.2, color="#7aa6d6", label="Elektrolyse")
    ax.bar(x - 0.3, d["bhkw_gw"], width=0.2, color="#3daf6a", label="BHKW (Biomethan)")
    for i, (_, r) in enumerate(d.iterrows()):
        ax.text(i, unten[i] + 10, f"{r.kosten_eur_mwh_last:.0f} EUR/MWh", ha="center", fontsize=8)
    ax.set_ylabel("Leistung (GW)")
    ax.legend(fontsize=8, loc="upper left", ncol=2)
    ax.grid(alpha=0.3, axis="y")
    ax.set_title("Kostenoptimum ohne Gaskraftwerke, alle Wetterjahre 2021-2025")
    ax2.bar(x, d["batterie_twh"], color="#3a7dc0", label="Batteriespeicher (TWh)")
    ax2.set_ylabel("Batterie (TWh)")
    ax3 = ax2.twinx()
    ax3.plot(x, d["h2_twh"], "o-", color="#c0504d", label="Wasserstoff (TWh je Jahr)")
    ax3.plot(x, d["abregelung_twh"], "s--", color="grey", label="Abregelung (TWh je Jahr)")
    ax3.set_ylabel("TWh je Jahr")
    h1, l1 = ax2.get_legend_handles_labels()
    h2_, l2 = ax3.get_legend_handles_labels()
    ax2.legend(h1 + h2_, l1 + l2, fontsize=8, loc="upper left")
    ax2.set_xticks(x, list(namen[n] for n in d.index), fontsize=8)
    ax2.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(gra / "kostenoptimum.png", dpi=150)
    plt.close(fig)


def _bild_fahrplan(z: dict[str, Any], gra: Path) -> None:
    """Drei Wochen um den niedrigsten Batteriestand der Variante mit Elektrifizierung."""
    sd, kp, idx = z["_std"], z["_kap"], z["_index"]
    i0 = int(np.argmin(sd["soc"]))
    a, b = max(0, i0 - 14 * 24), min(len(idx), i0 + 7 * 24)
    sl = slice(a, b)
    t = idx[sl]
    wind = sum(kp[k] * z["_prof"][k][sl] for k in ("wind_onshore", "wind_offshore"))
    pv = kp["pv"] * z["_prof"]["pv"][sl]
    fest = z["_fest"][sl]
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True,
                                  gridspec_kw={"height_ratios": [2, 1]})  # fmt: skip
    ax.stackplot(t, fest, sd["bio"][sl], wind, pv, sd["entladen"][sl],
                 colors=["#8c6d3f", "#3daf6a", "#4f8a6b", "#ffd27f", "#3a7dc0"],
                 labels=["Wasser, Rest-Biomasse", "BHKW (Biomethan)", "Wind", "PV",
                         "Batterie"])  # fmt: skip
    verbrauch = z["_last"][sl] + sd["bev"][sl]
    ax.plot(t, verbrauch, color="black", lw=1.2, label="Last inkl. Wärmepumpen und E-Autos")
    ax.plot(t, verbrauch + sd["laden"][sl] + sd["el"][sl] + sd["waerme"][sl], color="#c0504d",
            lw=0.8, label="+ Laden, Elektrolyse, Prozesswärme")  # fmt: skip
    ax.set_ylim(0, float(np.percentile(verbrauch, 99)) * 2.2)
    ax.set_ylabel("GW")
    ax.legend(fontsize=8, loc="upper left", ncol=2)
    ax.grid(alpha=0.3)
    ax.set_title("Kritische Wochen im Kostenoptimum mit Elektrifizierung (Wetter "
                 f"{t[0]:%d.%m.%Y} bis {t[-1]:%d.%m.%Y})")  # fmt: skip
    ax2.plot(t, sd["soc"][sl] / 1000, color="#3a7dc0", label="Batterie (TWh)")
    ax2.set_ylabel("Batterie (TWh)")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(gra / "fahrplan_winter.png", dpi=150)
    plt.close(fig)


def teil_c(laender: dict[int, Any], cache: Path, tab: Path, gra: Path) -> pd.DataFrame:
    tc = JOB["method"]["teil_c"]
    stuetz = {2030: (0.25, 108.0, 100.0), 2035: (0.50, 124.0, 100.0), 2040: (0.75, 140.0, 100.0),
              2045: (1.00, 0.0, 0.0)}  # fmt: skip
    assert "2045" in tc["fossil"]
    eeg = MAN["eeg_ziele_gw"]
    unter: dict[str, float] = {}
    zeilen = []
    for jahr, (el_anteil, f_eur, f_gw) in stuetz.items():
        fall = Fall(laender, [2025], cache, el_anteil)
        r = rechne(fall, "hauptvariante", fossil_eur=f_eur, fossil_gw=f_gw, unter=unter)
        z = zeile(str(jahr), fall, r, elektrifizierung=el_anteil, fossil_eur_mwh=f_eur)
        z["jahr"] = jahr
        if jahr in eeg:
            for t in TECH:
                z[f"eeg_{t}_gw"] = float(eeg[jahr][t])
        zeilen.append(z)
        print(jahr, r["sekunden"], "s", flush=True)
        unter = {k: v for k, v in r["kap"].items()
                 if k in ("pv", "wind_onshore", "wind_offshore", "batt_e", "batt_p", "elektrolyse",
                          "waerme", "bhkw", "h2_speicher")}  # fmt: skip
        unter = {k: v * 0.999 for k, v in unter.items()}
    d = pd.DataFrame(zeilen)
    d.insert(0, "jahr", d.pop("jahr"))
    d.to_csv(tab / "pfad.csv", index=False)
    print(d.to_string(), flush=True)
    _bild_pfad(d, gra)
    return d


def _bild_pfad(d: pd.DataFrame, gra: Path) -> None:
    jahre = [2026, *d.jahr.tolist()]
    pv = [BESTAND["pv"], *d.pv_gw]
    on = [BESTAND["wind_onshore"], *d.wind_onshore_gw]
    off = [BESTAND["wind_offshore"], *d.wind_offshore_gw]
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(10, 7.5), sharex=True,
                                  gridspec_kw={"height_ratios": [1.3, 1]})  # fmt: skip
    ax.stackplot(jahre, pv, on, off, colors=["#ffd27f", "#9fc5a0", "#4f8a6b"],
                 labels=["PV", "Wind an Land", "Wind auf See"])  # fmt: skip
    for jahr in (2030, 2035):
        r = d[d.jahr == jahr].iloc[0]
        s = r["eeg_pv_gw"] + r["eeg_wind_onshore_gw"] + r["eeg_wind_offshore_gw"]
        ax.plot([jahr], [s], "k*", ms=12)
        ax.text(jahr + 0.3, s, "EEG-Ziel", fontsize=8)
    ax.set_ylabel("installierte Leistung (GW)")
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(alpha=0.3)
    ax.set_title("Kostengünstiger Ausbaupfad ohne neue Gaskraftwerke (Wetter 2025)")
    w = 0.9
    ax2.bar(np.array(d.jahr) - w, d.batterie_twh * 10, width=w, color="#3a7dc0",
            label="Batterie (TWh x 10)")  # fmt: skip
    ax2.bar(np.array(d.jahr), d.elektrolyse_gw, width=w, color="#7aa6d6", label="Elektrolyse (GW)")
    ax2.bar(np.array(d.jahr) + w, d.fossil_twh, width=w, color="#7f7f7f",
            label="Strom aus Bestandskraftwerken fossil (TWh)")  # fmt: skip
    ax2.legend(fontsize=8, loc="upper left")
    ax2.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(gra / "pfad.png", dpi=150)
    plt.close(fig)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--prozesse", type=int, default=3, help="parallele LPs in Teil B")
    ap.add_argument("--nur", choices=["a", "b", "c"], default=None, help="nur einen Teil rechnen")
    args = ap.parse_args()
    gestartet = datetime.now(UTC)
    tab = HIER / "tabellen"
    gra = HIER / "grafiken"
    tab.mkdir(exist_ok=True)
    gra.mkdir(exist_ok=True)

    laender = {j: h.Land(args.cache, "de", j) for j in JAHRE}
    de = laender[2025]
    wetter = [Wetter(laender[j]) for j in JAHRE]
    k25 = {t: float(de.kap[EC_NAME[t]]) for t in TECH}
    # Kontrolle gegen Teil 1 der Hauptanalyse (Faktor 2,661 -> 8,93 TWh)
    w25 = wetter[JAHRE.index(2025)]
    kontrolle = speicher_min(w25.u(park(k25, 2.661, 2.661)))
    print("Kontrolle Speicher bei Faktor 2,661:", round(kontrolle, 1), "GWh", flush=True)

    BESTAND.update({t: round(float(de.kap_heute[EC_NAME[t]]), 1) for t in TECH})
    if args.nur in (None, "a"):
        e_min = teil_a(wetter, k25, tab)
        teil_a_okt_nov(args.cache, de, e_min[2025], max(e_min.values()), tab, gra)
        speicher_ueber_faktor(wetter, k25, tab, gra)
    if args.nur in (None, "b"):
        teil_b(laender, args.cache, tab, gra, args.prozesse)
    if args.nur in (None, "c"):
        teil_c(laender, args.cache, tab, gra)
    if args.nur is not None:
        return

    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=HIER)
    cache_dateien = [
        *sorted((args.cache / "ec").glob("public_power_de_*.json")),
        args.cache / "ec" / "installed_power_de.json",
    ]
    info = {
        "job": JOB["id"],
        "job_sha256": sha256(JOB_PFAD),
        "git_commit": commit.stdout.strip() or None,
        "gestartet": gestartet.isoformat(timespec="seconds"),
        "beendet": datetime.now(UTC).isoformat(timespec="seconds"),
        "zeitraum": {"wetterjahre": JAHRE, "okt_nov_2026": "2026-10-01 bis 2026-11-30"},
        "umfang": {"stunden_je_jahr": {str(w.jahr): len(w.last) for w in wetter},
                   "lp_varianten": 7, "lp_sensitivitaeten": 11, "lp_pfad": 4},
        "kontrolle_speicher_gwh_faktor_2_661": round(kontrolle, 1),
        "kostensaetze_eur_kw_a": {k: round(v, 2)
                                  for k, v in modell.kostensaetze(lp_parameter()).items()},
        "bestand_ende_2026_gw": BESTAND,
        "biomethan_zufluss_gw_2025": round(BIO_ANTEIL * float(
            h.lade_public_power(args.cache, "de", 2025)["Biomass"].clip(lower=0).mean()), 2),
        "leistung_2025_gw": {t: round(v, 2) for t, v in k25.items()},
        "fehlend_interpoliert": dict(h.FEHLEND),
        "eingangsdateien_sha256": {p.name: sha256(p) for p in cache_dateien if p.exists()},
        "annahmen": [
            "Faktor je Technik auf die mittlere Leistung 2025, Profile anderer Jahre je GW",
            "Last wie im jeweiligen Wetterjahr; Variante elektrifiziert mit +174 TWh "
            "Wärmepumpen (Monatsprofil) und +113 TWh E-Autos (im Tag frei)",
            "Kosten 2035 real, alle Anlagen mit Neubaukosten bewertet (Ersatz bis 2045)",
            "Teil A: Speicherleistung unbegrenzt; Teil B/C: Batterieleistung mit Kosten",
            "Keine Gaskraftwerke, keine Wasserstoff-Rückverstromung (Vorgabe Auftraggeber)",
            "Biomethan: 73 % des Biomassestroms, konstanter Zufluss, Gasnetz ohne Grenze",
            "Kein Austausch mit Nachbarländern, kein Netzengpass (Kupferplatte)",
            "Vollständige Voraussicht über alle Stunden",
        ],
    }  # fmt: skip
    (tab / "lauf.json").write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
