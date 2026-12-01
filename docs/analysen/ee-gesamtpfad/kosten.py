"""Kosten des Pfads Jahr für Jahr gegen eine fossile Referenz und gegen Importpreise.

Nachtrag zu auswertung.py (job.yaml, method.nachtrag_kosten). Liest die Ergebnisse des
Pfad-LP (tabellen/pfad.csv, energiebilanz.csv) und die Wasserstoff-Stufen aus
../ee-ausbaupfad/tabellen/kostenoptimum.csv, rechnet keine LPs neu. Schreibt
tabellen/kosten_jahr.csv, kosten_summe.csv, wasserstoff_preise.csv, zwei Grafiken und
trägt den Lauf in tabellen/lauf.json nach.

Aufruf aus dem Wurzelverzeichnis des Repositories (nach auswertung.py):
    uv run --no-project --with pandas --with numpy --with matplotlib --with pyyaml \
        python docs/analysen/ee-gesamtpfad/kosten.py
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml  # type: ignore[import-untyped,unused-ignore]

HIER = Path(__file__).resolve().parent
TAB = HIER / "tabellen"
GRA = HIER / "grafiken"
JOB: dict[str, Any] = yaml.safe_load((HIER / "job.yaml").read_text())
NK = JOB["method"]["nachtrag_kosten"]
STUETZ = [2026, *JOB["method"]["stuetzjahre"]]
JAHRE = list(range(2026, 2051))
H2_KWH_KG = 33.33


def interp(werte: list[float]) -> np.ndarray:
    """Linear zwischen den Stützjahren (2026 und 2030 bis 2050) auf alle Jahre."""
    return np.interp(JAHRE, STUETZ, werte)


def ee_bestand_twh(p: pd.DataFrame, b: pd.DataFrame) -> dict[str, float]:
    """Erzeugung des Bestands Ende 2026 aus den Volllaststunden des Pfads (Wetter 2025).

    PV direkt aus 2030, Wind aus den zwei Gleichungen 2030 und 2035 (an Land, auf See).
    Abregelung 2030/2035 (1,3 bzw. 4,3 TWh) ist vernachlässigt.
    """
    p = p.set_index("jahr")
    b = b.set_index("jahr")
    vlh_pv = b.loc[2030, "pv_twh"] / p.loc[2030, "pv_gw"]
    wind = ["wind_onshore_gw", "wind_offshore_gw"]
    m = np.array([[p.loc[j, w] for w in wind] for j in (2030, 2035)])
    on, off = np.linalg.solve(m, [b.loc[2030, "wind_twh"], b.loc[2035, "wind_twh"]])
    best = json.loads((TAB / "lauf.json").read_text())["bestand_ende_2026_gw"]
    return {
        "pv": best["pv"] * vlh_pv,
        "wind_onshore": best["wind_onshore"] * on,
        "wind_offshore": best["wind_offshore"] * off,
        "wasser_rest_biomasse": float(b.loc[2030, "wasser_rest_biomasse_twh"]),
        "biogas": float(NK["mengen"]["biogas_strom_twh"]),
    }


def inland_grenzkosten() -> pd.DataFrame:
    """Mehrkosten je zusätzliche MWh Wasserstoff zwischen den Stufen aus ../ee-ausbaupfad."""
    k = pd.read_csv(HIER.parent / "ee-ausbaupfad" / "tabellen" / "kostenoptimum.csv")
    k = k.set_index("variante")
    stufen = ["elektrifiziert_h2_55", "elektrifiziert_h2_265", "elektrifiziert_h2_388"]
    zeilen = []
    for a, b in pairwise(stufen):
        dk = k.loc[b, "kosten_mrd_eur_a"] - k.loc[a, "kosten_mrd_eur_a"]
        dh = k.loc[b, "h2_twh"] - k.loc[a, "h2_twh"]
        zeilen.append({"von_twh": round(k.loc[a, "h2_twh"]), "bis_twh": round(k.loc[b, "h2_twh"]),
                       "eur_mwh_h2": dk / dh * 1000})  # fmt: skip
    return pd.DataFrame(zeilen)


def rechne() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    p = pd.read_csv(TAB / "pfad.csv")
    b = pd.read_csv(TAB / "energiebilanz.csv")
    me, pr, fa = NK["mengen"], NK["preise"], NK["faktoren"]
    best = ee_bestand_twh(p, b)
    fossil_ref = me["grundlast_twh"] - sum(best.values())

    elektr = interp([0, *p.elektrifizierung])
    h2_rampe = interp([0, *p.h2_ziel_twh]) / max(p.h2_ziel_twh)
    h2_bedarf = h2_rampe * me["h2_aequivalent_voll_twh"]
    h2_inland = interp([0, *p.h2_inland_twh])
    anlagen = interp([0, *p.davon_anlagen])
    biomethan = interp([0, *p.davon_biomethan])
    fossil_pfad = interp([fossil_ref, *b.fossil_twh])
    waerme_pfad = interp([0, *b.prozesswaerme_twh])
    co2_mit = interp([pr["co2_eur_t"]["mit"][2030], *pr["co2_eur_t"]["mit"].values()])
    waerme_brennstoff = elektr * me["waerme_brennstoff_twh"]
    pkw_brennstoff = elektr * float(me["pkw_km"]) * me["pkw_kwh_km"] / 1e9

    zeilen = []
    for szen in pr["gas_eur_mwh"]:
        gas, kraft = pr["gas_eur_mwh"][szen], pr["kraftstoff_eur_mwh"][szen]
        for co2_name in ("ohne", "mit"):
            co2 = co2_mit if co2_name == "mit" else np.zeros(len(JAHRE))
            gas_co2 = gas + co2 * fa["co2_erdgas_t_mwh"]  # EUR je MWh Erdgas mit CO2
            strom = gas_co2 / fa["eta_gaskraftwerk"]
            kessel = gas_co2 / fa["eta_kessel"]
            grau = gas_co2 / fa["eta_dampfreformer"] + pr["grau_h2_kapital_eur_mwh"]
            # fossile Referenz, Mrd. EUR je Jahr (TWh x EUR/MWh / 1000)
            ref = {
                "ref_strom": fossil_ref * strom / 1000,
                "ref_waerme": waerme_brennstoff * (gas + co2 * fa["co2_erdgas_t_mwh"]) / 1000,
                "ref_verkehr": pkw_brennstoff * (kraft + co2 * fa["co2_kraftstoff_t_mwh"]) / 1000,
                "ref_grundstoffe": h2_bedarf * grau / 1000,
            }
            for imp in pr["import_h2_aequivalent_eur_mwh"]:
                pfad = {
                    "pfad_anlagen": anlagen,
                    "pfad_biomethan": biomethan,
                    "pfad_fossil_rest": fossil_pfad * strom / 1000,
                    "pfad_prozesswaerme_gutschrift": -waerme_pfad * kessel / 1000,
                    "pfad_import": np.maximum(h2_bedarf - h2_inland, 0) * imp / 1000,
                }
                for i, j in enumerate(JAHRE):
                    z: dict[str, Any] = {"jahr": j, "preise": szen, "co2": co2_name,
                                         "import_eur_mwh": imp}  # fmt: skip
                    z.update({k: round(float(v[i]) if np.ndim(v) else float(v), 2)
                              for k, v in {**pfad, **ref}.items()})  # fmt: skip
                    z["pfad_mrd_eur"] = round(sum(float(v[i]) for v in pfad.values()), 2)
                    z["fossil_mrd_eur"] = round(
                        sum(float(v[i]) if np.ndim(v) else float(v) for v in ref.values()), 2
                    )
                    z["differenz_mrd_eur"] = round(z["pfad_mrd_eur"] - z["fossil_mrd_eur"], 2)
                    zeilen.append(z)
    d = pd.DataFrame(zeilen)
    d = d[d.jahr >= 2027].reset_index(drop=True)

    rate = float(JOB["inputs"]["manual"]["diskontsatz_real"])
    summen = []
    for (szen, co2_name, imp), g in d.groupby(["preise", "co2", "import_eur_mwh"], sort=False):
        f = (1 + rate) ** -(g.jahr - 2026)
        teurer = g[g.differenz_mrd_eur >= 0].jahr
        # erstes Jahr, ab dem der Pfad in jedem folgenden Jahr günstiger ist
        ab = 2027 if teurer.empty else int(teurer.max()) + 1
        summen.append({
            "preise": szen, "co2": co2_name, "import_eur_mwh": imp,
            "pfad_summe_mrd_eur": round(g.pfad_mrd_eur.sum(), 0),
            "fossil_summe_mrd_eur": round(g.fossil_mrd_eur.sum(), 0),
            "pfad_barwert_mrd_eur": round((g.pfad_mrd_eur * f).sum(), 0),
            "fossil_barwert_mrd_eur": round((g.fossil_mrd_eur * f).sum(), 0),
            "pfad_2050_mrd_eur": float(g[g.jahr == 2050].pfad_mrd_eur.iloc[0]),
            "fossil_2050_mrd_eur": float(g[g.jahr == 2050].fossil_mrd_eur.iloc[0]),
            "pfad_dauerhaft_guenstiger_ab": ab if ab <= 2050 else None,
            "jahre_pfad_guenstiger": int((g.differenz_mrd_eur < 0).sum()),
        })  # fmt: skip
    s = pd.DataFrame(summen)

    # Wasserstoff-Äquivalent: Inland (Grenzkosten), grau (je Szenario), Import (Literatur)
    gk = inland_grenzkosten()
    w = [{"option": f"inland_{r.von_twh}_bis_{r.bis_twh}_twh", "eur_mwh_h2": round(r.eur_mwh_h2, 0)}
         for r in gk.itertuples()]  # fmt: skip
    for szen, gas in pr["gas_eur_mwh"].items():
        for co2_name, co2_wert in (("ohne", 0.0), ("mit_200", 200.0)):
            g_ = (gas + co2_wert * fa["co2_erdgas_t_mwh"]) / fa["eta_dampfreformer"]
            w.append({"option": f"grau_{szen}_co2_{co2_name}",
                      "eur_mwh_h2": round(g_ + pr["grau_h2_kapital_eur_mwh"], 0)})  # fmt: skip
    for imp in pr["import_h2_aequivalent_eur_mwh"]:
        w.append({"option": f"import_{imp}", "eur_mwh_h2": imp})
    wp = pd.DataFrame(w)
    wp["eur_kg_h2"] = (wp.eur_mwh_h2 * H2_KWH_KG / 1000).round(2)

    info = {"ee_bestand_twh": {k: round(v, 1) for k, v in best.items()},
            "fossil_referenz_strom_twh": round(fossil_ref, 1),
            "pkw_brennstoff_voll_twh": round(float(me["pkw_km"]) * me["pkw_kwh_km"] / 1e9, 1)}  # fmt: skip
    return d, s, wp, info


def bilder(d: pd.DataFrame, wp: pd.DataFrame) -> None:
    haupt = d[(d.preise == "p2025") & (d.co2 == "mit") & (d.import_eur_mwh == 120)]
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13, 5.5), sharey=True)
    for a, sel, titel in ((ax, haupt, "Pfad"), (ax2, haupt, "fossile Referenz")):
        if titel == "Pfad":
            teile = [("pfad_anlagen", "#4f8a6b", "Anlagen (Annuitäten)"),
                     ("pfad_import", "#7aa6d6", "Import grüner Grundstoffe"),
                     ("pfad_fossil_rest", "#7f7f7f", "fossiler Rest"),
                     ("pfad_biomethan", "#3daf6a", "Biomethan")]  # fmt: skip
        else:
            teile = [("ref_strom", "#7f7f7f", "Strom aus Gas"),
                     ("ref_waerme", "#e8a87c", "Wärme (Erdgas)"),
                     ("ref_verkehr", "#c0504d", "Pkw (Benzin, Diesel)"),
                     ("ref_grundstoffe", "#8064a2", "grauer Wasserstoff")]  # fmt: skip
        a.stackplot(sel.jahr, *[sel[c] for c, _, _ in teile], colors=[c for _, c, _ in teile],
                    labels=[lab for _, _, lab in teile])  # fmt: skip
        if titel == "Pfad":
            a.plot(sel.jahr, sel.pfad_mrd_eur, color="black", lw=1.5,
                   label="Summe nach Gutschrift Prozesswärme")  # fmt: skip
        a.set_title(titel)
        a.grid(alpha=0.3)
        a.legend(loc="upper left", fontsize=8)
    ax.set_ylabel("Mrd. EUR je Jahr (real 2025)")
    fig.suptitle("Kosten je Jahr: Preise 2025, CO2 120 bis 200 EUR/t, Import 120 EUR/MWh")
    fig.tight_layout()
    fig.savefig(GRA / "kosten_jahr_aufteilung.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 6))
    farben = {"p2025": "#4f8a6b", "p2026": "#d9a400", "p2022": "#c0504d"}
    namen = {"p2025": "Preise 2025", "p2026": "Preise 2026", "p2022": "Preise 2022"}
    for szen, farbe in farben.items():
        for co2_name, stil in (("mit", "-"), ("ohne", ":")):
            g = d[(d.preise == szen) & (d.co2 == co2_name) & (d.import_eur_mwh == 120)]
            ax.plot(
                g.jahr,
                g.fossil_mrd_eur,
                stil,
                color=farbe,
                label=f"fossil, {namen[szen]}, {'mit' if co2_name == 'mit' else 'ohne'} CO2",
            )
            if co2_name == "mit":
                ax.plot(g.jahr, g.pfad_mrd_eur, "-", color=farbe, lw=3, alpha=0.5,
                        label=f"Pfad, {namen[szen]}, mit CO2")  # fmt: skip
    ax.set_ylabel("Mrd. EUR je Jahr (real)")
    ax.set_title("Gesamtkosten je Jahr: EE-Pfad gegen fossile Referenz (Import 120 EUR/MWh)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(GRA / "kosten_jahr.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 5))
    farben_h2 = ["#4f8a6b" if o.startswith("inland") else "#7aa6d6" if o.startswith("import")
             else "#7f7f7f" for o in wp.option]  # fmt: skip
    ax.barh(wp.option, wp.eur_mwh_h2, color=farben_h2)
    for y, v in enumerate(wp.eur_mwh_h2):
        ax.text(v + 2, y, f"{v:.0f}", va="center", fontsize=8)
    ax.set_xlabel("EUR je MWh Wasserstoff-Äquivalent")
    ax.set_title("Inland (Grenzkosten je Stufe), grau aus Erdgas und grüner Import")
    ax.grid(alpha=0.3, axis="x")
    ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(GRA / "wasserstoff_preise.png", dpi=150)
    plt.close(fig)


def main() -> None:
    start = datetime.now(UTC)
    d, s, wp, info = rechne()
    d.to_csv(TAB / "kosten_jahr.csv", index=False)
    s.to_csv(TAB / "kosten_summe.csv", index=False)
    wp.to_csv(TAB / "wasserstoff_preise.csv", index=False)
    bilder(d, wp)
    print(s.to_string())
    print(wp.to_string())
    print(info)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=HIER)
    lauf_pfad = TAB / "lauf.json"
    lauf = json.loads(lauf_pfad.read_text())
    lauf["kosten_py"] = {
        "gestartet": start.isoformat(timespec="seconds"),
        "beendet": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": commit.stdout.strip() or None,
        "job_sha256": hashlib.sha256((HIER / "job.yaml").read_bytes()).hexdigest(),
        "jahre": [2027, 2050],
        "zeilen_kosten_jahr": len(d),
        "tabellen": ["kosten_jahr", "kosten_summe", "wasserstoff_preise"],
        "grafiken": ["kosten_jahr", "kosten_jahr_aufteilung", "wasserstoff_preise"],
        **info,
    }
    lauf_pfad.write_text(json.dumps(lauf, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
