"""Rohstoffe und C-Rate für den Wochenspeicher aus ../ee-vollversorgung-speicher.

Überschlagsrechnung: Speicherleistung und -energie aus den Tabellen der Hauptanalyse,
Materialbedarf je kWh aus der Stöchiometrie, Weltproduktion und Reserven von Hand aus USGS,
IEA und IRENA (Werte in job.yaml unter inputs.manual, Quellen im README).

Aufruf aus dem Wurzelverzeichnis des Repositories:
    uv run --no-project --with pandas --with matplotlib --with pyyaml \
        python docs/analysen/ee-vollversorgung-rohstoffe/auswertung.py
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import yaml  # type: ignore[import-untyped,unused-ignore]

ORDNER = Path(__file__).resolve().parent
JOB_PFAD = ORDNER / "job.yaml"
FARADAY_AH = 26.801  # Ah je mol Elektronen
M_LI = 6.941
M_NA = 22.990
NA_IN_SODA = 2 * M_NA / 105.99  # Massenanteil Na in Na2CO3


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def je_kwh(spannung_v: float, molmasse: float, ausnutzung: float, elektrolyt: float) -> float:
    """Masse des Ladungsträgers in kg je kWh Zellkapazität."""
    mol = 1000 / spannung_v / FARADAY_AH
    return mol * molmasse / ausnutzung * (1 + elektrolyt) / 1000


def anode_je_kwh(spannung_v: float, kapazitaet_mah_g: float, np_verhaeltnis: float) -> float:
    return 1000 / spannung_v / (kapazitaet_mah_g / 1000) * np_verhaeltnis / 1000


def main() -> None:
    gestartet = datetime.now(UTC)
    job: dict[str, Any] = yaml.safe_load(JOB_PFAD.read_text())
    man = job["inputs"]["manual"]
    haupt = (ORDNER / job["inputs"]["hauptanalyse"]["ordner"]).resolve()
    tab = ORDNER / "tabellen"
    gra = ORDNER / "grafiken"
    tab.mkdir(exist_ok=True)
    gra.mkdir(exist_ok=True)

    t1 = pd.read_csv(haupt / "teil1_varianten.csv").set_index("variante")
    t2 = pd.read_csv(haupt / "teil2_varianten.csv").set_index("variante")
    t3 = pd.read_csv(haupt / "teil3_zusammenfassung.csv").set_index("kennzahl")["wert"]
    bat = pd.read_csv(haupt / "vergleich_batterien.csv").iloc[0]
    de = t1.loc[job["inputs"]["hauptanalyse"]["variante_de"]]
    vb = t2.loc[job["inputs"]["hauptanalyse"]["variante_verbund"]]

    # ---------------------------------------------------------------- C-Rate
    e_de = float(de["speicher_twh"]) * 1000  # GWh
    zeilen = [
        ("jahr_2025_de", "Jahr 2025, Deutschland allein", e_de,
         float(de["lade_gw_max"]), float(de["entlade_gw_max"]), float(de["vollzyklen"])),
        ("okt_nov_2026_de", "Oktober/November 2026, Deutschland", float(t3["speicher_twh"]) * 1000,
         float(t3["lade_gw_max"]), float(t3["entlade_gw_max"]), float("nan")),
        ("batteriebestand_de_heute", "Batteriebestand Deutschland heute", float(bat["energie_gwh"]),
         float("nan"), float(bat["leistung_gw"]), float("nan")),
    ]  # fmt: skip
    c = pd.DataFrame(
        [
            {
                "fall": k, "beschreibung": b, "energie_gwh": round(e, 1),
                "lade_gw": round(p_l, 1), "entlade_gw": round(p_e, 1),
                "c_rate_laden": round(p_l / e, 4), "c_rate_entladen": round(p_e / e, 4),
                "volllaststunden_laden": round(e / p_l, 1),
                "volllaststunden_entladen": round(e / p_e, 1),
                "vollzyklen_jahr": z,
            }
            for k, b, e, p_l, p_e, z in zeilen
        ]
    )  # fmt: skip
    c.to_csv(tab / "c_rate.csv", index=False)

    # ---------------------------------------------------------------- Material je kWh
    md = job["method"]["materialbedarf"]
    li = je_kwh(md["lfp"]["spannung_v"], M_LI, 0.94, 0.03)
    graphit = anode_je_kwh(md["lfp"]["spannung_v"], 350, 1.1)
    na = je_kwh(md["na_ion"]["spannung_v"], M_NA, 0.65, 0.03)
    hartkohle = anode_je_kwh(md["na_ion"]["spannung_v"], 300, 1.1)
    pruef = man["pruefwert_lithium"]
    li_pruef = pruef["fastmarkets_model3_lfp_kg"] / pruef["fastmarkets_model3_lfp_kwh"]
    lo_li, hi_li = md["lfp"]["spanne_lithium_kg_kwh"]
    lo_na, hi_na = md["na_ion"]["spanne_natrium_kg_kwh"]
    material = pd.DataFrame(
        [
            {"stoff": "lithium", "zelle": "LFP", "kg_je_kwh": li, "spanne_min": lo_li,
             "spanne_max": hi_li, "herleitung": "Stöchiometrie, 3,2 V, Ausnutzung 0,94, +3 %"},
            {"stoff": "lithium_pruefwert", "zelle": "LFP", "kg_je_kwh": li_pruef,
             "spanne_min": None,
             "spanne_max": None, "herleitung": "Fastmarkets, Model 3 RWD LFP"},
            {"stoff": "graphit", "zelle": "LFP", "kg_je_kwh": graphit, "spanne_min": None,
             "spanne_max": None, "herleitung": "350 mAh/g, N/P 1,1, 3,2 V"},
            {"stoff": "natrium", "zelle": "Na-Ion", "kg_je_kwh": na, "spanne_min": lo_na,
             "spanne_max": hi_na, "herleitung": "Stöchiometrie, 3,0 V, Anteil 0,65, +3 %"},
            {"stoff": "soda", "zelle": "Na-Ion", "kg_je_kwh": na / NA_IN_SODA,
             "spanne_min": lo_na / NA_IN_SODA, "spanne_max": hi_na / NA_IN_SODA,
             "herleitung": "Natrium als Na2CO3 (Na-Anteil 0,434)"},
            {"stoff": "hartkohlenstoff", "zelle": "Na-Ion", "kg_je_kwh": hartkohle,
             "spanne_min": None,
             "spanne_max": None, "herleitung": "300 mAh/g, N/P 1,1, 3,0 V"},
        ]
    )  # fmt: skip
    material["kg_je_kwh"] = material["kg_je_kwh"].round(3)
    material.to_csv(tab / "materialbedarf.csv", index=False)

    # ---------------------------------------------------------------- Vergleich mit der Welt
    szen = {"de": e_de * 1e6, "verbund": float(vb["speicher_twh"]) * 1e9}  # kWh
    zk = man["zellfertigung"]
    bezug: list[tuple[str, float, str, float, float | None, float | None]] = [
        # stoff, kg/kWh, bezug, jahresmenge [t bzw. GWh], reserven [t], spanne kg/kWh
        ("lithium", li, "Förderung 2025", man["lithium"]["foerderung_2025_t"],
         man["lithium"]["reserven_t"], None),
        ("graphit", graphit, "Förderung Naturgraphit 2025",
         man["graphit_natuerlich"]["foerderung_2025_t"],
         man["graphit_natuerlich"]["reserven_t"], None),
        ("soda", na / NA_IN_SODA, "Produktion Soda 2025", man["soda"]["produktion_2025_t"],
         man["soda"]["reserven_natuerlich_t"], None),
    ]  # fmt: skip
    welt = []
    for name, kwh in szen.items():
        for stoff, kg, b, jahr_t, res_t, _ in bezug:
            bedarf_t = kg * kwh / 1000
            welt.append({
                "szenario": name, "speicher_twh": round(kwh / 1e9, 2), "groesse": stoff,
                "bedarf": round(bedarf_t), "einheit": "t", "bezug": b, "jahresmenge": jahr_t,
                "jahre": round(bedarf_t / jahr_t, 2),
                "anteil_reserven": round(bedarf_t / res_t, 4) if res_t else None,
            })  # fmt: skip
        gwh = kwh / 1e6
        for groesse, jahr_gwh, b in (
            ("zellen_li_ion", zk["li_ion_kapazitaet_2024_gwh"], "Fertigungskapazität Li-Ion 2024"),
            ("zellen_li_ion", zk["batterienachfrage_2024_gwh"], "Batterienachfrage 2024"),
            ("zellen_na_ion", zk["na_ion_kapazitaet_2025_gwh"], "Fertigungskapazität Na-Ion 2025"),
        ):
            welt.append({
                "szenario": name, "speicher_twh": round(kwh / 1e9, 2), "groesse": groesse,
                "bedarf": round(gwh), "einheit": "GWh", "bezug": b, "jahresmenge": jahr_gwh,
                "jahre": round(gwh / jahr_gwh, 1), "anteil_reserven": None,
            })  # fmt: skip
    df_w = pd.DataFrame(welt)
    df_w.to_csv(tab / "vergleich_welt.csv", index=False)
    print(c.to_string(), material.to_string(), df_w.to_string(), sep="\n\n")

    # ---------------------------------------------------------------- Pkw-Vergleich
    pkw = man["pkw"]
    flotte_kwh = pkw["bestand_2025_01_01"] * pkw["akku_bev_eu_2025_kwh"]
    v2g = [10, 20]
    df_p = pd.DataFrame(
        [{"groesse": "speicher_de", "twh": e_de / 1000, "lithium_t": li * e_de * 1e3,
          "verhaeltnis_zum_speicher": 1.0},
         {"groesse": "alle_pkw_als_bev", "twh": flotte_kwh / 1e9,
          "lithium_t": li * flotte_kwh / 1000,
          "verhaeltnis_zum_speicher": flotte_kwh / (e_de * 1e6)}]
        + [{"groesse": f"v2g_{k}_kwh_je_pkw", "twh": pkw["bestand_2025_01_01"] * k / 1e9,
            "lithium_t": None,
            "verhaeltnis_zum_speicher": pkw["bestand_2025_01_01"] * k / (e_de * 1e6)} for k in v2g]
    ).round({"twh": 2, "lithium_t": -3, "verhaeltnis_zum_speicher": 3})  # fmt: skip
    df_p.to_csv(tab / "vergleich_pkw.csv", index=False)
    print(df_p.to_string())

    # ---------------------------------------------------------------- Grafik
    d = df_w[df_w.szenario == "de"].reset_index(drop=True)
    namen = {
        ("lithium", "Förderung 2025"): "Lithium\n(Förderung)",
        ("graphit", "Förderung Naturgraphit 2025"): "Graphit, LFP-Anode\n(Naturgraphit)",
        ("soda", "Produktion Soda 2025"): "Soda für Na-Ion\n(Produktion)",
        ("zellen_li_ion", "Fertigungskapazität Li-Ion 2024"): "Li-Ion-Zellen\n(Kapazität)",
        ("zellen_li_ion", "Batterienachfrage 2024"): "Li-Ion-Zellen\n(Nachfrage)",
        ("zellen_na_ion", "Fertigungskapazität Na-Ion 2025"): "Na-Ion-Zellen\n(Kapazität)",
    }
    farbe = {"lithium": "#c0504d", "graphit": "#7f7f7f", "soda": "#2e8b57",
             "zellen_li_ion": "#c0504d", "zellen_na_ion": "#2e8b57"}  # fmt: skip
    fig, ax = plt.subplots(figsize=(9, 4.6))
    y = range(len(d))
    ax.barh(list(y), d.jahre, color=[farbe[g] for g in d.groesse])
    ax.set_yticks(list(y), [namen[(g, b)] for g, b in zip(d.groesse, d.bezug, strict=True)])
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.axvline(1, color="black", lw=0.8)
    for i, j in enumerate(d.jahre):
        ax.text(j * 1.08, i, f"{j:.1f} J." if j < 10 else f"{j:.0f} J.", va="center", fontsize=9)
    ax.set_xlabel("Jahre der weltweiten Menge (log)")
    ax.set_title("Speicher 8,9 TWh für Deutschland: Bedarf in Jahren der Weltproduktion")
    ax.set_xlim(0.05, 400)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(gra / "jahre_weltproduktion.png", dpi=150)
    plt.close(fig)

    # ---------------------------------------------------------------- lauf.json
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ORDNER
    )
    eingaben = [haupt / f"{n}.csv" for n in job["inputs"]["hauptanalyse"]["dateien"]]
    info = {
        "job": job["id"],
        "job_sha256": sha256(JOB_PFAD),
        "git_commit": commit.stdout.strip() or None,
        "gestartet": gestartet.isoformat(timespec="seconds"),
        "beendet": datetime.now(UTC).isoformat(timespec="seconds"),
        "zeitraum": {"hauptanalyse": "Jahr 2025 und Oktober/November 2026",
                     "weltdaten": "Förderung 2025 (USGS-Schätzung), Zellfertigung 2024/2025"},
        "umfang": {"szenarien": len(szen), "zeilen_vergleich_welt": len(df_w)},
        "eingangsdateien_sha256": {p.name: sha256(p) for p in eingaben},
        "annahmen": [
            "Materialbedarf je kWh Zellkapazität aus Stöchiometrie, ohne Herstellungsverluste",
            "Speicher vollständig aus einer Zellchemie (LFP bzw. Natrium-Ionen)",
            "Graphit nur mit Naturgraphit verglichen, synthetischer Graphit nicht erfasst",
            "Weltwerte von Hand übernommen, siehe job.yaml inputs.manual",
        ],
    }  # fmt: skip
    (tab / "lauf.json").write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
