"""Liegt die Champion-Preisprognose systematisch zu hoch? Abweichungen 05.-23.12.2026.

Aufruf (aus der Repo-Wurzel)::

    gh run download 49488344793 -R the78mole/predictiondb \\
        -n backtest-26d0553d3e6727e1 -D /tmp/bt
    uv run --no-project --with pandas --with pyarrow --with matplotlib --with httpx \\
        --with pyyaml python docs/analysen/abweichungen-2026-12-05-bis-12-23/auswertung.py \\
        --cache /tmp/abw --backtest /tmp/bt/predictions.parquet

Liest den Auftrag aus ``job.yaml``, holt SMARD-Reihen und die eigenen täglichen Prognosen aus
GHCR über ``daten.py`` (Cache), wertet die Backtest-Vorhersagen des Champions aus und schreibt
``tabellen/`` und ``grafiken/``.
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
GK_QUANTIL = 0.75  # wie ml_train HIGH_Q
RL_KLASSEN = [0, 20, 30, 40, 50, 60, 80]
ZEITRAEUME = [
    ("Oktober", "2026-10-01", "2026-11-01"),
    ("01.-29.11.", "2026-11-01", "2026-11-30"),
    ("30.11.-08.12.", "2026-11-30", "2026-12-09"),
    ("09.-18.12.", "2026-12-09", "2026-12-19"),
    ("19.-23.12.", "2026-12-19", "2026-12-24"),
]
RASTER_N = [3, 5, 7, 10, 14, 21]
RASTER_ALPHA = [0.25, 0.5, 0.75, 1.0]
VARIANTEN = (("", "roh"), ("_k", "korrigiert"), ("_g", "korrigiert_gk"))
LIVE_PHASEN = [("2026-12-05", "2026-12-18"), ("2026-12-19", "2026-12-23")]
WAHL_N, WAHL_ALPHA, WAHL_ART = 14, 0.75, "median"  # gewählte Korrektur
GK_BETA = 0.5  # Exponent der gk-Umrechnung alter Prognosen (nachgeschärfte Korrektur)
GK_TAGE = 14
VERZUG_H = 2  # config/ml/de_lu_v2.yaml issue.actual_delay_h
FARBE = {"gk": "#8e44ad", "ist": "#191919", "modell": "#257de0", "korr": "#00b894", "rl": "#f47230"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


RL_NAMEN = [f"{a}-{b}" for a, b in itertools.pairwise(RL_KLASSEN)]


def klasse(s: pd.Series) -> pd.Series:
    return pd.cut(s, RL_KLASSEN, labels=RL_NAMEN).astype(str)


def korrektur(fehler: pd.Series, n: int, alpha: float, art: str) -> pd.Series:
    """Verschiebung je Ausgabetag i aus den Tagesfehlern D+2 der Liefertage i-n..i-1."""
    r = fehler.asfreq("D").rolling(n, min_periods=max(3, n // 2))
    if art == "median":
        k = r.median()
    elif art == "mittel":
        k = r.mean()
    else:  # multiplikativ: mittlerer log(Ist/P50), siehe anwenden()
        k = r.mean()
    return k.shift(1) * alpha


def anwenden(df: pd.DataFrame, k: pd.Series, art: str) -> pd.DataFrame:
    """Korrigierte Quantile ``*_k``; ``df`` braucht die Spalte ``itag`` (Ausgabetag, naiv)."""
    x = df.join(k.rename("k"), on="itag")
    x["k"] = x.k.fillna(0.0)
    for q in ("q10", "q50", "q90"):
        x[f"{q}_k"] = x[q] * np.exp(x.k) if art == "mult" else x[q] - x.k
    return x


def gk_am(h: pd.DataFrame, ende: pd.Timestamp) -> float:
    """``gk_niveau`` wie ml_train: Median des Preises im oberen Residuallast-Quartil."""
    x = h[(h.index >= ende - pd.Timedelta(days=GK_TAGE)) & (h.index < ende)]
    x = x[["preis", "residuallast"]].dropna()
    return float(x[x.residuallast >= x.residuallast.quantile(GK_QUANTIL)].preis.median())


def korrektur_gk(df: pd.DataFrame, lead_col: str, h: pd.DataFrame, beta: float) -> pd.Series:
    """Nachgeschärfte Korrektur je Ausgabetag: alte D+2-Prognosen erst auf das heutige
    ``gk_niveau`` umrechnen (``P50 · (gk_heute / gk_damals)^beta``), dann wie oben.

    Damit zählt nur der Niveaufehler, den das Modell nicht schon selbst über ``gk_niveau``
    nachgezogen hat.
    """
    ausgaben = df.groupby("itag").issue_time.first()
    gk = {i: gk_am(h, t - pd.Timedelta(hours=VERZUG_H)) for i, t in ausgaben.items()}
    d = df[df[lead_col] == 2].groupby("tag").agg(p=("q50", "mean"), a=("actual", "mean"))
    d["g"] = [gk.get(t - pd.Timedelta(days=2), np.nan) for t in d.index]
    k = {}
    for i, g_i in gk.items():
        w = d[(d.index >= i - pd.Timedelta(days=WAHL_N)) & (d.index < i)].dropna()
        if len(w) >= max(3, WAHL_N // 2):
            k[i] = WAHL_ALPHA * float(np.median(w.p * (g_i / w.g) ** beta - w.a))
    return pd.Series(k, dtype=float)


def pinball(y: pd.DataFrame, s: str) -> float:
    werte = []
    for q, t in (("q10", 0.1), ("q50", 0.5), ("q90", 0.9)):
        d = y.actual - y[q + s]
        werte.append(float(np.maximum(t * d, (t - 1) * d).mean()))
    return float(np.mean(werte))


def kennzahlen(y: pd.DataFrame, s: str) -> dict[str, float]:
    e = y["q50" + s] - y.actual
    hi = y.actual >= y.actual.quantile(0.95)
    lo = y.actual <= y.actual.quantile(0.05)
    return {
        "bias": float(e.mean()),
        "mae": float(e.abs().mean()),
        "mae_top5": float(e[hi].abs().mean()),
        "mae_low5": float(e[lo].abs().mean()),
        "abdeckung_p10_p90": float(
            ((y.actual >= y["q10" + s]) & (y.actual <= y["q90" + s])).mean()
        ),
        "pinball": pinball(y, s),
    }


def live_laden(
    cache: Path, a_von: str, a_bis: str
) -> tuple[pd.DataFrame, dict[str, str], list[str]]:
    """Stündliche Quantile aller Ausgaben mit Vorlauf (Tage) und Modell-Residuallast."""
    teile, digests, modelle = [], {}, set()
    for t in pd.date_range(a_von, a_bis):
        k = t.strftime("%Y-%m-%d")
        d, digests[k] = ghcr_prognose(k, cache)
        modelle.add(str(d["model"]["version"]))
        p = pages_ziel(d, "da_price_de_lu").rename(columns=lambda c: c.replace("p", "q"))
        gw = {}
        for n, z in (
            ("last", "load_actual"),
            ("won", "gen_wind_onshore"),
            ("woff", "gen_wind_offshore"),
            ("pv", "gen_solar"),
        ):
            zz = pages_ziel(d, z)
            if not zz.empty:
                p50 = zz["p50"].clip(lower=0.0) if n == "pv" else zz["p50"]  # PV-P50 teils < 0
                gw[n] = p50 / 1e3
        # fehlt ein Ziel in einer Ausgabe, bleibt die Modell-Residuallast dort leer
        df = p.join(pd.DataFrame(gw).reindex(columns=["last", "won", "woff", "pv"]))
        df["rl_modell"] = df["last"] - df.won - df.woff - df.pv
        df = df.drop(columns=["last", "won", "woff", "pv"])
        df["itag"] = pd.Timestamp(k)
        teile.append(df)
    st = pd.concat(teile)
    st["tag"] = pd.to_datetime(st.index.tz_convert(TZ).date)
    st["vorlauf"] = (st.tag - st.itag).dt.days
    return st[st.vorlauf >= 2], digests, sorted(modelle)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--backtest", type=Path, required=True, help="predictions.parquet")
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
    v_max = int(inp["vorlauf_tage"]["bis"])

    # ---- SMARD --------------------------------------------------------------------------
    sm = inp["smard"]
    reihen = {}
    for name, code in sm["reihen"].items():
        fid, region = str(code).split("/")
        reihen[name] = smard_reihe(int(fid), region, str(sm["ab"]), bis, cache)
    h = pd.DataFrame(reihen).sort_index()
    h = h[~h.index.duplicated()]
    h_lang = h  # ab 2023-11 für gk_niveau der Backtest-Ausgaben
    for c in h.columns:
        if c != "preis":
            h[c] = h[c] / 1e3
    h["rl"] = h["last"] - h.wind_onshore - h.wind_offshore - h.pv
    h["wind"] = h.wind_onshore + h.wind_offshore

    # ---- Live-Prognosen -----------------------------------------------------------------
    st, digests, modelle = live_laden(
        cache, str(inp["ausgaben"]["von"]), str(inp["ausgaben"]["bis"])
    )
    st = st.join(h[["preis", "rl", "wind", "last", "pv"]].rename(columns={"preis": "actual"}))
    st = st.dropna(subset=["actual"])
    st["fehler"] = st.q50 - st.actual
    w = st[(st.tag >= von) & (st.tag <= bis) & (st.vorlauf <= v_max)]

    # Vorlauf
    vl = []
    for v, g in w.groupby("vorlauf"):
        vl.append(
            {
                "vorlauf": v,
                "tage": g.tag.nunique(),
                "stunden": len(g),
                "ist": g.actual.mean(),
                "p50": g.q50.mean(),
                "bias": g.fehler.mean(),
                "mae": g.fehler.abs().mean(),
                "anteil_ist_unter_p50": (g.actual < g.q50).mean(),
                "anteil_unter_p10": (g.actual < g.q10).mean(),
                "anteil_im_band": ((g.actual >= g.q10) & (g.actual <= g.q90)).mean(),
                "anteil_ueber_p90": (g.actual > g.q90).mean(),
            }
        )
    vorlauf = pd.DataFrame(vl).set_index("vorlauf")
    vorlauf.round(3).to_csv(TAB / "vorlauf.csv")

    # Grenzkostenniveau je Ausgabe
    gk = []
    for t in pd.date_range(str(inp["ausgaben"]["von"]), bis):
        ende = pd.Timestamp(f"{t:%Y-%m-%d} 11:00", tz="UTC")
        z: dict[str, Any] = {"ausgabe": f"{t:%Y-%m-%d}"}
        for tage in (14, 28):
            x = h[(h.index >= ende - pd.Timedelta(days=tage)) & (h.index < ende)]
            x = x[["preis", "residuallast"]].dropna()
            schwelle = x.residuallast.quantile(GK_QUANTIL)
            z[f"gk_niveau_{tage}d"] = x[x.residuallast >= schwelle].preis.median()
            z[f"preismittel_{tage}d"] = x.preis.mean()
        z["rl_schwelle_14d_gw"] = h[
            (h.index >= ende - pd.Timedelta(days=14)) & (h.index < ende)
        ].residuallast.quantile(GK_QUANTIL)
        gk.append(z)
    gkt = pd.DataFrame(gk).set_index("ausgabe")
    gkt.round(1).to_csv(TAB / "grenzkosten.csv")

    # Tageswerte D+2
    d2 = w[w.vorlauf == 2]
    tw = d2.groupby("tag").agg(
        ist=("actual", "mean"),
        p50=("q50", "mean"),
        p10=("q10", "mean"),
        p90=("q90", "mean"),
        rl_ist=("rl", "mean"),
        rl_modell=("rl_modell", "mean"),
        wind_ist=("wind", "mean"),
        last_ist=("last", "mean"),
    )
    tw["fehler"] = tw.p50 - tw.ist
    tw["rl_fehler"] = tw.rl_modell - tw.rl_ist
    tw["stunden_unter_p10"] = d2.groupby("tag").apply(lambda g: int((g.actual < g.q10).sum()))
    tw["gk_niveau_ausgabe"] = [
        gkt.gk_niveau_14d.get(f"{t - pd.Timedelta(days=2):%Y-%m-%d}") for t in tw.index
    ]
    tw.index = tw.index.strftime("%Y-%m-%d")
    tw.round(2).to_csv(TAB / "tageswerte.csv")

    # Preis je Residuallast
    pr = []
    for name, a, b in ZEITRAEUME:
        x = h[(h.index >= pd.Timestamp(a, tz=TZ)) & (h.index < pd.Timestamp(b, tz=TZ))]
        for kl, g in x.groupby(klasse(x.rl)):
            pr.append(
                {
                    "reihe": f"Ist {name}",
                    "rl_klasse_gw": kl,
                    "stunden": len(g),
                    "preis_median": g.preis.median(),
                }
            )
    for name, a, b in (
        ("vor 09.12.", "2026-11-24", "2026-12-09"),
        ("09.-18.12.", "2026-12-09", "2026-12-19"),
        ("19.-23.12.", "2026-12-19", "2026-12-24"),
    ):
        x = st[(st.tag >= a) & (st.tag < b) & st.vorlauf.between(2, 4)]
        for kl, g in x.groupby(klasse(x.rl_modell)):
            pr.append(
                {
                    "reihe": f"Modell D+2..4 {name}",
                    "rl_klasse_gw": kl,
                    "stunden": len(g),
                    "preis_median": g.q50.median(),
                }
            )
    prt = pd.DataFrame(pr)
    prt = prt[prt.rl_klasse_gw != "nan"]
    prt.round(1).to_csv(TAB / "preis_je_residuallast.csv", index=False)

    # ---- Backtest -----------------------------------------------------------------------
    bt = inp["backtest"]
    p = pd.read_parquet(
        args.backtest, filters=[("target", "=", "da_price_de_lu"), ("method", "=", bt["methode"])]
    )
    p["tag"] = pd.to_datetime(p.ts.dt.tz_convert(TZ).dt.date)
    p["itag"] = pd.to_datetime(p.issue_time.dt.tz_convert(TZ).dt.date)
    p = p[p.lead_day.between(2, 7)]
    tag2 = p[p.lead_day == 2].groupby("tag").agg(q50=("q50", "mean"), ist=("actual", "mean"))
    fehler_add = tag2.q50 - tag2.ist
    fehler_log = np.log((tag2.ist / tag2.q50).clip(0.2, 5.0))
    fenster = {k: (str(v[0]), str(v[1])) for k, v in bt["fenster"].items()}
    raster = []
    for art in ("median", "mittel", "mult"):
        for n in RASTER_N:
            for alpha in RASTER_ALPHA:
                k = korrektur(fehler_log if art == "mult" else fehler_add, n, alpha, art)
                x = anwenden(p, k, art)
                for fn, (a, b) in fenster.items():
                    y = x[(x.tag >= a) & (x.tag <= b)]
                    for lead, g in (("D+2", y[y.lead_day == 2]), ("D+2..7", y)):
                        m0 = (g.q50 - g.actual).abs().mean()
                        m1 = (g.q50_k - g.actual).abs().mean()
                        raster.append(
                            {
                                "art": art,
                                "N": n,
                                "alpha": alpha,
                                "fenster": fn,
                                "vorlauf": lead,
                                "mae_roh": m0,
                                "mae_korr": m1,
                                "mae_aenderung_proz": (m1 / m0 - 1) * 100,
                            }
                        )
    rt = pd.DataFrame(raster)
    rt.round(3).to_csv(TAB / "backtest_korrektur.csv", index=False)

    # Auswahl außerhalb der Stichprobe: Raster auf 2024 wählen, 2025-01..2026-11 bewerten
    aus_von, aus_bis = (str(v) for v in bt["auswahl"]["waehlen"])
    test_von, test_bis = (str(v) for v in bt["auswahl"]["testen"])
    auswahl = []
    for art in ("median", "mittel"):
        for n in RASTER_N:
            for alpha in RASTER_ALPHA:
                x = anwenden(p, korrektur(fehler_add, n, alpha, art), art)
                za: dict[str, Any] = {"art": art, "N": n, "alpha": alpha}
                for name, a, b in (("waehlen", aus_von, aus_bis), ("testen", test_von, test_bis)):
                    y = x[(x.tag >= a) & (x.tag <= b)]
                    for lead, g in (("d2", y[y.lead_day == 2]), ("d2_7", y)):
                        m0 = (g.q50 - g.actual).abs().mean()
                        za[f"{name}_{lead}_proz"] = (
                            (g.q50_k - g.actual).abs().mean() / m0 - 1
                        ) * 100
                auswahl.append(za)
    at = pd.DataFrame(auswahl).sort_values("waehlen_d2_proz")
    at["rang_waehlen"] = range(1, len(at) + 1)
    at.round(2).to_csv(TAB / "backtest_auswahl.csv", index=False)

    kw = korrektur(fehler_add, WAHL_N, WAHL_ALPHA, WAHL_ART)
    xb = anwenden(p, kw, WAHL_ART)
    kg = korrektur_gk(p, "lead_day", h_lang, GK_BETA)
    xg = anwenden(p, kg, "median")
    for q in ("q10", "q50", "q90"):
        xb[f"{q}_g"] = xg[f"{q}_k"].to_numpy()
    zus = []
    for fn, (a, b) in fenster.items():
        y = xb[(xb.tag >= a) & (xb.tag <= b)]
        for lead, g in (("D+2", y[y.lead_day == 2]), ("D+2..7", y)):
            for s, name in VARIANTEN:
                zus.append(
                    {
                        "quelle": "backtest",
                        "fenster": fn,
                        "vorlauf": lead,
                        "variante": name,
                        "stunden": len(g),
                        **kennzahlen(g, s),
                    }
                )
    g2 = xb[xb.lead_day == 2]
    mon = g2.groupby(g2.tag.dt.strftime("%Y-%m")).apply(
        lambda z: pd.Series(
            {
                "bias_roh": (z.q50 - z.actual).mean(),
                "bias_korr": (z.q50_k - z.actual).mean(),
                "mae_roh": (z.q50 - z.actual).abs().mean(),
                "mae_korr": (z.q50_k - z.actual).abs().mean(),
                "bias_korr_gk": (z.q50_g - z.actual).mean(),
                "mae_korr_gk": (z.q50_g - z.actual).abs().mean(),
                "ist": z.actual.mean(),
            }
        )
    )
    mon.index.name = "monat"
    mon.round(2).to_csv(TAB / "backtest_monate.csv")

    # ---- dieselbe Korrektur live ----------------------------------------------------------
    lt2 = st[st.vorlauf == 2].groupby("tag").agg(q50=("q50", "mean"), ist=("actual", "mean"))
    kl_live = korrektur(lt2.q50 - lt2.ist, WAHL_N, WAHL_ALPHA, WAHL_ART)
    xl = anwenden(st, kl_live, WAHL_ART)
    st_t = st.assign(issue_time=(st.itag + pd.Timedelta(hours=13)).dt.tz_localize("UTC"))
    kg_live = korrektur_gk(st_t, "vorlauf", h_lang, GK_BETA)
    xgl = anwenden(st, kg_live, "median")
    for q in ("q10", "q50", "q90"):
        xl[f"{q}_g"] = xgl[f"{q}_k"].to_numpy()
    xl = xl[(xl.tag >= von) & (xl.tag <= bis) & xl.vorlauf.between(2, 7)]
    for f_von, f_bis in [(von, bis), *LIVE_PHASEN]:
        xf = xl[(xl.tag >= f_von) & (xl.tag <= f_bis)]
        for lead, g in (("D+2", xf[xf.vorlauf == 2]), ("D+2..7", xf)):
            for s, name in VARIANTEN:
                zus.append(
                    {
                        "quelle": "live",
                        "fenster": f"{f_von}..{f_bis}",
                        "vorlauf": lead,
                        "variante": name,
                        "stunden": len(g),
                        **kennzahlen(g, s),
                    }
                )
    tk = xl[xl.vorlauf == 2].groupby("tag").q50_k.mean()
    tw["p50_korrigiert"] = tk.reindex(pd.to_datetime(tw.index)).to_numpy()
    tg = xl[xl.vorlauf == 2].groupby("tag").q50_g.mean()
    tw["p50_korrigiert_gk"] = tg.reindex(pd.to_datetime(tw.index)).to_numpy()
    tw.round(2).to_csv(TAB / "tageswerte.csv")
    pd.DataFrame(zus).round(3).to_csv(TAB / "zusammenfassung.csv", index=False)
    lk = pd.DataFrame({"korrektur_eur_mwh": kl_live, "korrektur_gk_eur_mwh": kg_live})
    lk.index = lk.index.strftime("%Y-%m-%d")
    lk.index.name = "ausgabetag"
    lk = lk.loc[str(inp["ausgaben"]["von"]) : bis]
    lk.round(2).to_csv(TAB / "live_korrektur.csv")

    # ---- Grafiken -----------------------------------------------------------------------
    fig, ax = plt.subplots(
        2, 1, figsize=(10, 6.5), sharex=True, gridspec_kw={"height_ratios": [2, 1]}
    )
    x_t = pd.to_datetime(tw.index)
    ax[0].fill_between(
        x_t, tw.p10, tw.p90, color=FARBE["modell"], alpha=0.15, label="P10-P90 (Mittel der Stunden)"
    )
    ax[0].plot(x_t, tw.p50, "o-", color=FARBE["modell"], label="Prognose D+2 (P50)")
    ax[0].plot(x_t, tw.ist, "o-", color=FARBE["ist"], label="Ist")
    ax[0].plot(x_t, tw.p50_korrigiert, ":", color=FARBE["korr"], label="Korrektur einfach")
    ax[0].plot(x_t, tw.p50_korrigiert_gk, "o--", color=FARBE["gk"], label="Korrektur gk-bereinigt")
    ax[0].plot(x_t, tw.gk_niveau_ausgabe, "--", color=FARBE["rl"], label="gk_niveau der Ausgabe")
    ax[0].set_ylabel("EUR/MWh, Tagesmittel")
    ax[0].legend(fontsize=8, ncol=2)
    ax[0].set_title("Day-Ahead-Preis DE-LU: Champion D+2 gegen Ist")
    ax[1].bar(x_t, tw.rl_fehler, color=FARBE["rl"], width=0.7)
    ax[1].axhline(0, color="#888", lw=0.8)
    ax[1].set_ylabel("Residuallast\nModell - Ist (GW)")
    ax[1].xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))
    fig.tight_layout()
    fig.savefig(GRA / "tageswerte.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    mitten = {
        n: (a + b) / 2 for n, a, b in zip(RL_NAMEN, RL_KLASSEN[:-1], RL_KLASSEN[1:], strict=True)
    }
    for reihe, g in prt.groupby("reihe", sort=False):
        g = g[g.stunden >= 10]
        stil = "--" if str(reihe).startswith("Modell") else "-"
        ax.plot(g.rl_klasse_gw.map(mitten), g.preis_median, stil, marker="o", label=str(reihe))
    ax.set_xlabel("Residuallast (Last - Wind - PV), GW, Klassenmitte")
    ax.set_ylabel("Median Preis bzw. P50, EUR/MWh")
    ax.set_title("Preis je Residuallast: Markt fiel ab 09.12., Modell zog erst ab 19.12. nach")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(GRA / "preis_je_residuallast.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 4))
    mx = pd.to_datetime(mon.index)
    ax.bar(mx - pd.Timedelta(days=6), mon.bias_roh, width=12, color=FARBE["modell"], label="roh")
    ax.bar(
        mx + pd.Timedelta(days=6),
        mon.bias_korr_gk,
        width=12,
        color=FARBE["korr"],
        label="mit gk-bereinigter Niveaukorrektur (14 Tage, 75 %, beta 0,5)",
    )
    ax.axhline(0, color="#888", lw=0.8)
    ax.set_ylabel("Bias D+2, EUR/MWh")
    ax.set_title("Backtest Champion: Monatsbias D+2 (Modell - Ist)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(GRA / "backtest_monate.png", dpi=150)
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
        "fehlende_preisstunden_liefertage": int(
            h.preis[
                (h.index >= pd.Timestamp(von, tz=TZ))
                & (h.index < pd.Timestamp(bis, tz=TZ) + pd.Timedelta(days=1))
            ]
            .isna()
            .sum()
        ),
        "stunden_prognose_live": len(st),
        "ausgaben_ghcr": {k: digests[k] for k in sorted(digests)},
        "modelle_live": modelle,
        "backtest_datei_sha256": sha(args.backtest),
        "backtest_lauf": bt["lauf"],
        "backtest_stunden": len(p),
        "backtest_liefertage": [str(p.tag.min().date()), str(p.tag.max().date())],
        "stunden_ohne_modell_residuallast": int(w.rl_modell.isna().sum()),
        "live_korrektur_fenster": "für Ausgaben vor dem 08.12. weniger als 14 Liefertage "
        "(GHCR-Ausgaben erst ab 22.11., mindestens 7)",
        "korrektur_gewaehlt": {"N": WAHL_N, "alpha": WAHL_ALPHA, "art": WAHL_ART},
        "korrektur_gk_beta": GK_BETA,
        "annahmen": [
            "Echte Preisprognose für Tag X ist die Ausgabe X-2 (X-1 enthält das Auktionsergebnis)",
            "Backtest: jede Ausgabe (2, 8, 14 oder 20 UTC je Tag) mit lead_day 2..7; Korrektur am "
            "Ausgabetag i nur aus Liefertagen bis i-1",
            "Backtest-Modelle je Faltung bis 6 Monate alt (fold_months 6), das Live-Modell wird "
            "öfter neu trainiert; der Nutzen der Korrektur kann live kleiner sein",
            "gk_niveau nachgerechnet mit SMARD-Residuallast 4359, Fensterende 11 UTC am Ausgabetag",
        ],
    }
    (TAB / "lauf.json").write_text(json.dumps(lauf, indent=1, ensure_ascii=False) + "\n")
    pd.set_option("display.width", 250)
    print(vorlauf.round(2).head(6).to_string())
    print(tw.round(1).to_string())
    print(pd.DataFrame(zus).round(2).to_string())
    sel = rt[(rt.vorlauf == "D+2")].pivot_table(
        index=["art", "N", "alpha"], columns="fenster", values="mae_aenderung_proz"
    )
    print(sel.round(1).sort_values("roll24").head(8).to_string())


if __name__ == "__main__":
    main()
