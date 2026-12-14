"""Prognoseabweichungen 30.11.-13.12.2026: Woher kamen die Fehler bei Last und Tagespreis?

Aufruf (aus der Repo-Wurzel)::

    uv run --no-project --with pandas --with matplotlib --with httpx --with pyyaml \\
        python docs/analysen/abweichungen-2026-11-30-bis-12-13/auswertung.py --cache /tmp/abw

Liest den Auftrag aus ``job.yaml``, holt SMARD-Reihen und die eigenen täglichen Prognosen aus
GHCR über ``daten.py`` (Cache) und schreibt ``tabellen/`` und ``grafiken/``.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from daten import TZ, ghcr_prognose, pages_ziel, smard_reihe

ORDNER = Path(__file__).resolve().parent
TAB = ORDNER / "tabellen"
GRA = ORDNER / "grafiken"
# Fenster und Quantil wie ml_train (dataset._grenzkosten, HIGH_Q, MIN_HOURS)
GK_FENSTER_TAGE = 14
GK_QUANTIL = 0.75
GK_MIN_STUNDEN = 6
KNAPP_TAGE = ["2026-12-03", "2026-12-04"]
AUSGABE_UTC_H = 13  # Ausgabezeit der täglichen Prognose
VERZUG_H = 2  # config/ml/de_lu_v2.yaml issue.actual_delay_h
PHASE_WECHSEL = "2026-12-09"
ZIELE = {
    "preis": "da_price_de_lu",
    "last": "load_actual",
    "wind_on": "gen_wind_onshore",
    "wind_off": "gen_wind_offshore",
    "pv": "gen_solar",
}
FARBE = {"ist": "#191919", "modell": "#257de0", "uenb": "#f47230", "neu": "#00b894"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def modell_tag(d: dict[str, Any], tag: pd.Timestamp) -> pd.DataFrame:
    """P50 aller Ziele (GW bzw. EUR/MWh) und P10/P90 des Preises für einen Liefertag."""
    spalten: dict[str, pd.Series] = {}
    for k, ziel in ZIELE.items():
        z = pages_ziel(d, ziel)
        if z.empty:
            continue
        f = 1.0 if k == "preis" else 1e-3
        spalten[k] = z["p50"] * f
        if k == "preis":
            spalten["p10"], spalten["p90"] = z["p10"], z["p90"]
    m = pd.DataFrame(spalten)
    return m[m.index.date == tag.date()]


def gk_niveau(h: pd.DataFrame, ende: pd.Timestamp) -> dict[str, float]:
    """``gk_niveau`` wie ml_train und Gegenrechnung ohne die Knappheitsstunden.

    Die Schwelle (oberes Quartil) bleibt in der Gegenrechnung die des vollen Fensters; es
    fallen nur die Stunden der Knappheitstage heraus, die darüber liegen.
    """
    x = h[(h.index >= ende - pd.Timedelta(days=GK_FENSTER_TAGE)) & (h.index < ende)]
    x = x[["preis", "residuallast"]].dropna()
    hoch = x[x.residuallast >= x.residuallast.quantile(GK_QUANTIL)]
    knapp = np.isin(hoch.index.date, [pd.Timestamp(t).date() for t in KNAPP_TAGE])
    rest = hoch[~knapp]
    return {
        "gk_niveau": float(hoch.preis.median()) if len(hoch) >= GK_MIN_STUNDEN else np.nan,
        "gk_niveau_ohne_03_04": float(rest.preis.median())
        if len(rest) >= GK_MIN_STUNDEN
        else np.nan,
        "stunden_oberes_quartil": len(hoch),
        "davon_03_04": int(knapp.sum()),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    args = ap.parse_args()
    cache: Path = args.cache
    cache.mkdir(parents=True, exist_ok=True)
    gestartet = datetime.now(UTC)
    TAB.mkdir(exist_ok=True)
    GRA.mkdir(exist_ok=True)

    job_datei = ORDNER / "job.yaml"
    job = yaml.safe_load(job_datei.read_text())
    inp = job["inputs"]
    von, bis = str(inp["liefertage"]["von"]), str(inp["liefertage"]["bis"])
    tage = pd.date_range(von, bis, tz=TZ)
    vorlauf = [int(v) for v in inp["vorlauf_tage"]]
    klassen_ab = str(inp["wind_klassen_ab"])

    # ---- SMARD --------------------------------------------------------------------------
    sm = inp["smard"]
    reihen = {}
    for name, code in sm["reihen"].items():
        fid, region = str(code).split("/")
        reihen[name] = smard_reihe(int(fid), region, str(sm["ab"]), bis, cache)
    h = pd.DataFrame(reihen).sort_index()
    h = h[~h.index.duplicated()]
    gw = h.copy()
    for c in gw.columns:
        if c != "preis":
            gw[c] = gw[c] / 1e3
    gw["wind"] = gw.wind_onshore + gw.wind_offshore
    gw["wind_uenb"] = gw.wind_onshore_prognose + gw.wind_offshore_prognose
    gw["rl"] = gw["last"] - gw.wind - gw.pv
    gw["rl_uenb"] = gw.last_prognose - gw.wind_uenb - gw.pv_prognose
    tg = gw.groupby(gw.index.date).mean()
    tg.index = pd.DatetimeIndex(pd.to_datetime(tg.index)).tz_localize(TZ)

    # ---- eigene Prognosen aus GHCR ------------------------------------------------------
    ausgaben: dict[str, dict[str, Any]] = {}
    digests: dict[str, str] = {}

    def ausgabe(datum: pd.Timestamp) -> dict[str, Any]:
        k = datum.strftime("%Y-%m-%d")
        if k not in ausgaben:
            ausgaben[k], digests[k] = ghcr_prognose(k, cache)
        return ausgaben[k]

    stunden = []
    for x in tage:
        for v in vorlauf:
            d = ausgabe(x - pd.Timedelta(days=v))
            m = modell_tag(d, x)
            m["vorlauf"] = v
            m["modell"] = d["model"]["version"]
            stunden.append(m)
    st = pd.concat(stunden)
    st["wind"] = st.wind_on + st.wind_off
    st["rl"] = st["last"] - st.wind - st.pv

    # ---- Tageswerte ---------------------------------------------------------------------
    zeilen = []
    for x in tage:
        ist = tg.loc[x]
        z: dict[str, Any] = {"tag": x.strftime("%Y-%m-%d"), "wochentag": x.strftime("%a")}
        z["preis_ist"] = ist.preis
        z["preis_vortag_ist"] = tg.preis.get(x - pd.Timedelta(days=1), np.nan)
        for v in vorlauf:
            m = st[(st.index.date == x.date()) & (st.vorlauf == v)]
            z[f"preis_d{v}"] = m.preis.mean()
            if v == 2:
                z["modell_d2"] = m.modell.iloc[0].split("-")[-1]
                z["p10_d2"], z["p90_d2"] = m.p10.mean(), m.p90.mean()
                z["stunden_im_band_d2"] = int(
                    (
                        (gw.preis.reindex(m.index) >= m.p10) & (gw.preis.reindex(m.index) <= m.p90)
                    ).sum()
                )
                z["preis_mae_stunden_d2"] = float(
                    (m.preis - gw.preis.reindex(m.index)).abs().mean()
                )
                for k, ui in [
                    ("last", "last_prognose"),
                    ("wind", "wind_uenb"),
                    ("pv", "pv_prognose"),
                    ("rl", "rl_uenb"),
                ]:
                    z[f"{k}_ist"] = ist[k if k != "last" else "last"]
                    z[f"{k}_d2"] = m[k].mean()
                    z[f"{k}_uenb"] = ist[ui]
        zeilen.append(z)
    tw = pd.DataFrame(zeilen).set_index("tag")
    tw["fehler_preis_d2"] = tw.preis_d2 - tw.preis_ist
    tw["fehler_preis_d3"] = tw.preis_d3 - tw.preis_ist
    for k in ("last", "wind", "pv", "rl"):
        tw[f"fehler_{k}_d2"] = tw[f"{k}_d2"] - tw[f"{k}_ist"]
        tw[f"fehler_{k}_uenb"] = tw[f"{k}_uenb"] - tw[f"{k}_ist"]
    tw.round(2).to_csv(TAB / "tageswerte.csv")

    # ---- Preis je Residuallast (Tagesmittel seit 01.11., ohne Knappheitstage) -----------
    reg_ab = pd.Timestamp("2026-11-01", tz=TZ)
    r = tg[(tg.index >= reg_ab) & (tg.index <= tage[-1])][["preis", "rl"]].dropna()
    r_ohne = r[~np.isin(r.index.strftime("%Y-%m-%d"), KNAPP_TAGE)]
    steigung, achse = np.polyfit(r_ohne.rl, r_ohne.preis, 1)
    pr = r.copy()
    pr["knappheitstag"] = np.isin(pr.index.strftime("%Y-%m-%d"), KNAPP_TAGE)
    pr["preis_gerade"] = achse + steigung * pr.rl
    pr.index = pr.index.strftime("%Y-%m-%d")
    pr.index.name = "tag"
    pr.round(2).to_csv(TAB / "preis_je_residuallast.csv")

    # ---- Grenzkostenniveau --------------------------------------------------------------
    gz = []
    for x in tage:
        a = x - pd.Timedelta(days=2)  # Ausgabe D+2
        # Ausgabe 13 UTC, Ist-Residuallast bekannt bis Ausgabe - actual_delay_h (wie _known_until)
        ende = pd.Timestamp(a.date(), tz="UTC") + pd.Timedelta(hours=AUSGABE_UTC_H - VERZUG_H)
        n = gk_niveau(gw, ende.tz_convert(TZ))
        g, g0 = n["gk_niveau"], n["gk_niveau_ohne_03_04"]
        p50 = tw.loc[x.strftime("%Y-%m-%d"), "preis_d2"]
        gz.append(
            {
                "tag": x.strftime("%Y-%m-%d"),
                "ausgabe": a.strftime("%Y-%m-%d"),
                "gk_niveau": g,
                "gk_niveau_ohne_03_04": g0,
                "preis_d2": p50,
                "preis_d2_umskaliert": p50 * g0 / g,
                "preis_ist": tw.loc[x.strftime("%Y-%m-%d"), "preis_ist"],
                "fensterende_utc": ende.strftime("%Y-%m-%dT%H:%MZ"),
                "stunden_oberes_quartil": n["stunden_oberes_quartil"],
                "davon_03_04": n["davon_03_04"],
            }
        )
    gk = pd.DataFrame(gz).set_index("tag")
    gk["fehler_d2"] = gk.preis_d2 - gk.preis_ist
    gk["fehler_umskaliert"] = gk.preis_d2_umskaliert - gk.preis_ist
    gk.round(2).to_csv(TAB / "grenzkosten.csv")

    # ---- Zerlegung des Tagespreisfehlers ------------------------------------------------
    ze = pd.DataFrame(index=tw.index)
    ze["fehler_preis_d2"] = tw.fehler_preis_d2
    ze["fehler_rl_d2_gw"] = tw.fehler_rl_d2
    ze["anteil_residuallast"] = steigung * tw.fehler_rl_d2
    ze["anteil_niveau"] = gk.preis_d2 - gk.preis_d2_umskaliert
    ze["rest"] = ze.fehler_preis_d2 - ze.anteil_residuallast - ze.anteil_niveau
    ze.round(1).to_csv(TAB / "zerlegung.csv")

    # ---- Phasen -------------------------------------------------------------------------
    phase = np.where(tw.index < PHASE_WECHSEL, "Flaute 30.11.-08.12.", "windig 09.12.-13.12.")
    ph = tw.assign(phase=phase).groupby("phase", sort=False)
    phasen = pd.DataFrame(
        {
            "tage": ph.size(),
            "preis_ist": ph.preis_ist.mean(),
            "preis_d2": ph.preis_d2.mean(),
            "bias_preis_d2": ph.fehler_preis_d2.mean(),
            "mae_tagesmittel_d2": ph.fehler_preis_d2.apply(lambda s: s.abs().mean()),
            "bias_preis_d3": ph.fehler_preis_d3.mean(),
            "bias_last_d2": ph.fehler_last_d2.mean(),
            "bias_last_uenb": ph.fehler_last_uenb.mean(),
            "bias_wind_d2": ph.fehler_wind_d2.mean(),
            "bias_wind_uenb": ph.fehler_wind_uenb.mean(),
            "bias_pv_d2": ph.fehler_pv_d2.mean(),
            "bias_rl_d2": ph.fehler_rl_d2.mean(),
            "anteil_residuallast": ze.assign(phase=phase)
            .groupby("phase", sort=False)
            .anteil_residuallast.mean(),
            "anteil_niveau": ze.assign(phase=phase)
            .groupby("phase", sort=False)
            .anteil_niveau.mean(),
            "rest": ze.assign(phase=phase).groupby("phase", sort=False).rest.mean(),
        }
    )
    gesamt = phasen.iloc[0:0].copy()
    gesamt.loc["alle 14 Tage"] = {
        "tage": len(tw),
        "preis_ist": tw.preis_ist.mean(),
        "preis_d2": tw.preis_d2.mean(),
        "bias_preis_d2": tw.fehler_preis_d2.mean(),
        "mae_tagesmittel_d2": tw.fehler_preis_d2.abs().mean(),
        "bias_preis_d3": tw.fehler_preis_d3.mean(),
        "bias_last_d2": tw.fehler_last_d2.mean(),
        "bias_last_uenb": tw.fehler_last_uenb.mean(),
        "bias_wind_d2": tw.fehler_wind_d2.mean(),
        "bias_wind_uenb": tw.fehler_wind_uenb.mean(),
        "bias_pv_d2": tw.fehler_pv_d2.mean(),
        "bias_rl_d2": tw.fehler_rl_d2.mean(),
        "anteil_residuallast": ze.anteil_residuallast.mean(),
        "anteil_niveau": ze.anteil_niveau.mean(),
        "rest": ze.rest.mean(),
    }
    phasen = pd.concat([phasen, gesamt])
    phasen.index.name = "phase"
    phasen.round(2).to_csv(TAB / "phasen.csv")

    # ---- Wind je Ist-Klasse (alle Ausgaben D+2) -----------------------------------------
    wk_teile = []
    for x in pd.date_range(klassen_ab, bis, tz=TZ):
        m = modell_tag(ausgabe(x - pd.Timedelta(days=2)), x)
        if "wind_on" not in m:
            continue
        wk_teile.append(m.wind_on + m.wind_off)
    mw = pd.concat(wk_teile)
    wd = pd.DataFrame(
        {"modell_d2": mw, "ist": gw.wind.reindex(mw.index), "uenb": gw.wind_uenb.reindex(mw.index)}
    ).dropna()
    grenzen = [0, 5, 10, 20, 30, 60]
    wd["klasse"] = pd.cut(
        wd.ist, grenzen, labels=[f"{a}-{b} GW" for a, b in itertools.pairwise(grenzen)]
    )
    wk = wd.groupby("klasse", observed=True).agg(
        stunden=("ist", "size"),
        ist=("ist", "mean"),
        modell_d2=("modell_d2", "mean"),
        uenb=("uenb", "mean"),
    )
    wk["faktor_modell"] = wk.modell_d2 / wk.ist
    wk["faktor_uenb"] = wk.uenb / wk.ist
    wk.round(2).to_csv(TAB / "wind_klassen.csv")

    # ---- Zusammenfassung der im README genannten Einzelwerte ----------------------------
    ist_h = gw.preis.reindex(st[st.vorlauf == 2].index)
    m2 = st[st.vorlauf == 2]
    spitze = gw.preis[(gw.index >= tage[0]) & (gw.index < tage[-1] + pd.Timedelta(days=1))]
    zf = {
        "bias_tagesmittel_d2": tw.fehler_preis_d2.mean(),
        "mae_tagesmittel_d2": tw.fehler_preis_d2.abs().mean(),
        "anteil_stunden_im_band_d2": float(((ist_h >= m2.p10) & (ist_h <= m2.p90)).mean()),
        "hoechster_stundenpreis": float(spitze.max()),
        "hoechster_stundenpreis_zeit": str(spitze.idxmax()),
        "mae_last_tagesmittel_d2_gw": tw.fehler_last_d2.abs().mean(),
        "mae_last_tagesmittel_uenb_gw": tw.fehler_last_uenb.abs().mean(),
        "mae_wind_tagesmittel_d2_gw": tw.fehler_wind_d2.abs().mean(),
        "mae_wind_tagesmittel_uenb_gw": tw.fehler_wind_uenb.abs().mean(),
        "steigung_preis_je_gw": float(steigung),
        "achse_preis": float(achse),
        "tage_regression": len(r_ohne),
        "gk_niveau_min": gk.gk_niveau.min(),
        "gk_niveau_max": gk.gk_niveau.max(),
        "wind_klassen_stunden": int(wk.stunden.sum()),
    }
    pd.Series(zf, name="wert").rename_axis("kennzahl").to_csv(TAB / "zusammenfassung.csv")

    # ---- Grafiken -----------------------------------------------------------------------
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": "#e6e6e6",
            "grid.linewidth": 0.6,
        }
    )
    xt = pd.to_datetime(tw.index)
    fig, (a1, a2) = plt.subplots(
        2, 1, figsize=(9, 6.5), sharex=True, gridspec_kw={"height_ratios": [3, 2]}
    )
    a1.fill_between(
        xt,
        tw.p10_d2,
        tw.p90_d2,
        color=FARBE["modell"],
        alpha=0.15,
        lw=0,
        label="Mittel der stündlichen P10/P90 (kein Tagesquantil)",
    )
    a1.plot(
        xt, tw.preis_d2, color=FARBE["modell"], lw=2, marker="o", ms=4, label="Modell D+2 (P50)"
    )
    a1.plot(xt, tw.preis_ist, color=FARBE["ist"], lw=2, marker="o", ms=4, label="Day-Ahead Ist")
    a1.axvline(pd.Timestamp(PHASE_WECHSEL) - pd.Timedelta(hours=12), color="#999999", lw=1, ls="--")
    a1.text(pd.Timestamp("2026-12-04"), 120, "Flaute, Modell zu tief", color="#666666")
    a1.text(pd.Timestamp("2026-12-09T06:00"), 120, "windig, Modell zu hoch", color="#666666")
    a1.set_ylabel("EUR/MWh (Tagesmittel)")
    a1.legend(loc="upper right", fontsize=8, frameon=False)
    a1.set_title("Tagespreis DE-LU: Ist gegen Champion-Prognose D+2", loc="left")
    breite = pd.Timedelta(hours=7)
    a2.bar(
        xt - breite / 2,
        tw.fehler_rl_d2,
        width=breite,
        color=FARBE["modell"],
        label="Residuallast Modell D+2 - Ist",
    )
    a2.bar(
        xt + breite / 2,
        tw.fehler_rl_uenb,
        width=breite,
        color=FARBE["uenb"],
        label="Residuallast ÜNB - Ist",
    )
    a2.axhline(0, color="#666666", lw=0.8)
    a2.set_ylabel("GW")
    a2.legend(loc="lower right", fontsize=8, frameon=False)
    a2.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))
    fig.tight_layout()
    fig.savefig(GRA / "tageswerte.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 3.8))
    pos = np.arange(len(wk))
    b = 0.27
    ax.bar(pos - b, wk.ist, b, color=FARBE["ist"], label="Ist")
    ax.bar(pos, wk.uenb, b, color=FARBE["uenb"], label="ÜNB Day-Ahead")
    ax.bar(pos + b, wk.modell_d2, b, color=FARBE["modell"], label="Modell D+2")
    ax.set_xticks(pos, [f"{k}\n({n} h)" for k, n in zip(wk.index, wk.stunden, strict=True)])
    ax.set_xlabel("Klasse nach Ist-Wind (on- + offshore)")
    ax.set_ylabel("GW (Mittel der Stunden)")
    ax.set_title(f"Wind je Klasse, Liefertage {klassen_ab[8:10]}.11.-{bis[8:10]}.12.", loc="left")
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(GRA / "wind_klassen.png", dpi=130)
    plt.close(fig)

    fig, (b1, b2) = plt.subplots(2, 1, figsize=(9, 5.5), sharex=True)
    b1.plot(
        xt,
        gk.gk_niveau,
        color=FARBE["modell"],
        lw=2,
        marker="o",
        ms=4,
        label="gk_niveau (wie Modell)",
    )
    b1.plot(
        xt,
        gk.gk_niveau_ohne_03_04,
        color=FARBE["neu"],
        lw=2,
        marker="o",
        ms=4,
        label="ohne Stunden 03./04.12.",
    )
    b1.set_ylabel("EUR/MWh")
    b1.set_title(
        "Grenzkostenniveau bei Ausgabe D+2 (14 Tage, oberes Residuallast-Quartil)", loc="left"
    )
    b1.legend(fontsize=8, frameon=False)
    b2.plot(
        xt, gk.fehler_d2, color=FARBE["modell"], lw=2, marker="o", ms=4, label="Fehler Modell D+2"
    )
    b2.plot(
        xt,
        gk.fehler_umskaliert,
        color=FARBE["neu"],
        lw=2,
        marker="o",
        ms=4,
        label="Fehler umskaliert auf Niveau ohne 03./04.12.",
    )
    b2.axhline(0, color="#666666", lw=0.8)
    b2.set_ylim(-120, 100)
    b2.set_ylabel("EUR/MWh (Tagesmittel)")
    b2.legend(fontsize=8, frameon=False, loc="lower right")
    b2.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))
    b2.annotate(
        "03.12.: -261 (abgeschnitten)",
        (pd.Timestamp("2026-12-03T06:00"), -112),
        fontsize=8,
        color="#666666",
    )
    fig.tight_layout()
    fig.savefig(GRA / "grenzkosten.png", dpi=130)
    plt.close(fig)

    # ---- Laufprotokoll ------------------------------------------------------------------
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False, cwd=ORDNER
    ).stdout.strip()
    lauf = {
        "job": job["id"],
        "job_sha256": sha(job_datei),
        "git_commit": commit,
        "gestartet": gestartet.isoformat(timespec="seconds"),
        "beendet": datetime.now(UTC).isoformat(timespec="seconds"),
        "liefertage": [von, bis],
        "zeitraum_smard": [str(h.index.min()), str(h.index.max())],
        "stunden_smard": len(h),
        "fehlende_stunden_liefertage": {
            c: int(gw[c].reindex(st.index.unique()).isna().sum()) for c in sm["reihen"]
        },
        "stunden_prognose": len(st),
        "ausgaben_ghcr": {k: digests[k] for k in sorted(digests)},
        "modelle": sorted(st.modell.unique().tolist()),
        "stunden_wind_klassen": int(wk.stunden.sum()),
        "tage_regression": len(r_ohne),
        "regression_preis_je_gw": round(float(steigung), 3),
        "regression_achse": round(float(achse), 2),
        "annahmen": [
            "Echte Preisprognose für Tag X ist die Ausgabe X-2 (X-1 enthält das Auktionsergebnis)",
            "Band P10-P90 im Tagesmittel = Mittel der stündlichen Quantile, kein Quantil des "
            "Tagesmittels; Trefferquote je Stunde",
            "gk_niveau nachgerechnet mit SMARD-Ist-Residuallast 4359, Fensterende 11 UTC am "
            "Ausgabetag (Ausgabe 13 UTC - actual_delay_h 2 h, wie dataset._known_until); "
            "Gegenrechnung mit unveränderter Quartilschwelle, nur Stunden vom 03./04.12. entfernt",
            "Umskalierung P50 x gk_ohne/gk ist eine Näherung: das Modell sieht gk_niveau auch als "
            "Merkmal (14/28/56 Tage) und im Mischbezug; kein Neulauf des Modells",
            "Residuallastanteil mit linearer Steigung der Tagesmittel seit 01.11. ohne 03./04.12.; "
            "oberhalb ~55 GW ist der Preis steiler, dort unterschätzt der Anteil",
        ],
    }
    (TAB / "lauf.json").write_text(json.dumps(lauf, indent=1, ensure_ascii=False) + "\n")
    pd.set_option("display.width", 250)
    print(phasen.round(1).T.to_string())
    print(ze.round(1).to_string())
    print(wk.round(2).to_string())
    print("Steigung", round(steigung, 2), "Achse", round(achse, 1))


if __name__ == "__main__":
    main()
