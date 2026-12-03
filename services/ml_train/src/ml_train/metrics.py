"""Fehlermaße für Punkt- und Quantilprognosen, gruppiert nach Horizont und Lage.

@relation(SWA-MLT-METRICS, scope=file)
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import numpy as np
import pandas as pd

from ml_train.calendar import BERLIN

SEASONS = {
    12: "Winter",
    1: "Winter",
    2: "Winter",
    3: "Frühling",
    4: "Frühling",
    5: "Frühling",
    6: "Sommer",
    7: "Sommer",
    8: "Sommer",
    9: "Herbst",
    10: "Herbst",
    11: "Herbst",
}


def pinball(y: np.ndarray, pred: np.ndarray, q: float) -> np.ndarray:
    """@relation(SWR-MLT-041, scope=function)"""
    d = y - pred
    out: np.ndarray = np.maximum(q * d, (q - 1) * d)
    return out


def add_context(pred: pd.DataFrame) -> pd.DataFrame:
    """Spalten für Gruppen: Jahreszeit, Jahr, Liefertag (Ortszeit)."""
    local = pd.DatetimeIndex(pred["ts"]).tz_convert(BERLIN)
    pred = pred.copy()
    pred["season"] = [SEASONS[m] for m in local.month]
    pred["year"] = local.year
    pred["day"] = local.date
    return pred


#: Anteil der höchsten Ist-Werte je Ziel und Monat, die als Spitzenstunden zählen
PEAK_SHARE = 0.1


def peak_rows(pred: pd.DataFrame) -> np.ndarray:
    """Spitzenstunden: Ist-Wert unter den oberen :data:`PEAK_SHARE` seines Ziels im selben
    Monat (Ortszeit).

    Die Schwelle kommt aus den Ist-Werten je Lieferstunde (jede Stunde einmal, über alle
    Verfahren und Vorlauftage der übergebenen Zeilen), damit jedes Verfahren dieselben
    Spitzenstunden bekommt, auch wenn ihm Prognosen fehlen. Monatsweise, damit Spitzen in jedem
    Preisniveau zählen, nicht nur 2022.

    @relation(SWR-MLT-049, scope=function)
    """
    if pred.empty or "ts" not in pred:
        return np.zeros(len(pred), dtype=bool)
    ts = pd.to_datetime(pred["ts"], utc=True)
    df = pd.DataFrame(
        {
            "target": pred["target"].to_numpy() if "target" in pred else "",
            "ts": ts.to_numpy(),
            "month": pd.DatetimeIndex(ts).tz_convert(BERLIN).strftime("%Y-%m").to_numpy(),
            "actual": pred["actual"].to_numpy(dtype=np.float64),
        }
    )
    hours = df[np.isfinite(df["actual"])].drop_duplicates(["target", "ts"])
    thr = hours.groupby(["target", "month"])["actual"].quantile(1 - PEAK_SHARE).rename("thr")
    t = df.join(thr, on=["target", "month"])["thr"].to_numpy()
    out: np.ndarray = np.isfinite(df["actual"].to_numpy()) & (df["actual"].to_numpy() >= t)
    return out


def score(pred: pd.DataFrame, by: Sequence[str]) -> pd.DataFrame:
    """Kennzahlen je Gruppe. Erwartet ``actual``, ``q50`` und optional ``q10``/``q90``.

    Dazu dieselben Maße nur über die Spitzenstunden (:func:`peak_rows`, Endung ``_spitze``),
    der Anteil der Spitzenstunden über P90 und das 95-%-Quantil des Betrags der
    Tagesmittelabweichung (``tagesfehler_p95``, je Ausgabe und Liefertag).

    @relation(SWR-MLT-041, SWR-MLT-049, scope=function)
    """
    ok = np.isfinite(pred["actual"]) & np.isfinite(pred["q50"])
    # Spitzenstunden aus allen Ist-Werten, bevor Zeilen ohne Prognose herausfallen
    peak_all = peak_rows(pred)
    p = pred[ok].copy()
    p["err"] = p["q50"] - p["actual"]
    p["abs"] = p["err"].abs()
    p["sq"] = p["err"] ** 2
    has_q = (
        p["q10"].notna().to_numpy() & p["q90"].notna().to_numpy()
        if "q10" in p and "q90" in p
        else np.zeros(len(p), dtype=bool)
    )
    y = p["actual"].to_numpy()
    if has_q.any():
        q10, q50, q90 = (p[c].to_numpy() for c in ("q10", "q50", "q90"))
        pb = (pinball(y, q10, 0.1) + pinball(y, q50, 0.5) + pinball(y, q90, 0.9)) / 3
        p["pinball"] = np.where(has_q, pb, np.nan)
        p["covered"] = np.where(has_q, (y >= q10) & (y <= q90), np.nan)
    else:
        p["pinball"] = np.nan
        p["covered"] = np.nan
    # Pinball nur über den Median (= MAE/2) ist auch für Punktprognosen definiert
    p["pinball50"] = p["abs"] / 2
    peak = peak_all[ok.to_numpy()]
    for c in ("abs", "err", "pinball", "pinball50"):
        p[f"{c}_spitze"] = np.where(peak, p[c], np.nan)
    above = (y > p["q90"].to_numpy()) if "q90" in p else np.zeros(len(p), dtype=bool)
    p["ueber_p90_spitze"] = np.where(peak & has_q, above, np.nan)
    g = p.groupby(list(by), observed=True)
    out = pd.DataFrame(
        {
            "n": g.size(),
            "mae": g["abs"].mean(),
            "rmse": np.sqrt(g["sq"].mean()),
            "bias": g["err"].mean(),
            "pinball": g["pinball"].mean(),
            "pinball50": g["pinball50"].mean(),
            "coverage80": g["covered"].mean(),
            "n_spitze": g["abs_spitze"].count(),
            "mae_spitze": g["abs_spitze"].mean(),
            "bias_spitze": g["err_spitze"].mean(),
            "pinball_spitze": g["pinball_spitze"].mean(),
            "pinball50_spitze": g["pinball50_spitze"].mean(),
            "ueber_p90_spitze": g["ueber_p90_spitze"].mean(),
        }
    )
    day_keys = [k for k in ("issue_time", "day") if k in p and k not in by]
    if day_keys and "day" in p:
        daily = p.groupby([*by, *day_keys], observed=True)["err"].mean().abs()
        p95 = daily.groupby(level=list(range(len(by))), observed=True).quantile(0.95)
        out["tagesfehler_p95"] = p95.reindex(out.index)
    else:
        out["tagesfehler_p95"] = np.nan
    return out.reset_index()


def daily_rank_corr(pred: pd.DataFrame, by: Sequence[str]) -> pd.DataFrame:
    """Mittlere Rangkorrelation (Spearman) der Stunden je Liefertag, z. B. für Lastverschiebung.

    @relation(SWR-MLT-041, scope=function)
    """
    p = pred[np.isfinite(pred["actual"]) & np.isfinite(pred["q50"])]
    keys = [*by, "issue_time", "day"]

    def rho(g: pd.DataFrame) -> float:
        if len(g) < 12:
            return np.nan
        return float(g["q50"].rank().corr(g["actual"].rank()))

    per_day = p.groupby(keys, observed=True)[["q50", "actual"]].apply(rho).rename("rho")
    return per_day.groupby(list(by), observed=True).mean().rename("rank_corr_day").reset_index()


def common_rows(pred: pd.DataFrame, methods: Sequence[str]) -> pd.DataFrame:
    """Nur Zeilen (Ziel, Ausgabe, Stunde), für die alle ``methods`` eine Prognose haben.

    Je Ziel zählen nur die Verfahren, die es für dieses Ziel überhaupt gibt.

    @relation(SWR-MLT-041, scope=function)
    """
    p = pred[pred["method"].isin(methods) & np.isfinite(pred["q50"])]
    parts = []
    key = ["issue_time", "ts"]
    for _, g in p.groupby("target"):
        n = g["method"].nunique()
        cnt = g.groupby(key)["method"].nunique()
        full = cnt[cnt == n].index
        parts.append(g.set_index(key).loc[lambda d, f=full: d.index.isin(f)].reset_index())
    return pd.concat(parts, ignore_index=True) if parts else p


def issue_days(pred: pd.DataFrame) -> pd.Series:
    """Ausgabetag (UTC-Datum) je Zeile, wie bei den Testfenstern des Backtests."""
    return pd.to_datetime(pred["issue_time"], utc=True).dt.date


def in_window(pred: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Nur Zeilen mit Ausgabetag in ``[start, end]``.

    @relation(SWR-MLT-042, scope=function)
    """
    d = issue_days(pred)
    return pred[((d >= start) & (d <= end)).to_numpy()]


