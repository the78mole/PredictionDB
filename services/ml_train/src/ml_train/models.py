"""Quantil-Modelle (LightGBM) in zwei Stufen und einfache Vergleichsverfahren.

Stufe 1 sagt Last, Wind und PV vorher, Stufe 2 den Preis mit den Stufe-1-Prognosen und der
daraus gerechneten Residuallast als Eingang (ARCHITEKTUR.md 7.3). Damit Stufe 2 im Training
nicht mit zu guten Stufe-1-Werten lernt, bekommt sie dort Out-of-Fold-Prognosen aus zeitlich
zusammenhängenden Blöcken.

Wind und PV werden als Kapazitätsfaktor gelernt (Ziel durch installierte Leistung), weil
Entscheidungsbäume nicht über den Bestand der Trainingszeit hinaus extrapolieren. Der Preis
kann relativ zum Mittel der letzten bekannten Tage gelernt werden (``center``), damit
Preisniveaus wie 2022 nicht als feste Werte gelernt werden, und zusätzlich durch ein
Niveaumerkmal geteilt werden (``Variant.scale``, z. B. den Grenzkostenindex): Dann lernt das
Modell Abweichungen relativ zum Brennstoff- und CO2-Niveau statt in EUR/MWh.

Mit ``calibration.months`` werden die äußeren Quantile je Vorlauftag nachkalibriert
(``CalibrationConfig``): Quantil-Bäume sind auf den Trainingsdaten zu sicher, das Band P10-P90
enthielt im Backtest nur 55-70 % statt 80 % der Ist-Werte.

@relation(SWA-MLT-MODELS, scope=file)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from ml_train.config import (
    SCARCITY_FROM_GW,
    CalibrationConfig,
    LgbmParams,
    ModelConfig,
    StageTarget,
    Variant,
)
from ml_train.dataset import FeatureFrame
from ml_train.jobs import Progress, no_progress
from ml_train.merit_order import Z90, MeritOrderCurve

#: Eingänge der Stufe 2 aus Stufe 1
RESIDUAL = "s1_residual_load"
#: Merkmale der Merit-Order-Basis (aus Stufe 1, Grenzkostenniveau und GEFS-Streuung)
MO_COLUMNS = ["mo_z", "mo_preis", "mo_preis_ens", "mo_preis_hoch"]
#: Bezug von ``merit_order: misch``: Mittel aus Kurvenpreis und ``center`` des Preisziels
MO_MIX = "mo_misch"
#: Bezugsniveau der Merit-Order-Kurve (Gruppe ``grenzkosten``)
MO_LEVEL = "gk_niveau"
#: Streuung der GEFS-Kapazitätsfaktoren und der zugehörige Bestand (MW) für die Streuung der
#: Residuallast; fehlende Spalten zählen als 0
MO_SPREAD = [
    ("wx_en_de_wind_on_wind_cf_std", "cap_wind_on"),
    ("wx_en_de_wind_off_wind_cf_std", "cap_wind_off"),
    ("wx_en_de_pv_pv_cf_std", "cap_pv"),
]


def lgb_params(p: LgbmParams) -> dict[str, Any]:
    return {
        "num_leaves": p.num_leaves,
        "learning_rate": p.learning_rate,
        "min_data_in_leaf": p.min_child_samples,
        "bagging_fraction": p.subsample,
        "bagging_freq": p.subsample_freq,
        "feature_fraction": p.colsample_bytree,
        "lambda_l2": p.reg_lambda,
        "num_threads": p.n_jobs,
        "verbose": -1,
        "seed": 42,
    }


def qname(q: float) -> str:
    return f"q{round(q * 100):02d}"


def _ordered(raw: np.ndarray, quantiles: list[float]) -> np.ndarray:
    """Quantile ohne Kreuzungen, der Median bleibt dabei unverändert.

    Die Kalibrierung verschiebt nur die äußeren Quantile. Ein bloßes Sortieren aller Spalten
    machte aus einem unter P50 verschobenen P90 den Median; deshalb werden die unteren Quantile
    nach oben und die oberen nach unten am Median begrenzt.

    @relation(SWR-MLT-031, scope=function)
    """
    if 0.5 not in quantiles:
        return np.sort(raw, axis=1)
    m = quantiles.index(0.5)
    med = raw[:, m : m + 1]
    lo = np.minimum(np.sort(raw[:, :m], axis=1), med)
    hi = np.maximum(np.sort(raw[:, m + 1 :], axis=1), med)
    return np.hstack([lo, med, hi])


@dataclass
class QuantileModel:
    """@relation(SWR-MLT-030, scope=class)"""

    target: str
    quantiles: list[float]
    features: list[str]
    params: LgbmParams
    normalize_by: list[str] = field(default_factory=list)
    center: str | None = None
    scale: str | None = None
    boosters: dict[str, lgb.Booster] = field(default_factory=dict)
    #: Verschiebung je Vorlauftag und Quantil im Lernraum (Kalibrierung), sonst 0
    shifts: dict[int, dict[str, float]] = field(default_factory=dict)
    #: zusätzliche Verschiebung je Klasse von ``class_col`` (Grenzen ``class_edges``), Schlüssel
    #: ist die Klassennummer (0 = unter der ersten Grenze)
    class_col: str | None = None
    class_edges: list[float] = field(default_factory=list)
    class_shifts: dict[int, dict[str, float]] = field(default_factory=dict)
    #: Korrektur je Vorlauftag im Lernraum (``Variant.calibrate_median``): Stützstellen des
    #: rohen Medians und Verschiebung aller Quantile dort, linear dazwischen, außen konstant
    median_map: dict[int, tuple[list[float], list[float]]] = field(default_factory=dict)

    def _scale(self, X: pd.DataFrame) -> np.ndarray:
        out = np.ones(len(X))
        if self.normalize_by:
            cap = X[self.normalize_by].sum(axis=1).to_numpy(dtype=np.float64)
            out = np.where(cap > 0, cap, np.nan)
        if self.scale is not None:
            lvl = X[self.scale].to_numpy(dtype=np.float64)
            out = out * np.where(lvl > 0, lvl, np.nan)
        return out

    def _offset(self, X: pd.DataFrame) -> np.ndarray:
        if self.center is None:
            return np.zeros(len(X))
        out: np.ndarray = X[self.center].to_numpy(dtype=np.float64)
        return out

    def fit(
        self,
        X: pd.DataFrame,
        y: pd.Series | np.ndarray,
        weight: np.ndarray | None = None,
    ) -> QuantileModel:
        """@relation(SWR-MLT-030, SWR-MLT-036, scope=function)"""
        yy = (np.asarray(y, dtype=np.float64) - self._offset(X)) / self._scale(X)
        ok = np.isfinite(yy)
        Xf = X.loc[ok, self.features]
        params = lgb_params(self.params)
        w = None if weight is None else np.asarray(weight, dtype=np.float64)[ok]
        data = lgb.Dataset(Xf, yy[ok], weight=w, free_raw_data=True)
        for q in self.quantiles:
            self.boosters[qname(q)] = lgb.train(
                {**params, "objective": "quantile", "alpha": q},
                data,
                num_boost_round=self.params.n_estimators,
            )
        return self

    def _raw(self, X: pd.DataFrame) -> np.ndarray:
        Xf = X[self.features]
        raw = np.column_stack([self.boosters[qname(q)].predict(Xf) for q in self.quantiles])
        if self.median_map and 0.5 in self.quantiles:
            raw = raw + self.median_delta(X, raw[:, self.quantiles.index(0.5)])[:, None]
        return raw

    def median_delta(self, X: pd.DataFrame, med: np.ndarray) -> np.ndarray:
        """Verschiebung je Zeile aus ``median_map`` für den rohen Median ``med`` (Lernraum).

        @relation(SWR-MLT-038, scope=function)
        """
        out = np.zeros(len(med))
        if not self.median_map or "lead_day" not in X:
            return out
        lead = X["lead_day"].to_numpy()
        for d, (xs, ds) in self.median_map.items():
            rows = (lead == d) & np.isfinite(med)
            if rows.any():
                out[rows] = np.interp(med[rows], xs, ds)
        return out

    def _classes(self, X: pd.DataFrame) -> np.ndarray | None:
        if self.class_col is None or not self.class_edges or self.class_col not in X:
            return None
        v = X[self.class_col].to_numpy(dtype=np.float64)
        out: np.ndarray = np.digitize(np.nan_to_num(v, nan=-np.inf), self.class_edges)
        return out

    def _shifted(self, X: pd.DataFrame, raw: np.ndarray) -> np.ndarray:
        """Kalibrierte Rohwerte: Verschiebung je Vorlauftag, dann je Klasse.

        @relation(SWR-MLT-031, SWR-MLT-037, scope=function)
        """
        raw = raw.copy()
        if self.shifts and "lead_day" in X:
            lead = X["lead_day"].to_numpy()
            for d, sh in self.shifts.items():
                rows = lead == d
                for j, q in enumerate(self.quantiles):
                    raw[rows, j] += sh.get(qname(q), 0.0)
        cls = self._classes(X) if self.class_shifts else None
        if cls is not None:
            for c, sh in self.class_shifts.items():
                rows = cls == c
                for j, q in enumerate(self.quantiles):
                    raw[rows, j] += sh.get(qname(q), 0.0)
        return raw

    def predict(self, X: pd.DataFrame) -> pd.DataFrame:
        raw = _ordered(self._shifted(X, self._raw(X)), self.quantiles)
        vals = raw * self._scale(X)[:, None] + self._offset(X)[:, None]
        return pd.DataFrame(vals, index=X.index, columns=[qname(q) for q in self.quantiles])

    def calibration_shifts(
        self, X: pd.DataFrame, y: pd.Series | np.ndarray, cal: CalibrationConfig
    ) -> dict[int, dict[str, float]]:
        """Verschiebung je Vorlauftag, damit jedes äußere Quantil q auf ``X``/``y`` (Daten, die
        dieses Modell nicht gesehen hat) wirklich den Anteil q der Ist-Werte unterschreitet.

        @relation(SWR-MLT-031, scope=function)
        """
        r = (np.asarray(y, dtype=np.float64) - self._offset(X)) / self._scale(X)
        raw = self._raw(X)
        ok = np.isfinite(r) & np.isfinite(raw).all(axis=1)
        lead = X["lead_day"].to_numpy()
        out: dict[int, dict[str, float]] = {}
        for d in np.unique(lead[ok]):
            rows = ok & (lead == d)
            n = int(rows.sum())
            if n < cal.min_rows:
                continue
            sh = {}
            for j, q in enumerate(self.quantiles):
                if q == 0.5:
                    continue
                # endliche Stichprobe: Quantilstufe wie bei konformaler Vorhersage nach außen
                level = min(1.0, q * (n + 1) / n) if q > 0.5 else max(0.0, (q * (n + 1) - 1) / n)
                sh[qname(q)] = float(np.quantile(r[rows] - raw[rows, j], level))
            out[int(d)] = sh
        return out

    def calibration_class_shifts(
        self,
        X: pd.DataFrame,
        y: pd.Series | np.ndarray,
        cal: CalibrationConfig,
        lead_shifts: dict[int, dict[str, float]],
    ) -> dict[int, dict[str, float]]:
        """Zusätzliche Verschiebung je Klasse von ``class_col``, nach der je Vorlauftag.

        Über alle Vorlauftage einer Klasse gerechnet, damit auch die seltene Klasse hoher
        Residuallast genug Zeilen hat. Klassen mit weniger als ``cal.min_rows`` Zeilen bleiben
        ohne eigene Verschiebung.

        @relation(SWR-MLT-037, scope=function)
        """
        cls = self._classes(X)
        if cls is None:
            return {}
        r = (np.asarray(y, dtype=np.float64) - self._offset(X)) / self._scale(X)
        saved, self.shifts, self.class_shifts = self.shifts, lead_shifts, {}
        try:
            raw = self._shifted(X, self._raw(X))
        finally:
            self.shifts = saved
        ok = np.isfinite(r) & np.isfinite(raw).all(axis=1)
        out: dict[int, dict[str, float]] = {}
        for c in np.unique(cls[ok]):
            rows = ok & (cls == c)
            n = int(rows.sum())
            if n < cal.min_rows:
                continue
            sh = {}
            for j, q in enumerate(self.quantiles):
                if q == 0.5:
                    continue
                level = min(1.0, q * (n + 1) / n) if q > 0.5 else max(0.0, (q * (n + 1) - 1) / n)
                sh[qname(q)] = float(np.quantile(r[rows] - raw[rows, j], level))
            out[int(c)] = sh
        return out

    # --- Ablage ------------------------------------------------------------------------------

    def save(self, out: Path) -> dict[str, Any]:
        files = {}
        for name, b in self.boosters.items():
            f = f"{self.target}_{name}.txt"
            (out / f).write_text(b.model_to_string())
            files[name] = f
        return {
            "target": self.target,
            "quantiles": self.quantiles,
            "features": self.features,
            "normalize_by": self.normalize_by,
            "center": self.center,
            "scale": self.scale,
            "files": files,
            "shifts": {str(d): sh for d, sh in self.shifts.items()},
            "class_col": self.class_col,
            "class_edges": self.class_edges,
            "class_shifts": {str(c): sh for c, sh in self.class_shifts.items()},
            "median_map": {str(d): [xs, ds] for d, (xs, ds) in self.median_map.items()},
        }

    @classmethod
    def load(cls, d: dict[str, Any], base: Path, params: LgbmParams) -> QuantileModel:
        m = cls(
            d["target"],
            d["quantiles"],
            d["features"],
            params,
            d["normalize_by"],
            d["center"],
            d.get("scale"),
        )
        for name, f in d["files"].items():
            m.boosters[name] = lgb.Booster(model_str=(base / f).read_text())
        m.shifts = {int(k): v for k, v in d.get("shifts", {}).items()}
        m.class_col = d.get("class_col")
        m.class_edges = list(d.get("class_edges", []))
        m.class_shifts = {int(k): v for k, v in d.get("class_shifts", {}).items()}
        m.median_map = {
            int(k): (list(v[0]), list(v[1])) for k, v in d.get("median_map", {}).items()
        }
        return m


def fit_median_map(
    x: np.ndarray, r: np.ndarray, lead: np.ndarray, n_bins: int = 20, min_rows: int = 200
) -> dict[int, tuple[list[float], list[float]]]:
    """Monotone Korrektur des Medians je Vorlauftag aus Prognose ``x`` und Ist ``r``.

    Je Vorlauftag werden die Zeilen nach ``x`` in bis zu ``n_bins`` gleich große Klassen mit
    mindestens ``min_rows`` Zeilen geteilt. Stützstelle ist der Median von ``x`` je Klasse,
    der korrigierte Wert der Median von ``r``, nach oben monoton gemacht, damit eine höhere
    Prognose nie zu einem niedrigeren Wert führt.

    @relation(SWR-MLT-038, scope=function)
    """
    ok = np.isfinite(x) & np.isfinite(r)
    out: dict[int, tuple[list[float], list[float]]] = {}
    for d in np.unique(lead[ok]):
        rows = ok & (lead == d)
        xs, rs = x[rows], r[rows]
        k = min(n_bins, len(xs) // min_rows)
        if k < 2:
            continue
        parts = np.array_split(np.argsort(xs, kind="stable"), k)
        kx = np.array([np.median(xs[c]) for c in parts])
        kc = np.maximum.accumulate(np.array([np.median(rs[c]) for c in parts]))
        keep = np.r_[True, np.diff(kx) > 0]
        out[int(d)] = (kx[keep].tolist(), (kc - kx)[keep].tolist())
    return out


def blocked_folds(issue_times: pd.Series, k: int) -> np.ndarray:
    """Blocknummer 0..k-1 je Zeile nach Ausgabezeitpunkt (zeitlich zusammenhängend).

    @relation(SWR-MLT-030, scope=function)
    """
    uniq = np.sort(issue_times.unique())
    edges = np.array_split(np.arange(len(uniq)), k)
    block = {}
    for b, ix in enumerate(edges):
        for i in ix:
            block[uniq[i]] = b
    out: np.ndarray = issue_times.map(block).to_numpy()
    return out


class TwoStageModel:
    """Eine Modellvariante: Stufe-1- und Stufe-2-Modelle mit gemeinsamer Merkmalsauswahl.

    @relation(SWR-MLT-030, scope=class)
    """

    def __init__(self, cfg: ModelConfig, variant: Variant) -> None:
        self.cfg = cfg
        self.variant = variant
        self.stage1: dict[str, QuantileModel] = {}
        self.stage2: dict[str, QuantileModel] = {}
        #: Vorlauftage, für die das Modell gelernt hat (ältere Versionen: 1 bis 7)
        self.lead_days: list[int] = list(cfg.issue.lead_days)
        #: Merit-Order-Kurve, beim Training angepasst (nur mit ``variant.merit_order``)
        self.merit_order: MeritOrderCurve | None = None

    # Merkmale je Ziel -------------------------------------------------------------------------

    def _base_features(self, frame: FeatureFrame) -> list[str]:
        groups = [g for g in self.variant.groups if g != "stage1"]
        return frame.columns(groups)

    def _model(self, t: StageTarget, features: list[str], frame: FeatureFrame) -> QuantileModel:
        normalize = [c for c in t.normalize_by if c in frame.X.columns]
        center = t.center if t.center and t.center in frame.X.columns else None
        scale = self._scale_column(t, frame)
        if normalize:
            # Bestand wirkt sonst wie ein Zeitindex: Außerhalb der Trainingsspanne landet jede
            # Prognose im Blatt der letzten Trainingsmonate (gemessen: +6 GW Bias Wind 2024)
            features = [f for f in features if not f.startswith("cap_")]
        price = t.role == "price"
        if price and self.variant.merit_order == "basis":
            center = "mo_preis"
        elif price and self.variant.merit_order == "misch":
            center = MO_MIX
        m = QuantileModel(
            t.code, self.cfg.quantiles, features, self.cfg.lgbm, normalize, center, scale
        )
        if price and self.variant.calibrate_residual_gw and self.uses_stage1:
            m.class_col = RESIDUAL
            m.class_edges = [g * 1000.0 for g in sorted(self.variant.calibrate_residual_gw)]
        return m

    def _scale_column(self, t: StageTarget, frame: FeatureFrame) -> str | None:
        """@relation(SWR-MLT-027, scope=function)"""
        col = self.variant.scale.get(t.code)
        if col is not None and col not in frame.X.columns:
            raise ValueError(f"Variante {self.variant.name!r}: Bezugsspalte {col!r} fehlt")
        return col

    @property
    def uses_stage1(self) -> bool:
        return "stage1" in self.variant.groups

    @property
    def uses_merit_order(self) -> bool:
        return self.variant.merit_order != "aus"

    def _actual_residual_gw(self, frame: FeatureFrame) -> np.ndarray:
        """Ist-Residuallast (GW) aus den Zielen der Stufe 1."""
        load = [t.code for t in self.cfg.stage1 if t.role == "load"]
        gen = [t.code for t in self.cfg.stage1 if t.role == "generation"]
        r = frame.y[load].sum(axis=1, min_count=len(load))
        if gen:
            r = r - frame.y[gen].sum(axis=1, min_count=len(gen))
        out: np.ndarray = r.to_numpy(dtype=np.float64) / 1000.0
        return out

    def _fit_merit_order(self, frame: FeatureFrame) -> None:
        """Kurve auf Ist-Residuallast und Preis/Grenzkostenniveau der Trainingsdaten.

        Jede Lieferstunde zählt einmal; das jüngste Jahr fünffach, jedes davor eins weniger
        (mindestens 1), weil der Knick mit dem Kraftwerkspark wandert.

        @relation(SWR-MLT-035, scope=function)
        """
        groups = self.variant.groups
        if not self.uses_stage1 or "grenzkosten" not in groups or MO_LEVEL not in frame.X.columns:
            raise ValueError(
                f"Variante {self.variant.name!r}: merit_order braucht stage1 und grenzkosten"
            )
        price = [t.code for t in self.cfg.stage2 if t.role == "price"]
        if len(price) != 1:
            # eine Kurve, ein Bezug ``mo_preis``: mehrere Preisziele bräuchten je eine eigene
            raise ValueError(f"merit_order braucht genau ein Preisziel in Stufe 2, nicht {price}")
        df = pd.DataFrame(
            {
                "ts": frame.meta["ts"].to_numpy(),
                "r": self._actual_residual_gw(frame),
                "z": frame.y[price[0]].to_numpy(dtype=np.float64)
                / frame.X[MO_LEVEL].to_numpy(dtype=np.float64),
            }
        ).dropna()
        df = df.drop_duplicates("ts")
        years = np.asarray(pd.DatetimeIndex(df["ts"]).year, dtype=np.float64)
        w = np.clip(5 - (years.max() - years), 1, None)
        self.merit_order = MeritOrderCurve.fit(df["r"].to_numpy(), df["z"].to_numpy(), w)

    def _residual_sigma_gw(self, X: pd.DataFrame) -> np.ndarray:
        """Streuung der Residuallast aus dem GEFS-Ensemble (GW), Wind an Land und auf See
        voll korreliert, PV unabhängig davon; ohne Ensemble 0."""

        def part(std: str, cap: str) -> np.ndarray:
            if std not in X or cap not in X:
                return np.zeros(len(X))
            v = X[std].to_numpy(dtype=np.float64) * X[cap].to_numpy(dtype=np.float64)
            out: np.ndarray = np.nan_to_num(v, nan=0.0) / 1000.0
            return out

        wind = part(*MO_SPREAD[0]) + part(*MO_SPREAD[1])
        out: np.ndarray = np.sqrt(wind**2 + part(*MO_SPREAD[2]) ** 2)
        return out

    def _with_merit_order(self, X: pd.DataFrame) -> pd.DataFrame:
        """@relation(SWR-MLT-035, scope=function)"""
        assert self.merit_order is not None
        r = X[RESIDUAL].to_numpy(dtype=np.float64) / 1000.0
        lvl = X[MO_LEVEL].to_numpy(dtype=np.float64)
        s = self._residual_sigma_gw(X)
        mo = self.merit_order
        X["mo_z"] = mo.z(r)
        X["mo_preis"] = lvl * X["mo_z"].to_numpy()
        X["mo_preis_ens"] = lvl * mo.z_mean(r, s)
        X["mo_preis_hoch"] = lvl * mo.z(r + Z90 * s)
        if self.variant.merit_order == "misch":
            X[MO_MIX] = self._mix(X)
        return X

    def _mix(self, X: pd.DataFrame) -> np.ndarray:
        """Halb Kurvenpreis, halb bisheriger Bezug des Preisziels; ohne Bezug der Kurvenpreis.

        @relation(SWR-MLT-035, scope=function)
        """
        mo: np.ndarray = X["mo_preis"].to_numpy(dtype=np.float64)
        price = [t for t in self.cfg.stage2 if t.role == "price"]
        col = price[0].center if price else None
        if not col or col not in X:
            return mo
        ref = X[col].to_numpy(dtype=np.float64)
        out: np.ndarray = np.where(np.isfinite(ref), 0.5 * (mo + ref), mo)
        return out

    def _weights(self, t: StageTarget, frame: FeatureFrame) -> np.ndarray | None:
        """Gewichte knapper Stunden für den Preis (``variant.scarcity_weight``).

        @relation(SWR-MLT-036, scope=function)
        """
        sw = self.variant.scarcity_weight
        if sw <= 0 or t.role != "price" or not self.uses_stage1:
            return None
        over = (self._actual_residual_gw(frame) - SCARCITY_FROM_GW) / 10.0
        out: np.ndarray = 1.0 + sw * np.clip(np.nan_to_num(over, nan=0.0), 0.0, 2.0)
        return out

    def _with_stage1(self, X: pd.DataFrame, s1: dict[str, np.ndarray]) -> pd.DataFrame:
        X = X.copy()
        for code, v in s1.items():
            X[f"s1_{code}"] = v
        gen = [f"s1_{t.code}" for t in self.cfg.stage1 if t.role == "generation"]
        load = [f"s1_{t.code}" for t in self.cfg.stage1 if t.role == "load"]
        if load:
            X[RESIDUAL] = X[load].sum(axis=1) - (X[gen].sum(axis=1) if gen else 0.0)
            if self.uses_merit_order and self.merit_order is not None:
                X = self._with_merit_order(X)
        return X

    def stage1_columns(self) -> list[str]:
        cols = [f"s1_{t.code}" for t in self.cfg.stage1]
        if any(t.role == "load" for t in self.cfg.stage1):
            cols.append(RESIDUAL)
            if self.uses_merit_order:
                cols += MO_COLUMNS
            if self.variant.merit_order == "misch":
                cols.append(MO_MIX)
        return cols

    # Training und Prognose --------------------------------------------------------------------

    def fit_steps(self, frame: FeatureFrame | None = None) -> int:
        """Zahl der Rückmeldungen von :meth:`fit` an ``progress``.

        Mit ``frame`` genau, ohne unter der Annahme, dass die Kalibrierung läuft.
        """
        oof = self.uses_stage1 and bool(self.cfg.stage2)
        once = len(self.cfg.stage1) * (2 if oof else 1) + len(self.cfg.stage2)
        calibrates = self._calibration_split(frame) is not None if frame is not None else True
        return once * (2 if self.cfg.calibration.months and calibrates else 1)

    def fit(self, frame: FeatureFrame, progress: Progress = no_progress) -> TwoStageModel:
        split = self._calibration_split(frame) if self.cfg.calibration.months else None
        if split is not None:
            # zwei Durchgänge: Kalibriermodell ohne die letzten Monate, dann das Endmodell
            shifts = self._calibrate(frame, split, lambda s: progress(f"1/2 Kalibrierung · {s}"))
            self._fit(frame, lambda s: progress(f"2/2 Endmodell · {s}"))
        else:
            shifts = {}
            self._fit(frame, progress)
        for code, sh in shifts.items():
            m = self.stage1.get(code) or self.stage2[code]
            m.shifts = sh.get("lead", {})
            m.class_shifts = sh.get("class", {})
        return self

    def _calibration_split(self, frame: FeatureFrame) -> tuple[np.ndarray, np.ndarray] | None:
        """Zeilen für Kalibriermodell und Kalibrierzeitraum, ``None`` bei zu wenig Daten."""
        cal = self.cfg.calibration
        if not cal.months or len(frame) == 0:
            return None
        issues = frame.meta["issue_time"]
        cut = issues.max() - pd.DateOffset(months=cal.months)
        hold = (issues > cut).to_numpy()
        # Lernziele des Kalibriermodells enden vor dem Kalibrierzeitraum
        early = (~hold) & (frame.meta["ts"] <= cut).to_numpy()
        if hold.sum() < cal.min_rows or early.sum() < 1000:
            return None
        return early, hold

    def _calibrate(
        self, frame: FeatureFrame, split: tuple[np.ndarray, np.ndarray], progress: Progress
    ) -> dict[str, dict[str, dict[int, dict[str, float]]]]:
        """Verschiebungen je Ziel aus einem Modell ohne die letzten ``months`` Monate: je
        Vorlauftag (``lead``) und, wo eingestellt, zusätzlich je Klasse (``class``).

        @relation(SWR-MLT-031, SWR-MLT-037, scope=function)
        """
        early, hold = split
        cal = self.cfg.calibration
        cfg0 = self.cfg.model_copy(update={"calibration": CalibrationConfig()})
        m0 = TwoStageModel(cfg0, self.variant)._fit(frame.subset(early), progress)
        test = frame.subset(hold)
        out: dict[str, dict[str, dict[int, dict[str, float]]]] = {}
        s1: dict[str, np.ndarray] = {}
        for code, m in m0.stage1.items():
            out[code] = {"lead": m.calibration_shifts(test.X, test.y[code], cal)}
            s1[code] = m.predict(test.X)["q50"].to_numpy()
        X2 = m0._with_stage1(test.X, s1) if m0.uses_stage1 else test.X
        for code, m in m0.stage2.items():
            lead = m.calibration_shifts(X2, test.y[code], cal)
            out[code] = {
                "lead": lead,
                "class": m.calibration_class_shifts(X2, test.y[code], cal, lead),
            }
        return out

    def _fit(self, frame: FeatureFrame, progress: Progress = no_progress) -> TwoStageModel:
        base = self._base_features(frame)
        if self.uses_merit_order:
            self._fit_merit_order(frame)
        oof: dict[str, np.ndarray] = {}
        n1, n2 = len(self.cfg.stage1), len(self.cfg.stage2)
        for i, t in enumerate(self.cfg.stage1, 1):
            progress(f"Stufe 1 · {i}/{n1} {t.code}")
            self.stage1[t.code] = self._model(t, base, frame).fit(frame.X, frame.y[t.code])
            if self.uses_stage1 and self.cfg.stage2:
                progress(f"Stufe 1 · {i}/{n1} {t.code} · Out-of-Fold")
                oof[t.code] = self._oof(t, base, frame)
                if t.code in self.variant.calibrate_median:
                    oof[t.code] = self._fit_median_map(self.stage1[t.code], oof[t.code], frame)
        X2 = self._with_stage1(frame.X, oof) if self.uses_stage1 else frame.X
        feats2 = base + (self.stage1_columns() if self.uses_stage1 else [])
        for i, t in enumerate(self.cfg.stage2, 1):
            progress(f"Stufe 2 · {i}/{n2} {t.code}")
            self.stage2[t.code] = self._model(t, feats2, frame).fit(
                X2, frame.y[t.code], self._weights(t, frame)
            )
        return self

    def _fit_median_map(self, m: QuantileModel, oof: np.ndarray, frame: FeatureFrame) -> np.ndarray:
        """Lernt ``m.median_map`` aus den Out-of-Fold-Prognosen und gibt sie korrigiert zurück,
        damit Stufe 2 mit denselben Werten lernt, die sie später bekommt.

        @relation(SWR-MLT-038, scope=function)
        """
        X = frame.X
        off, sc = m._offset(X), m._scale(X)
        x = (oof - off) / sc
        r = (frame.y[m.target].to_numpy(dtype=np.float64) - off) / sc
        lead = X["lead_day"].to_numpy()
        m.median_map = fit_median_map(x, r, lead, min_rows=self.cfg.calibration.min_rows)
        out: np.ndarray = oof + m.median_delta(X, x) * sc
        return out

    def _oof(self, t: StageTarget, base: list[str], frame: FeatureFrame) -> np.ndarray:
        """@relation(SWR-MLT-030, scope=function)"""
        k = self.cfg.backtest.oof_folds
        blocks = blocked_folds(frame.meta["issue_time"], k)
        out = np.full(len(frame), np.nan)
        median_only = self.cfg.lgbm.model_copy()
        for b in range(k):
            test = blocks == b
            m = QuantileModel(
                t.code,
                [0.5],
                [f for f in base if not (t.normalize_by and f.startswith("cap_"))],
                median_only,
                [c for c in t.normalize_by if c in frame.X.columns],
                t.center if t.center and t.center in frame.X.columns else None,
                self._scale_column(t, frame),
            )
            m.fit(frame.X[~test], frame.y[t.code].to_numpy()[~test])
            out[test] = m.predict(frame.X[test])["q50"].to_numpy()
        return out

    def features(self) -> list[str]:
        """Alle Merkmalsspalten, die das Modell aus dem FeatureFrame liest (ohne ``s1_*``)."""
        own = set(self.stage1_columns())
        cols = [
            c
            for m in [*self.stage1.values(), *self.stage2.values()]
            for c in [
                *m.features,
                *m.normalize_by,
                *([m.center] if m.center else []),
                *([m.scale] if m.scale else []),
            ]
        ]
        if self.merit_order is not None:
            cols.append(MO_LEVEL)
        return [c for c in dict.fromkeys(cols) if c not in own]

    def predict(self, frame: FeatureFrame) -> dict[str, pd.DataFrame]:
        """Quantile je Ziel; zum Ausgabezeitpunkt schon bekannte Ist-Werte (``frame.known``)
        ersetzen die Prognose in allen Quantilen.

        @relation(SWR-MLT-027, SWR-MLT-032, scope=function)
        """
        res = self._predict(frame)
        if frame.known is not None:
            for code, p in res.items():
                if code in frame.known:
                    kn = frame.known[code].to_numpy()
                    hit = np.isfinite(kn)
                    if hit.any():
                        p.loc[hit, :] = np.repeat(kn[hit, None], p.shape[1], axis=1)
        return res

    def _predict(self, frame: FeatureFrame) -> dict[str, pd.DataFrame]:
        res: dict[str, pd.DataFrame] = {}
        s1: dict[str, np.ndarray] = {}
        for code, m in self.stage1.items():
            res[code] = m.predict(frame.X)
            s1[code] = res[code]["q50"].to_numpy()
        X2 = self._with_stage1(frame.X, s1) if self.uses_stage1 else frame.X
        for code, m in self.stage2.items():
            res[code] = m.predict(X2)
        return res

    # Ablage ---------------------------------------------------------------------------------

    def save(self, out: Path) -> dict[str, Any]:
        out.mkdir(parents=True, exist_ok=True)
        spec = {
            "variant": self.variant.model_dump(mode="json"),
            "lead_days": self.lead_days,
            "merit_order": self.merit_order.to_dict() if self.merit_order else None,
            "stage1": {c: m.save(out) for c, m in self.stage1.items()},
            "stage2": {c: m.save(out) for c, m in self.stage2.items()},
        }
        (out / "model.json").write_text(json.dumps(spec, indent=2))
        return spec

    @classmethod
    def load(cls, cfg: ModelConfig, base: Path) -> TwoStageModel:
        spec = json.loads((base / "model.json").read_text())
        m = cls(cfg, Variant.model_validate(spec["variant"]))
        m.stage1 = {c: QuantileModel.load(d, base, cfg.lgbm) for c, d in spec["stage1"].items()}
        m.stage2 = {c: QuantileModel.load(d, base, cfg.lgbm) for c, d in spec["stage2"].items()}
        m.lead_days = spec.get("lead_days", [1, 2, 3, 4, 5, 6, 7])
        if spec.get("merit_order"):
            m.merit_order = MeritOrderCurve.from_dict(spec["merit_order"])
        return m


# --- Vergleichsverfahren -----------------------------------------------------------------------


def baselines(frame: FeatureFrame, cfg: ModelConfig) -> dict[str, dict[str, np.ndarray]]:
    """P50 je Verfahren und Ziel: Vortag bzw. letzter bekannter Tag, Vorwoche, Benchmarks.

    @relation(SWR-MLT-040, scope=function)
    """
    out: dict[str, dict[str, np.ndarray]] = {}
    day1 = (frame.meta["lead_day"] == 1).to_numpy()
    for t in cfg.stage1 + cfg.stage2:
        out.setdefault("naive_day", {})[t.code] = frame.X[f"lag_{t.code}_day"].to_numpy()
        out.setdefault("naive_week", {})[t.code] = frame.X[f"lag_{t.code}_week"].to_numpy()
        for b in t.benchmarks:
            # Prognosen Dritter nur für den Folgetag (so werden sie veröffentlicht)
            v = np.where(day1, frame.benchmarks[b].to_numpy(), np.nan)
            out.setdefault(f"bench_{b}", {})[t.code] = v
    return out
