"""Merit-Order-Basis: Preis als Funktion der Residuallast relativ zum Grenzkostenniveau.

Bäume extrapolieren nicht: Liegt die Residuallast höher als fast alles in den Trainingsdaten,
bleibt die Preisprognose unter dem Gelernten (docs/analysen/prognosefehler-2026-12-03). Eine
glatte Kurve ``z(R) = a + b·R + c·max(0, R - k)²`` mit ``z = Preis / gk_niveau`` und ``R`` in GW
setzt sich dagegen in den steilen Bereich fort. Sie wird je Training auf die Ist-Residuallast
angepasst (gewichteter Median, jüngere Jahre stärker, weil der Knick mit dem Kraftwerkspark
wandert) und liefert der Stufe 2 Merkmale bzw. den Ausgangswert, um den das Modell nur noch die
Abweichung lernt.

Die Unsicherheit der Residuallast aus dem GEFS-Ensemble geht als Normalverteilung durch die
Kurve: Weil sie oberhalb des Knicks konvex ist, liegt der Erwartungswert dort über dem Wert bei
der mittleren Residuallast.

@relation(SWA-MLT-MODELS, scope=file)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

#: Knickstellen, unter denen die Anpassung wählt (GW)
KNEES = tuple(float(k) for k in range(46, 67))
#: Untergrenze der Residuallast für die Anpassung (GW): darunter setzen Abregelung und
#: Exportgrenzen den Preis, nicht die thermische Angebotskurve
FIT_FROM_GW = 25.0
#: z-Wert des oberen Quantils für ``mo_preis_hoch`` (P90 der Normalverteilung)
Z90 = 1.2815515655446004


def _norm_pdf(x: np.ndarray) -> np.ndarray:
    out: np.ndarray = np.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)
    return out


def _norm_cdf(x: np.ndarray) -> np.ndarray:
    erf = np.vectorize(math.erf, otypes=[np.float64])
    out: np.ndarray = 0.5 * (1.0 + erf(x / math.sqrt(2.0)))
    return out


def _design(r: np.ndarray, knee: float) -> np.ndarray:
    return np.column_stack([np.ones(len(r)), r, np.maximum(0.0, r - knee) ** 2])


def _median_fit(X: np.ndarray, z: np.ndarray, w: np.ndarray, iters: int = 25) -> np.ndarray:
    """Gewichtete L1-Regression über iterativ neu gewichtete kleinste Quadrate."""
    coef = np.linalg.lstsq(X * np.sqrt(w)[:, None], z * np.sqrt(w), rcond=None)[0]
    for _ in range(iters):
        res = np.abs(z - X @ coef)
        ww = w / np.maximum(res, 1e-3)
        s = np.sqrt(ww)
        coef = np.linalg.lstsq(X * s[:, None], z * s, rcond=None)[0]
    out: np.ndarray = coef
    return out


@dataclass
class MeritOrderCurve:
    """Kurve ``z(R)`` (Preis relativ zum Grenzkostenniveau über der Residuallast in GW).

    @relation(SWR-MLT-035, scope=class)
    """

    a: float
    b: float
    c: float
    knee: float

    @classmethod
    def fit(
        cls, residual_gw: np.ndarray, z: np.ndarray, weight: np.ndarray | None = None
    ) -> MeritOrderCurve:
        """Gewichteter Median über alle Knickstellen in :data:`KNEES`, ``c >= 0``.

        @relation(SWR-MLT-035, scope=function)
        """
        r = np.asarray(residual_gw, dtype=np.float64)
        zz = np.asarray(z, dtype=np.float64)
        w = np.ones(len(r)) if weight is None else np.asarray(weight, dtype=np.float64)
        ok = np.isfinite(r) & np.isfinite(zz) & np.isfinite(w) & (w > 0) & (r >= FIT_FROM_GW)
        r, zz, w = r[ok], zz[ok], w[ok]
        if len(r) < 100:
            raise ValueError(f"Merit-Order-Kurve: zu wenige Stunden ab {FIT_FROM_GW} GW ({len(r)})")
        best: tuple[float, MeritOrderCurve] | None = None
        for k in KNEES:
            X = _design(r, k)
            coef = _median_fit(X, zz, w)
            if coef[2] < 0:  # konkav wäre physikalisch falsch: ohne Knick anpassen
                lin = _median_fit(X[:, :2], zz, w)
                coef = np.array([lin[0], lin[1], 0.0])
            loss = float(np.sum(w * np.abs(zz - X @ coef)) / np.sum(w))
            if best is None or loss < best[0]:
                best = (loss, cls(float(coef[0]), float(coef[1]), float(coef[2]), k))
        assert best is not None
        return best[1]

    def z(self, residual_gw: np.ndarray) -> np.ndarray:
        r = np.asarray(residual_gw, dtype=np.float64)
        out: np.ndarray = self.a + self.b * r + self.c * np.maximum(0.0, r - self.knee) ** 2
        return out

    def z_mean(self, residual_gw: np.ndarray, sigma_gw: np.ndarray) -> np.ndarray:
        """Erwartungswert von ``z(R)`` für ``R ~ N(residual_gw, sigma_gw²)``.

        @relation(SWR-MLT-035, scope=function)
        """
        m = np.asarray(residual_gw, dtype=np.float64) - self.knee
        s = np.nan_to_num(np.asarray(sigma_gw, dtype=np.float64), nan=0.0)
        s = np.broadcast_to(s, m.shape).astype(np.float64)
        sq = np.maximum(0.0, m) ** 2
        pos = s > 1e-9
        if pos.any():
            u = m[pos] / s[pos]
            sq[pos] = (m[pos] ** 2 + s[pos] ** 2) * _norm_cdf(u) + m[pos] * s[pos] * _norm_pdf(u)
        out: np.ndarray = self.a + self.b * (m + self.knee) + self.c * sq
        return out

    def to_dict(self) -> dict[str, Any]:
        return {"a": self.a, "b": self.b, "c": self.c, "knee": self.knee}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MeritOrderCurve:
        return cls(float(d["a"]), float(d["b"]), float(d["c"]), float(d["knee"]))