def covers_window(pred: pd.DataFrame, start: date, end: date) -> bool:
    """Reichen die Ausgabetage der Prognosen vom ersten bis zum letzten Tag des Fensters?

    Lücken innerhalb (fehlende Wetterläufe) zählen nicht, nur die Ränder: Ein Lauf, der erst
    im Fenster beginnt oder vor seinem Ende aufhört, ist nicht vergleichbar.

    @relation(SWR-MLT-042, scope=function)
    """
    if pred.empty:
        return False
    d = issue_days(pred)
    return bool(d.min() <= start and d.max() >= end)


#: Reihenfolge der Jahreszeiten in Tabellen
SEASON_ORDER = ["Winter", "Frühling", "Sommer", "Herbst"]


def season_comparison(pred: pd.DataFrame) -> pd.DataFrame:
    """Verfahren gegeneinander je Ziel und Jahreszeit (alle Vorlauftage zusammen).

    Gerechnet auf den gemeinsamen Zeilen der Verfahren je Ziel, damit alle dieselben Stunden
    sehen. Die Prognosen Dritter (``bench_*``) gibt es nur für D+1; sie würden die gemeinsamen
    Zeilen auf den Folgetag beschränken und bleiben deshalb außen vor. Spalten: ``rank`` nach
    MAE innerhalb von Ziel und Jahreszeit (1 = bestes Verfahren), ``vs_best`` = MAE relativ zum
    besten Verfahren (0,05 = 5 % schlechter); dazu eine Zeile ``season = all`` je Verfahren.

    @relation(SWR-MLT-043, scope=function)
    """
    methods = sorted(m for m in pred["method"].unique() if not str(m).startswith("bench_"))
    if not methods:
        return pd.DataFrame()
    ctx = add_context(common_rows(pred, methods))
    m = pd.concat(
        [
            score(ctx, ["target", "season", "method"]),
            score(ctx, ["target", "method"]).assign(season="all"),
        ],
        ignore_index=True,
    )
    g = m.groupby(["target", "season"])["mae"]
    m["rank"] = g.rank(method="min").astype(int)
    m["vs_best"] = m["mae"] / g.transform("min") - 1
    order = {s: i for i, s in enumerate([*SEASON_ORDER, "all"])}
    m = m.sort_values(
        ["target", "season", "rank"], key=lambda c: c.map(order) if c.name == "season" else c
    )
    return m.reset_index(drop=True)
