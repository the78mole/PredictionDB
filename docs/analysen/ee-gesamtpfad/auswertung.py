"""Optimaler Ausbaupfad 2030-2050 mit allen Optionen aus den EE-Analysen (gemeinsames LP).

Je Stützjahr ein Jahr stündlich (Wetter 2025) mit den Bausteinen aus ../ee-ausbaupfad/modell.py.
Die Stützjahre hängen über die Leistung zusammen: Bestand Ende 2026 plus Zubau, kein Rückbau,
Zubau je Stützjahr begrenzt. Danach Prüfung des Parks 2050 über die Wetterjahre 2021-2025.

Aufruf aus dem Wurzelverzeichnis des Repositories (Cache wie in ../ee-vollversorgung-speicher):
    uv run --no-project --with pandas --with numpy --with scipy --with highspy \
        --with matplotlib --with pyyaml \
        python docs/analysen/ee-gesamtpfad/auswertung.py --cache /tmp/eev
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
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
from scipy import sparse

HIER = Path(__file__).resolve().parent
JOB_PFAD = HIER / "job.yaml"
JOB: dict[str, Any] = yaml.safe_load(JOB_PFAD.read_text())
_spec = importlib.util.spec_from_file_location(
    "ausbaupfad", HIER.parent / "ee-ausbaupfad" / "auswertung.py"
)
assert _spec is not None and _spec.loader is not None
ap: Any = importlib.util.module_from_spec(_spec)
sys.modules["ausbaupfad"] = ap
_spec.loader.exec_module(ap)
modell: Any = ap.modell
h: Any = ap.h

MAN: dict[str, Any] = JOB["inputs"]["manual"]
STUETZ: list[int] = [int(j) for j in JOB["method"]["stuetzjahre"]]
DAUER: dict[int, int] = {int(k): int(v) for k, v in JOB["method"]["jahre_je_stuetzjahr"].items()}
ZINS = float(MAN["diskontsatz_real"])
# Bausteine mit Zubau (Leistung in GW, Batterie- und Wasserstoffspeicher in GWh)
ZUBAU = ["pv", "wind_onshore", "wind_offshore", "batt_e", "batt_p", "elektrolyse",
         "h2_speicher", "waerme", "bhkw", "rsoc"]  # fmt: skip
TECH = ap.TECH


def _je_jahr(d: dict[Any, Any]) -> dict[int, Any]:
    return {int(k): v for k, v in d.items()}


def kosten_stuetzjahr(jahr: int) -> dict[str, float]:
    """Jährliche Kosten je kW bzw. kWh für Anlagen, die im Stützjahr gebaut werden."""
    cx = {t: _je_jahr(v)[jahr] for t, v in MAN["capex_eur_kw"].items()}
    par = ap.lp_parameter(float(cx["batt_e"]), float(cx["elektrolyse"]))
    for t in TECH:
        par[t]["capex"] = float(cx[t])
    par["rsoc"] = {"capex": float(cx["rsoc"]), "zins": 0.06, "jahre": 15, "opex_anteil": 0.03}
    k: dict[str, float] = modell.kostensaetze(par)
    return k


def bestand() -> dict[str, float]:
    b = dict.fromkeys(ZUBAU, 0.0)
    b |= ap.BESTAND
    b["bhkw"] = float(ap.MAN["biogas_bhkw_bestand_gw"])
    return b


def annahmen_stuetzjahr(fall: Any, jahr: int, k: dict[str, float],
                        unter: dict[str, float]) -> Any:  # fmt: skip
    rev = ap.MAN["reversible_festoxid"]
    h2 = float(_je_jahr(MAN["wasserstoff_inland_twh"])[jahr]) * 1e3 / 8760
    fos = MAN["fossil_bestand"]
    f_eur = _je_jahr(fos["grenzkosten_eur_mwh"])[jahr]
    gas = fall.zufluss / ap.ETA_BHKW
    wert = float(_je_jahr(MAN["wasserstoff_wert_eur_mwh"])[jahr])
    return modell.Annahmen(
        kosten=k, wert_h2=wert, h2_absatz_max_gw=h2,
        untergrenze=dict(unter), obergrenze=dict(ap.OBERGRENZE),
        ungedeckt_eur_mwh=float(MAN["strafkosten_eur_mwh"]["strom"]),
        aus=("h2_gt", "h2_gud"),
        fossil_eur_mwh=float(f_eur or 0.0),
        fossil_max_gw=float(_je_jahr(fos["leistung_gw"])[jahr]),
        bio_zufluss_gw=gas, bio_fix_mrd_eur_a=ap.biomethan_fix(fall.zufluss),
        eta_bhkw=ap.ETA_BHKW, rsoc=True, eta_rsoc=float(rev["eta_strom"]),
        eta_p2g=float(rev["eta_methan"]),
        p2g_methan_max_gwh_a=gas * 8760 * float(rev["co2_je_ch4"]),
        bev_tag=fall.tag, bev_tag_gwh=fall.bev_tag_gwh, bev_max_gw=100.0,
    )  # fmt: skip


def pfad_lp(laender: dict[int, Any], cache: Path) -> dict[str, Any]:
    """Gemeinsames LP über alle Stützjahre."""
    el_anteil = _je_jahr(MAN["elektrifizierung_anteil"])
    rate = MAN["zubau_max_gw_a"]
    b0 = bestand()
    teile = []
    for jahr in STUETZ:
        fall = ap.Fall(laender, [2025], cache, float(el_anteil[jahr]))
        k = kosten_stuetzjahr(jahr)
        a = annahmen_stuetzjahr(
            fall, jahr, k, {t: b0[t] for t in ("pv", "wind_onshore", "wind_offshore", "bhkw")}
        )
        m = modell.baue(fall.profile, fall.last, fall.fest_ohne_bio, a)
        teile.append({"jahr": jahr, "fall": fall, "k": k, "a": a, "m": m})
        print("aufgestellt", jahr, len(m.c), flush=True)
    df = {j: (1 + ZINS) ** -(j - 2026) for j in STUETZ}
    gew = {j: DAUER[j] * df[j] for j in STUETZ}
    # Kosten: Betrieb je Stützjahr gewichtet, Leistungskosten über den Zubau
    cs, lbs, ubs = [], [], []
    for t in teile:
        m = t["m"]
        c = m.c.copy() * gew[t["jahr"]]
        for name in ZUBAU:
            c[m.ik[name]] = 0.0
        cs.append(c)
        lbs.append(m.lb)
        ubs.append(m.ub)
    n_lp = sum(len(c) for c in cs)
    start = np.cumsum([0] + [len(c) for c in cs])
    nz = len(ZUBAU) * len(STUETZ)
    c_zu = np.zeros(nz)
    ub_zu = np.full(nz, np.inf)
    iz = {
        (j, name): i * len(ZUBAU) + q for i, j in enumerate(STUETZ) for q, name in enumerate(ZUBAU)
    }
    for i, t in enumerate(teile):
        j = t["jahr"]
        rest = sum(gew[q] for q in STUETZ[i:])
        for name in ZUBAU:
            c_zu[iz[(j, name)]] = t["k"].get(name, 0.0) * 1e6 / 1e9 * rest
        ub_zu[iz[(j, "pv")]] = rate["pv"] * DAUER[j]
        ub_zu[iz[(j, "wind_onshore")]] = rate["wind_onshore"] * DAUER[j]
        ub_zu[iz[(j, "wind_offshore")]] = rate["wind_offshore"] * DAUER[j]
        ub_zu[iz[(j, "batt_e")]] = rate["batt_e_gwh"] * DAUER[j]
        ub_zu[iz[(j, "elektrolyse")]] = rate["elektrolyse"] * DAUER[j]
        ub_zu[iz[(j, "rsoc")]] = float(_je_jahr(rate["rsoc"])[j]) * DAUER[j]
    # Kopplung: Leistung_j - Summe Zubau bis j = Bestand
    zr, zc, zv, zlo = [], [], [], []
    r = 0
    for i, t in enumerate(teile):
        for name in ZUBAU:
            zr.append(r)
            zc.append(int(start[i]) + t["m"].ik[name])
            zv.append(1.0)
            for jv in STUETZ[: i + 1]:
                zr.append(r)
                zc.append(n_lp + iz[(jv, name)])
                zv.append(-1.0)
            zlo.append(b0[name])
            r += 1
    a_block = sparse.block_diag([t["m"].a for t in teile], format="csc")
    a_block.resize((a_block.shape[0], n_lp + nz))
    kopp = sparse.csc_matrix((zv, (zr, zc)), shape=(r, n_lp + nz))
    a_all = sparse.vstack([a_block, kopp], format="csc")
    c_all = np.concatenate([*cs, c_zu])
    lb_all = np.concatenate([*lbs, np.zeros(nz)])
    ub_all = np.concatenate([*ubs, ub_zu])
    rlo = np.concatenate([*(t["m"].rlo for t in teile), np.array(zlo)])
    rhi = np.concatenate([*(t["m"].rhi for t in teile), np.array(zlo)])
    print("Pfad-LP", len(c_all), "Variablen", a_all.shape[0], "Zeilen", flush=True)
    status, xv, sek = modell.highs(c_all, lb_all, ub_all, a_all, rlo, rhi)
    print("Pfad-LP", status, sek, "s", flush=True)
    if status != "Optimal":
        raise RuntimeError(f"HiGHS: {status}")
    for i, t in enumerate(teile):
        t["erg"] = modell.auswerten(t["m"], xv[start[i] : start[i + 1]], t["a"])
        t["zubau"] = {name: float(xv[n_lp + iz[(t["jahr"], name)]]) for name in ZUBAU}
    return {"teile": teile, "sekunden": sek, "variablen": len(c_all), "zeilen": a_all.shape[0],
            "zielwert_mrd_eur": float(c_all @ xv), "gew": gew}  # fmt: skip


def tabellen(p: dict[str, Any], tab: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    zeilen, bilanz = [], []
    teile = p["teile"]
    for i, t in enumerate(teile):
        j, e, fall, a = t["jahr"], t["erg"], t["fall"], t["a"]
        kp, sd = e["kap"], e["std"]
        # Jahreskosten: Annuitäten aller Zubauten bis hierher + Betrieb + Biomethan
        inv = sum(
            u["zubau"][n] * u["k"].get(n, 0.0) * 1e6 / 1e9 for u in teile[: i + 1] for n in ZUBAU
        )
        betrieb = float(e["kosten"]["fossil"] + e["kosten"]["waerme_erloes"])
        betrieb += float(sd["ungedeckt"].sum()) * a.ungedeckt_eur_mwh * 1e3 / 1e9
        last = fall.last_twh_a()
        el_twh = float(sd["el"].sum()) / 1000
        zeilen.append({
            "jahr": j,
            "elektrifizierung": fall.elektr,
            "last_twh": round(last, 1),
            "h2_ziel_twh": round(a.h2_absatz_max_gw * 8.76, 0),
            "h2_inland_twh": round(kp["h2_absatz"] * 8.76, 1),
            "ungedeckt_twh": round(float(sd["ungedeckt"].sum()) / 1000, 2),
            "ungedeckt_gw_max": round(float(sd["ungedeckt"].max()), 1),
            "pv_gw": round(kp["pv"], 1), "wind_onshore_gw": round(kp["wind_onshore"], 1),
            "wind_offshore_gw": round(kp["wind_offshore"], 1),
            "wind_pv_gw": round(sum(kp[x] for x in TECH), 1),
            **{f"zubau_{n}_je_jahr": round(t["zubau"][n] / DAUER[j], 2) for n in
               ("pv", "wind_onshore", "wind_offshore", "batt_e", "elektrolyse", "rsoc")},
            "batterie_twh": round(kp["batt_e"] / 1000, 3), "batterie_gw": round(kp["batt_p"], 1),
            "elektrolyse_gw": round(kp["elektrolyse"], 1),
            "elektrolyse_vlh": round(el_twh * 1000 / kp["elektrolyse"]) if kp["elektrolyse"] > 0.1
            else None,
            "h2_speicher_twh": round(kp["h2_speicher"] / 1000, 1),
            "rsoc_gw": round(kp["rsoc"], 2), "bhkw_gw": round(kp["bhkw"], 1),
            "waerme_gw": round(kp["waerme"], 1),
            "fossil_twh": round(float(sd["fossil"].sum()) / 1000, 1),
            "fossil_gw_max": round(float(sd["fossil"].max()), 1),
            "abregelung_twh": round(float(sd["abregelung"].sum()) / 1000, 1),
            "jahreskosten_mrd_eur": round(inv + betrieb + a.bio_fix_mrd_eur_a, 1),
            "davon_anlagen": round(inv, 1), "davon_betrieb_erloese": round(betrieb, 1),
            "davon_biomethan": round(a.bio_fix_mrd_eur_a, 1),
        })  # fmt: skip
        wind = sum(kp[x] * fall.profile[x].sum() for x in ("wind_onshore", "wind_offshore"))
        bilanz.append({
            "jahr": j,
            "wind_twh": round(wind / 1000, 1),
            "pv_twh": round(kp["pv"] * fall.profile["pv"].sum() / 1000, 1),
            "wasser_rest_biomasse_twh": round(float(fall.fest_ohne_bio.sum()) / 1000, 1),
            "bhkw_twh": round(float(sd["bio"].sum()) / 1000, 1),
            "rsoc_strom_twh": round(float(sd["rsoc_strom"].sum()) / 1000, 1),
            "fossil_twh": round(float(sd["fossil"].sum()) / 1000, 1),
            "batterie_entladen_twh": round(float(sd["entladen"].sum()) / 1000, 1),
            "last_ohne_e_autos_twh": round(float(fall.last.sum()) / 1000, 1),
            "e_autos_twh": round(float(sd["bev"].sum()) / 1000, 1),
            "batterie_laden_twh": round(float(sd["laden"].sum()) / 1000, 1),
            "elektrolyse_twh": round(el_twh, 1),
            "strom_zu_methan_twh": round(float(sd["p2g"].sum()) / 1000, 1),
            "prozesswaerme_twh": round(float(sd["waerme"].sum()) / 1000, 1),
            "abregelung_twh": round(float(sd["abregelung"].sum()) / 1000, 1),
        })  # fmt: skip
    d = pd.DataFrame(zeilen)
    b = pd.DataFrame(bilanz)
    d.to_csv(tab / "pfad.csv", index=False)
    b.to_csv(tab / "energiebilanz.csv", index=False)
    print(d.T.to_string(), flush=True)
    print(b.T.to_string(), flush=True)
    return d, b


def pruefung_2050(p: dict[str, Any], laender: dict[int, Any], cache: Path,
                  tab: Path) -> pd.DataFrame:  # fmt: skip
    """Park 2050 als Untergrenze über alle Wetterjahre: was fehlt in schlechteren Jahren?"""
    t = p["teile"][-1]
    park = {n: float(t["erg"]["kap"][n]) * 0.999 for n in ZUBAU}
    fall = ap.Fall(laender, ap.JAHRE, cache, 1.0)
    a = annahmen_stuetzjahr(fall, 2050, t["k"], park)
    r: dict[str, Any] = modell.loese(fall.profile, fall.last, fall.fest_ohne_bio, a)
    zeilen = []
    for n in ZUBAU:
        zeilen.append({"baustein": n, "pfad_2050": round(park[n] / 0.999, 2),
                       "alle_wetterjahre": round(r["kap"][n], 2),
                       "nachruestung": round(r["kap"][n] - park[n] / 0.999, 2)})  # fmt: skip
    sd = r["std"]
    n_j = len(ap.JAHRE)
    zeilen.append(
        {
            "baustein": "ungedeckt_twh_je_jahr",
            "alle_wetterjahre": round(float(sd["ungedeckt"].sum()) / 1000 / n_j, 2),
        }
    )
    zeilen.append({"baustein": "h2_inland_twh_je_jahr",
                   "pfad_2050": round(float(t["erg"]["kap"]["h2_absatz"]) * 8.76, 1),
                   "alle_wetterjahre": round(r["kap"]["h2_absatz"] * 8.76, 1)})  # fmt: skip
    d = pd.DataFrame(zeilen)
    extra = {
        "baustein": "kosten_nachruestung_mrd_eur_a",
        "nachruestung": round(sum(max(0.0, (r["kap"][n] - park[n] / 0.999)) * t["k"].get(n, 0.0)
                                  * 1e6 / 1e9 for n in ZUBAU), 1),
    }  # fmt: skip
    d = pd.concat([d, pd.DataFrame([extra])], ignore_index=True)
    d.to_csv(tab / "pruefung_2050.csv", index=False)
    print(d.to_string(), r["sekunden"], "s", flush=True)
    return d


def bilder(d: pd.DataFrame, b: pd.DataFrame, gra: Path) -> None:
    jahre = [2026, *d.jahr.tolist()]
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True,
                                  gridspec_kw={"height_ratios": [1.4, 1]})  # fmt: skip
    ax.stackplot(jahre, [ap.BESTAND["pv"], *d.pv_gw],
                 [ap.BESTAND["wind_onshore"], *d.wind_onshore_gw],
                 [ap.BESTAND["wind_offshore"], *d.wind_offshore_gw],
                 colors=["#ffd27f", "#9fc5a0", "#4f8a6b"],
                 labels=["PV", "Wind an Land", "Wind auf See"])  # fmt: skip
    ax.set_ylabel("installierte Leistung (GW)")
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(alpha=0.3)
    ax.set_title("Optimaler Ausbaupfad ohne Gaskraftwerke, alle Optionen gemischt")
    x = np.array(d.jahr)
    w = 0.8
    ax2.bar(x - 1.5 * w, d.batterie_twh * 10, width=w, color="#3a7dc0", label="Batterie (TWh x 10)")
    ax2.bar(x - 0.5 * w, d.elektrolyse_gw, width=w, color="#7aa6d6", label="Elektrolyse (GW)")
    ax2.bar(x + 0.5 * w, d.rsoc_gw * 10, width=w, color="#3daf6a",
            label="reversible Biogasanlagen (GW x 10)")  # fmt: skip
    ax2.bar(x + 1.5 * w, d.fossil_twh, width=w, color="#7f7f7f",
            label="fossil aus Bestand (TWh)")  # fmt: skip
    ax2.legend(fontsize=8, loc="upper left")
    ax2.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(gra / "pfad_leistung.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(len(b))
    quellen = [("wind_twh", "#4f8a6b", "Wind"), ("pv_twh", "#ffd27f", "PV"),
               ("wasser_rest_biomasse_twh", "#8c6d3f", "Wasser, Rest-Biomasse"),
               ("bhkw_twh", "#3daf6a", "BHKW"), ("rsoc_strom_twh", "#1b7f4a", "reversible Zellen"),
               ("fossil_twh", "#7f7f7f", "fossil (Bestand)")]  # fmt: skip
    nutzung = [("last_ohne_e_autos_twh", "#333333", "Last inkl. Wärmepumpen"),
               ("e_autos_twh", "#6a6a6a", "E-Autos"), ("elektrolyse_twh", "#7aa6d6", "Elektrolyse"),
               ("strom_zu_methan_twh", "#b5d6a7", "Strom zu Methan"),
               ("prozesswaerme_twh", "#e8a87c", "Prozesswärme"),
               ("abregelung_twh", "#dddddd", "Abregelung")]  # fmt: skip
    unten = np.zeros(len(b))
    for s, c, lab in quellen:
        ax.bar(x - 0.2, b[s], width=0.38, bottom=unten, color=c, label=lab)
        unten += b[s].to_numpy()
    unten = np.zeros(len(b))
    for s, c, lab in nutzung:
        ax.bar(x + 0.2, b[s], width=0.38, bottom=unten, color=c, label=lab, hatch="//")
        unten += b[s].to_numpy()
    ax.set_xticks(x, [f"{j}\nErzeugung | Nutzung" for j in b.jahr], fontsize=8)
    ax.set_ylabel("TWh je Jahr")
    ax.set_title("Energiebilanz der Stützjahre (Wetter 2025)")
    ax.legend(fontsize=7, ncol=2, loc="upper left")
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(gra / "pfad_energie.png", dpi=150)
    plt.close(fig)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ag = argparse.ArgumentParser()
    ag.add_argument("--cache", type=Path, required=True)
    ag.add_argument("--ohne-pruefung", action="store_true", help="Prüfung 2050 auslassen")
    args = ag.parse_args()
    gestartet = datetime.now(UTC)
    tab = HIER / "tabellen"
    gra = HIER / "grafiken"
    tab.mkdir(exist_ok=True)
    gra.mkdir(exist_ok=True)
    laender = {j: h.Land(args.cache, "de", j) for j in ap.JAHRE}
    de = laender[2025]
    ap.BESTAND.update({t: round(float(de.kap_heute[ap.EC_NAME[t]]), 1) for t in TECH})
    p = pfad_lp(laender, args.cache)
    d, b = tabellen(p, tab)
    bilder(d, b, gra)
    pr = None if args.ohne_pruefung else pruefung_2050(p, laender, args.cache, tab)

    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=HIER)
    cache_dateien = [
        *sorted((args.cache / "ec").glob("public_power_de_202*.json")),
        args.cache / "ec" / "installed_power_de.json",
    ]
    info = {
        "job": JOB["id"],
        "job_sha256": sha256(JOB_PFAD),
        "git_commit": commit.stdout.strip() or None,
        "gestartet": gestartet.isoformat(timespec="seconds"),
        "beendet": datetime.now(UTC).isoformat(timespec="seconds"),
        "zeitraum": {"stuetzjahre": STUETZ, "wetter_pfad": 2025, "wetter_pruefung": ap.JAHRE},
        "umfang": {"stunden_je_stuetzjahr": len(de.last), "variablen": p["variablen"],
                   "zeilen": p["zeilen"], "rechenzeit_s": p["sekunden"]},
        "pruefung_2050": pr is not None,
        "zielwert_barwert_mrd_eur": round(p["zielwert_mrd_eur"], 1),
        "bestand_ende_2026_gw": bestand(),
        "kostensaetze_eur_kw_a": {j: {k: round(v, 2) for k, v in t["k"].items()}
                                  for j, t in zip(STUETZ, p["teile"], strict=True)},
        "fehlend_interpoliert": dict(h.FEHLEND),
        "eingangsdateien_sha256": {q.name: sha256(q) for q in cache_dateien if q.exists()},
        "annahmen": [
            "Wetter 2025 in jedem Stützjahr; Prüfung des Parks 2050 über 2021-2025",
            "Kein Rückbau, Bestand Ende 2026 kostenlos (Ersatz alter Anlagen nicht bewertet)",
            "Zubau mit Kosten seines Stützjahres, Annuität bis 2050, Diskontsatz 3 % real",
            "Keine Gaskraftwerke, keine Wasserstoff-Rückverstromung; fossile Bestandsanlagen "
            "nur bis 2040",
            "Wasserstoffabsatz im Inland fest (50 % Import von Ammoniak und Methanol)",
            "Kupferplatte, keine Nachbarländer, vollständige Voraussicht",
        ],
    }  # fmt: skip
    (tab / "lauf.json").write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
