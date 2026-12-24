"""Merkmale ohne Leakage, Backtest und Registry auf dem synthetischen Snapshot."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from ml_train.backtest import backtest_steps, make_folds, run_backtest
from ml_train.calendar import calendar_features
from ml_train.config import (
    EnsembleWeather,
    ModelConfig,
    NeighbourWeather,
    Variant,
    ensemble_feature,
    load_config,
    neighbour_feature,
)
from ml_train.dataset import (
    FeatureBuilder,
    WeatherTable,
    gfs_version,
    issue_days_between,
    local_day_hours,
    same_local_time,
)
from ml_train.importance import by_group, feature_group, feature_importance
from ml_train.jobs import JobLog
from ml_train.models import TwoStageModel
from ml_train.predict import by_issue, compare_issue, due_issues, needs_weather, next_wake
from ml_train.registry import Registry, compare
from ml_train.snapshot import Snapshot, load_snapshot
from ml_train.testing import synthetic_snapshot

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def snap():  # type: ignore[no-untyped-def]
    return synthetic_snapshot("2022-06-01", "2023-10-01", weather_from="2023-03-01")


def small_lgbm(c: ModelConfig) -> None:
    """Kleine Bäume, wenige Runden: Die Tests prüfen Logik, nicht Modellgüte.

    LightGBM ist der größte Posten der Testlaufzeit; 15 Blätter und 60 Runden reichen,
    damit die Wettervariante die Baselines auf dem synthetischen Snapshot schlägt.
    Ein Thread je Testprozess: pytest-xdist startet einen Prozess je Kern, mehrere
    OpenMP-Threads je Prozess überbuchen die CPU und laufen dann quälend langsam.
    """
    c.lgbm.num_leaves = 15
    c.lgbm.n_estimators = 60
    c.lgbm.learning_rate = 0.2
    c.lgbm.n_jobs = 1


def make_cfg() -> ModelConfig:
    c, _ = load_config(ROOT / "config/ml/de_lu_v1.yaml")
    c.stage1 = [t for t in c.stage1 if t.code != "gen_wind_offshore"]
    small_lgbm(c)
    c.backtest.test_from = date(2023, 7, 1)
    c.backtest.fold_months = 2
    c.backtest.train_issue_stride = 3
    for v in c.variants:
        v.train_from = date(2022, 6, 1) if not v.requires_weather else date(2023, 3, 1)
    return c


@pytest.fixture
def cfg() -> ModelConfig:
    return make_cfg()


def test_local_days_have_23_to_25_hours() -> None:
    """@relation(SWR-MLT-020, scope=function)"""
    assert len(local_day_hours(date(2026, 3, 29))) == 23
    assert len(local_day_hours(date(2026, 10, 25))) == 25
    assert len(local_day_hours(date(2026, 10, 26))) == 24


def test_calendar_holidays_and_bridge_days() -> None:
    """@relation(SWR-MLT-024, scope=function)"""
    ts = pd.DatetimeIndex(["2026-12-25 11:00", "2026-10-31 11:00", "2026-05-15 11:00"], tz="UTC")
    cal = calendar_features(ts)
    assert cal["holiday_national"].iloc[0] == 1
    assert 0.2 < cal["holiday_share"].iloc[1] < 0.5  # Reformationstag nur in einigen Ländern
    assert cal["bridge_day"].iloc[2] == 1  # Freitag nach Christi Himmelfahrt


def test_lags_only_use_known_values(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-021, scope=function)"""
    fb = FeatureBuilder(snap, cfg)
    frame = fb.build([date(2023, 5, 10)])
    issue = frame.meta["issue_time"].iloc[0]
    assert issue == pd.Timestamp("2023-05-10 08:00", tz="UTC")
    load = fb.energy["load_actual"]
    # letzter bekannter Wert: Stunde, die bis issue - 2 h abgeschlossen war
    assert frame.X["lag_load_actual_last"].iloc[0] == pytest.approx(
        load[pd.Timestamp("2023-05-10 05:00", tz="UTC")], rel=1e-5
    )
    # gleiche Stunde am letzten vollständigen Tag (9.5., Ortszeit) bzw. für den Preis am 10.5.
    first = frame.meta["ts"].iloc[0]  # 11.5. 00:00 Ortszeit
    assert frame.X["lag_load_actual_day"].iloc[0] == pytest.approx(
        load[first - pd.Timedelta(days=2)], rel=1e-5
    )
    price = fb.energy["da_price_de_lu"]
    assert frame.X["lag_da_price_de_lu_day"].iloc[0] == pytest.approx(
        price[first - pd.Timedelta(days=1)], rel=1e-5
    )
    # Vorwoche nie aus der Zukunft des Ausgabezeitpunkts
    for code in ("load_actual", "da_price_de_lu"):
        week_src = frame.meta["ts"] - pd.Timedelta(days=7)
        known = week_src < issue - pd.Timedelta(hours=2)
        if code == "da_price_de_lu":
            known = week_src < pd.Timestamp("2023-05-10 22:00", tz="UTC")
        lagged = frame.X[f"lag_{code}_week"].to_numpy()
        direct = fb.energy[code].reindex(week_src).to_numpy()
        np.testing.assert_allclose(lagged[known.to_numpy()], direct[known.to_numpy()], rtol=1e-5)


def test_price_known_until_capped_at_present_data(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    # Lauf 14 Uhr Ortszeit: per Uhrzeitregel gilt der Preis für morgen (12.5.) schon als
    # bekannt, abgerufen ist er aber noch nicht. Dann zählt der 11.5. als letzter voller Tag.
    """@relation(SWR-MLT-021, scope=function)"""
    cut = pd.Timestamp("2023-05-11 22:00", tz="UTC")  # 12.5. 00:00 Ortszeit
    e = snap.energy
    late = (e["code"] == "da_price_de_lu") & (e["ts"] >= cut)
    partial = Snapshot(e[~late], snap.weather, snap.capacity, snap.manifest)
    issue = pd.Timestamp("2023-05-11 12:00", tz="UTC")
    fb = FeatureBuilder(partial, cfg)
    frame = fb.build_at([issue])
    mean = frame.X["lag_da_price_de_lu_mean_day"]
    assert mean.notna().all()
    assert mean.iloc[0] == pytest.approx(
        fb.daily_mean["da_price_de_lu"][pd.Timestamp("2023-05-11")]
    )
    # mit vollständigen Daten gilt weiter die Uhrzeitregel (Training unverändert)
    full = FeatureBuilder(snap, cfg).build_at([issue]).X["lag_da_price_de_lu_mean_day"]
    assert full.iloc[0] == pytest.approx(
        FeatureBuilder(snap, cfg).daily_mean["da_price_de_lu"][pd.Timestamp("2023-05-12")]
    )


def test_predict_drops_nan_rows(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-032, scope=function)"""
    from types import SimpleNamespace

    from ml_train.predict import predict_model

    frame = FeatureBuilder(snap, cfg).build_at([pd.Timestamp("2023-05-11 12:00", tz="UTC")])
    n = len(frame.X)
    vals = np.arange(n, dtype=float)
    model = SimpleNamespace(
        lead_days=sorted(frame.meta["lead_day"].unique()),
        variant=SimpleNamespace(requires_weather=False),
        features=lambda: [],
        predict=lambda f: {
            "load_actual": pd.DataFrame({"q50": vals}),
            "da_price_de_lu": pd.DataFrame({"q50": np.full(n, np.nan)}),
        },
    )
    out = predict_model(frame, model, "v", pd.Timestamp("2023-05-11 12:00", tz="UTC"))  # type: ignore[arg-type]
    assert set(out["target"]) == {"load_actual"} and len(out) == n


def test_same_local_time_across_dst() -> None:
    """@relation(SWR-MLT-025, scope=function)"""
    ts = pd.DatetimeIndex(
        ["2026-10-26 04:00", "2026-10-25 01:00", "2026-03-30 01:00"], tz="UTC"
    )  # Mo 05 Uhr MEZ, So 02 Uhr MEZ (zweite), Mo 03 Uhr MESZ
    first, second = same_local_time(ts, np.array([7, 1, 1]))
    # 19.10. 05 Uhr MESZ; 24.10. 02 Uhr MESZ; 29.3. 03 Uhr MESZ (02 Uhr gibt es nicht)
    assert list(first) == list(
        pd.DatetimeIndex(["2026-10-19 03:00", "2026-10-24 00:00", "2026-03-29 01:00"], tz="UTC")
    )
    assert (first == second).all()
    # Bezugstag mit doppelter 02-Uhr-Stunde: beide Stunden
    a, b = same_local_time(pd.DatetimeIndex(["2026-10-26 01:00"], tz="UTC"), np.array([1]))
    assert (a[0], b[0]) == (
        pd.Timestamp("2026-10-25 00:00", tz="UTC"),
        pd.Timestamp("2026-10-25 01:00", tz="UTC"),
    )


def test_load_lags_keep_local_time_across_dst(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-025, scope=function)"""
    assert cfg.lag_local_time == ["load_actual"]
    fb = FeatureBuilder(snap, cfg)
    frame = fb.build([date(2022, 10, 31)])  # Montag nach der Umstellung am 30.10.
    meta, X = frame.meta, frame.X
    ts = pd.DatetimeIndex(meta["ts"])
    d1 = (meta["lead_day"] == 1).to_numpy()
    load, price = fb.energy["load_actual"], fb.energy["da_price_de_lu"]
    # Vorwoche der Last: 25.10. zur selben Ortsuhrzeit, also eine Stunde früher in UTC
    expect = load.reindex(ts[d1] - pd.Timedelta(days=7) - pd.Timedelta(hours=1)).to_numpy()
    np.testing.assert_allclose(X.loc[d1, "lag_load_actual_week"], expect, rtol=1e-5)
    # Preis und Erzeugung bleiben bei festen 7·24 h
    expect = price.reindex(ts[d1] - pd.Timedelta(days=7)).to_numpy()
    np.testing.assert_allclose(X.loc[d1, "lag_da_price_de_lu_week"], expect, rtol=1e-5)
    # kleinstes m, dessen Ortsuhrzeit vor dem Ausgabezeitpunkt bekannt war
    known = meta["issue_time"].iloc[0] - pd.Timedelta(hours=2)
    expect = np.full(len(ts), np.nan)
    for m in (3, 2, 1):
        first, second = same_local_time(ts, np.full(len(ts), 7 * m))
        ok = np.asarray(second < known)
        # doppelte 02-Uhr-Stunde (30.10.): Mittel beider Stunden
        expect[ok] = (load.reindex(first[ok]).to_numpy() + load.reindex(second[ok]).to_numpy()) / 2
    np.testing.assert_allclose(X["lag_load_actual_week"], expect, rtol=1e-5)


@pytest.fixture
def cfg_v2() -> ModelConfig:
    c, _ = load_config(ROOT / "config/ml/de_lu_v2.yaml")
    c.stage1 = [t for t in c.stage1 if t.code != "gen_wind_offshore"]
    c.series_groups["nachbarn"].codes = ["da_price_at"]
    c.series_groups["brennstoffe"].codes = ["gas_eu_m"]
    # die Merkmalstests unten prüfen den Stand um 08 UTC; Rotation und Resttag haben eigene Tests
    c.issue.hours_utc = []
    c.issue.lead_days = [1, 2, 3, 4, 5, 6, 7]
    c.calibration.months = 0
    c.lgbm.num_leaves = 15
    c.lgbm.n_jobs = 1  # siehe small_lgbm
    return c


def test_v2_config_groups_are_known() -> None:
    """@relation(SWR-MLT-002, SWR-MLT-026, scope=function)"""
    c, _ = load_config(ROOT / "config/ml/de_lu_v2.yaml")
    assert {"nachbarn", "lastprognose", "brennstoffe", "marktwerte"} <= set(c.series_groups)
    assert "da_price_fr" in c.series_codes
    bad = c.model_dump()
    bad["variants"][0]["groups"].append("gibtsnicht")
    with pytest.raises(ValueError, match="gibtsnicht"):
        ModelConfig.model_validate(bad)


def test_series_groups_only_use_known_values(snap, cfg_v2) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-021, SWR-MLT-026, scope=function)"""
    fb = FeatureBuilder(snap, cfg_v2)
    frame = fb.build([date(2023, 5, 10), date(2023, 1, 10)])
    X, meta = frame.X, frame.meta
    for g in ("nachbarn", "lastprognose", "brennstoffe", "preisniveau"):
        assert frame.groups[g]
    # Nachbarpreis wie DE-LU: am 10.5. 08 UTC ist der Liefertag 10.5. bekannt, der 11.5. nicht
    first = meta.index[meta["issue_time"] == pd.Timestamp("2023-05-10 08:00", tz="UTC")][0]
    ts = meta.loc[first, "ts"]
    assert X.loc[first, "lag_da_price_at_day"] == pytest.approx(
        fb.energy["da_price_at"][ts - pd.Timedelta(days=1)], rel=1e-5
    )
    # 28-Tage-Mittel endet mit dem letzten vollständig bekannten Liefertag (10.5.)
    days = fb.daily_mean["da_price_de_lu"]
    expected = days.loc[pd.Timestamp("2023-04-13") : pd.Timestamp("2023-05-10")].mean()
    assert X.loc[first, "lag_da_price_de_lu_mean_28d"] == pytest.approx(expected, rel=1e-5)
    # Lastprognose: im Sommer (08 UTC = 10 Uhr) für D+1 bekannt, im Winter (9 Uhr) noch nicht
    fc = X["fc_load_da_forecast"]
    summer = meta["issue_time"].dt.month == 5
    assert fc[summer & (meta["lead_day"] == 1)].notna().all()
    assert fc[meta["lead_day"] > 1].isna().all()
    assert fc[~summer].isna().all()
    # Monatswert Gas, veröffentlicht eine Woche nach Monatsende: am 10.5. gilt der April (seit
    # 8.5.), am 10.1. der Dezember (seit 8.1.)
    gas = snap.energy[snap.energy["code"] == "gas_eu_m"].set_index("ts")["value"]
    april = gas[pd.Timestamp("2023-04-01", tz="UTC")]
    assert X.loc[first, "asof_gas_eu_m"] == pytest.approx(april)
    assert X.loc[first, "asof_gas_eu_m_chg"] == pytest.approx(1.0)
    jan = meta.index[meta["issue_time"].dt.month == 1][0]
    assert X.loc[jan, "asof_gas_eu_m"] == pytest.approx(gas[pd.Timestamp("2022-12-01", tz="UTC")])


def test_outlook_uses_latest_published_issue(snap, cfg_v2) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-021, SWR-MLT-026, scope=function)"""
    assert cfg_v2.series_groups["steo"].stored_codes[:2] == ["steo_brent_h00", "steo_brent_h01"]
    assert "steo_henry_hub_h03" in cfg_v2.series_codes
    fb = FeatureBuilder(snap, cfg_v2)
    frame = fb.build([date(2023, 5, 10), date(2023, 5, 12)])
    X, meta = frame.X, frame.meta
    assert frame.groups["steo"] == ["ol_steo_brent_h1", "ol_steo_brent_h2", "ol_steo_brent_h3"]
    # Maiausgabe erscheint am 11.5.: am 10.5. gilt die Aprilausgabe (Index 10 ab Juni 2022,
    # steigend), am 12.5. die Maiausgabe (fallend)
    may10 = meta["issue_time"] == pd.Timestamp("2023-05-10 08:00", tz="UTC")
    assert X.loc[may10, "ol_steo_brent_h1"].to_numpy() == pytest.approx(0.05, abs=1e-6)
    assert X.loc[may10, "ol_steo_brent_h3"].to_numpy() == pytest.approx(0.15, abs=1e-6)
    may12 = meta["issue_time"] == pd.Timestamp("2023-05-12 08:00", tz="UTC")
    assert X.loc[may12, "ol_steo_brent_h2"].to_numpy() == pytest.approx(-0.10, abs=1e-6)


def test_series_groups_train_and_predict(snap, cfg_v2) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-026, scope=function)"""
    cfg_v2.lgbm.n_estimators = 30
    fb = FeatureBuilder(snap, cfg_v2)
    frame = fb.build([date(2022, 9, 1) + pd.Timedelta(days=i) for i in range(0, 200, 4)])
    m = TwoStageModel(cfg_v2, cfg_v2.variant("frei")).fit(frame)
    feats = m.stage2["da_price_de_lu"].features
    assert "lag_da_price_at_mean_day" in feats and "asof_gas_eu_m" in feats
    m = TwoStageModel(cfg_v2, cfg_v2.variant("frei_steo")).fit(frame)
    assert "ol_steo_brent_h1" in m.stage2["da_price_de_lu"].features
    assert "fc_load_da_forecast" in m.stage1["load_actual"].features
    out = m.predict(fb.build([date(2023, 6, 1)]))
    assert out["da_price_de_lu"]["q50"].notna().all()


def test_weather_uses_run_available_at_issue(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-022, scope=function)"""
    fb = FeatureBuilder(snap, cfg)
    frame = fb.build([date(2023, 5, 10)])
    # 00Z-Lauf vom 10.5. ist um 06 UTC verarbeitet, also bei Ausgabe 08 UTC verwendbar
    lead = frame.X["wx_lead_h"] - (frame.meta["ts"] - frame.meta["issue_time"]) / pd.Timedelta(
        hours=1
    )
    assert np.allclose(lead, 8)
    # ab 120 h dreistündlich: interpoliert markiert
    assert frame.X.loc[frame.X["wx_lead_h"] > 121, "wx_interp"].eq(1).any()
    assert frame.X.loc[frame.X["wx_lead_h"] < 100, "wx_interp"].eq(0).all()


def test_gfs_version_by_run(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-023, scope=function)"""
    runs = pd.Series(
        pd.to_datetime(
            ["2019-06-12 06:00", "2019-06-12 12:00", "2021-03-22 06:00", "2021-03-22 12:00", None],
            utc=True,
        )
    )
    np.testing.assert_array_equal(gfs_version(runs), [14, 15, 15, 16, np.nan])
    frame = FeatureBuilder(snap, cfg).build([date(2023, 5, 10)])
    assert frame.groups["nwp_version"] == ["wx_gfs_v"]
    assert frame.X["wx_gfs_v"].eq(16).all()


def test_neighbour_weather_group_same_run(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-028, scope=function)"""
    assert neighbour_feature("gefs:DK1:area", "wind_cf") == "nb_dk1_wind_cf"
    assert neighbour_feature("gefs:IT-Nord:area", "pv_cf") == "nb_it_nord_pv_cf"
    w = snap.weather
    src = w[w["feature"] == w["feature"].iloc[0]].copy()
    # Nachbarzone dreistündlich, Wert = Stunden seit Lauf (prüft Lauf und Ausrichtung)
    src = src[(src["valid_time"] - src["run_time"]) / pd.Timedelta(hours=1) % 3 == 0]
    src["feature"] = "nb_fr_wind_cf"
    src["value"] = ((src["valid_time"] - src["run_time"]) / pd.Timedelta(hours=1)).astype("float32")
    with_nb = Snapshot(snap.energy, pd.concat([w, src]), snap.capacity, snap.manifest)
    cfg.neighbour_weather = NeighbourWeather(zones=["FR"])
    assert cfg.neighbour_weather.region_codes() == ["gefs:FR:area"]
    base = FeatureBuilder(snap, cfg).build([date(2023, 5, 10)])
    frame = FeatureBuilder(with_nb, cfg).build([date(2023, 5, 10)])
    assert frame.groups["nachbarwetter"] == ["wx_nb_fr_wind_cf"]
    assert base.groups["nachbarwetter"] == []
    assert "wx_nb_fr_wind_cf" not in frame.groups["weather"]
    # DE-Wetter unverändert, Nachbarzone aus demselben Lauf (Momentanwert: Stundenmitte)
    pd.testing.assert_frame_equal(frame.X[base.groups["weather"]], base.X[base.groups["weather"]])
    np.testing.assert_allclose(frame.X["wx_nb_fr_wind_cf"], frame.X["wx_lead_h"] + 0.5)


def test_gefs_group_own_run(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-034, scope=function)"""
    assert ensemble_feature("gefs:DE:wind_on", "wind_cf_mean") == "en_de_wind_on_wind_cf_mean"
    assert ensemble_feature("gefs:IT-Nord:area", "t2m_std") == "en_it_nord_area_t2m_std"
    w = snap.weather
    runs = w["run_time"].drop_duplicates()
    # GEFS: nur 00Z-Läufe, 6-stündlich bis 384 h; Wert = Stunden seit Lauf
    parts = []
    for run in runs[runs.dt.hour == 0]:
        steps = np.arange(0, 385, 6)
        vt = run + pd.to_timedelta(steps, unit="h")
        for feat, off in (("en_de_wind_on_wind_cf_mean", 0.0), ("en_de_pv_pv_cf_mean", 0.0)):
            parts.append(
                pd.DataFrame(
                    {
                        "run_time": run,
                        "valid_time": vt,
                        "feature": feat,
                        "value": (steps + off).astype("float32"),
                    }
                )
            )
    with_en = Snapshot(snap.energy, pd.concat([w, *parts]), snap.capacity, snap.manifest)
    cfg.ensemble_weather = EnsembleWeather(
        regions={"DE:wind_on": ["wind_cf_mean"], "DE:pv": ["pv_cf_mean"]}, delay_h=8
    )
    assert cfg.ensemble_weather.region_codes() == ["gefs:DE:wind_on", "gefs:DE:pv"]
    assert cfg.ensemble_weather.wanted() == {"en_de_wind_on_wind_cf_mean", "en_de_pv_pv_cf_mean"}
    base = FeatureBuilder(snap, cfg).build([date(2023, 5, 10)])
    frame = FeatureBuilder(with_en, cfg).build([date(2023, 5, 10)])
    assert base.groups["gefs"] == []
    assert frame.groups["gefs"] == [
        "wx_en_de_pv_pv_cf_mean",
        "wx_en_de_wind_on_wind_cf_mean",
        "wx_en_lead_h",
    ]
    assert not set(frame.groups["gefs"]) & set(frame.groups["weather"])
    pd.testing.assert_frame_equal(frame.X[base.groups["weather"]], base.X[base.groups["weather"]])
    # Ausgabe 08 UTC: 00Z-Lauf desselben Tags mit 8 h Verzug gerade verwendbar
    lead = frame.meta["lead_h"].to_numpy() + 8
    np.testing.assert_allclose(frame.X["wx_en_lead_h"], lead)
    # Momentanwert: Mittel aus ts und ts+1h (Stundenmitte), linear zwischen 6-h-Schritten
    np.testing.assert_allclose(frame.X["wx_en_de_wind_on_wind_cf_mean"], lead + 0.5)
    # 6-h-Mittel (PV): gilt für die 6 h bis zum Schritt, also nächster Schritt ab ts+1h
    np.testing.assert_allclose(frame.X["wx_en_de_pv_pv_cf_mean"], np.ceil((lead + 1) / 6) * 6)
    # mit 9 h Verzug ist es der Lauf vom Vortag
    cfg.ensemble_weather.delay_h = 9
    late = FeatureBuilder(with_en, cfg).build([date(2023, 5, 10)])
    np.testing.assert_allclose(late.X["wx_en_lead_h"], lead + 24)
    # ohne ensemble_weather keine Variante mit gefs
    with pytest.raises(ValueError, match="ensemble_weather"):
        ModelConfig.model_validate(
            {
                **cfg.model_dump(),
                "ensemble_weather": None,
                "variants": [{"name": "g", "groups": ["calendar", "gefs"]}],
            }
        )


def test_neighbour_index_capacity_weighted(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """Leistung je Land zum Ausgabezeitpunkt mal mittlerem Faktor seiner Zonen, summiert.

    @relation(SWR-MLT-029, scope=function)
    """
    from ml_train.config import SeriesGroup, zone_country

    assert [zone_country(z) for z in ("DK1", "NO2", "FR")] == ["dk", "no", "fr"]
    w = snap.weather
    src = w[w["feature"] == w["feature"].iloc[0]]
    parts = [w]
    for zone, cf in {"dk1": 0.2, "dk2": 0.4, "fr": 0.5}.items():
        parts.append(src.assign(feature=f"nb_{zone}_wind_cf", value=np.float32(cf)))
    ts = pd.Timestamp("2021-12-31 23:00", tz="UTC")
    caps = pd.DataFrame(
        {
            "ts": [ts, ts, ts, ts + pd.Timedelta(days=365)],
            "code": [
                "cap_wind_onshore_dk",
                "cap_wind_offshore_dk",
                "cap_wind_onshore_fr",
                "cap_wind_onshore_fr",
            ],
            "value": [1000.0, 500.0, 1500.0, 2000.0],
            # der FR-Stand 2023 erscheint erst nach dem Ausgabetag
            "published": pd.to_datetime(
                ["2023-03-01", "2023-03-01", "2023-03-01", "2023-06-01"], utc=True
            ),
        }
    )
    energy = pd.concat([snap.energy, caps.astype(snap.energy.dtypes.to_dict())])
    s2 = Snapshot(energy, pd.concat(parts), snap.capacity, snap.manifest)
    cfg.neighbour_weather = NeighbourWeather(zones=["DK1", "DK2", "FR"])
    cfg.series_groups["nachbarindex"] = SeriesGroup(
        mode="nachbarindex",
        codes=["cap_wind_onshore_dk", "cap_wind_offshore_dk", "cap_wind_onshore_fr"],
    )
    frame = FeatureBuilder(s2, cfg).build([date(2023, 5, 10)])
    assert set(frame.groups["nachbarindex"]) == {
        "nbi_wind_mw",
        "nbi_wind_cf",
        "nbi_cap_wind_mw",
        "nbi_pv_mw",
        "nbi_pv_cf",
        "nbi_cap_pv_mw",
    }
    x = frame.X[frame.X["wx_lead_h"].notna()]
    # DK: 1500 MW mal Mittel (0,2; 0,4) = 450, FR: 1500 MW mal 0,5 = 750
    np.testing.assert_allclose(x["nbi_wind_mw"], 1200.0, rtol=1e-5)
    np.testing.assert_allclose(x["nbi_wind_cf"], 0.4, rtol=1e-5)
    np.testing.assert_allclose(x["nbi_cap_wind_mw"], 3000.0)
    assert x["nbi_pv_mw"].isna().all()  # keine PV-Leistung, kein pv_cf
    # laufendes Jahr früh abgerufen: der später veröffentlichte Vorjahreswert verdrängt es nicht
    fb = FeatureBuilder(s2, cfg)
    early = pd.DataFrame(
        {
            "ts": [ts + pd.Timedelta(days=365), ts],
            "code": "cap_solar_fr",
            "value": [3000.0, 2000.0],
            "published": pd.to_datetime(["2023-01-05", "2023-03-01"], utc=True),
        }
    )
    fb.energy_long = pd.concat([snap.energy, early.astype(snap.energy.dtypes.to_dict())])
    when = pd.DatetimeIndex(pd.to_datetime(["2023-02-01", "2023-05-01"], utc=True))
    np.testing.assert_allclose(fb._capacity_asof("cap_solar_fr", when), [3000.0, 3000.0])
    with pytest.raises(ValueError, match="neighbour_weather"):
        ModelConfig.model_validate({**cfg.model_dump(), "neighbour_weather": None})


def test_cooling_sites_rolling_and_flow(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """Kühlwasser: Temperaturmittel über Vortage aus früheren Läufen, Abfluss relativ zum
    Median, gefährdete Leistung.

    @relation(SWR-MLT-033, scope=function)
    """
    from ml_train.config import CoolingSite, SeriesGroup, SiteWeather, site_feature

    assert site_feature("gefs:KKW_BUG:site", "t2m") == "st_bug_t2m"
    w = snap.weather
    src = w[w["feature"] == w["feature"].iloc[0]]
    # BUG: Temperatur = Tag seit 1.1.2023 (Ortstag), SAL: fest 25 °C
    day = pd.DatetimeIndex(src["valid_time"]).tz_convert("Europe/Berlin").normalize()
    k = ((day.tz_localize(None) - pd.Timestamp("2023-01-01")) / pd.Timedelta(days=1)).to_numpy()
    parts = [
        w,
        src.assign(feature="st_bug_t2m", value=k.astype(np.float32)),
        src.assign(feature="st_sal_t2m", value=np.float32(25.0)),
    ]
    flow_days = pd.date_range("2022-06-01", "2023-05-12", freq="D", tz="UTC")
    flow = np.where(flow_days < pd.Timestamp("2023-04-30", tz="UTC"), 100.0, 30.0)
    flows = pd.DataFrame(
        {
            "ts": flow_days,
            "code": "river_flow_rhone_st_rambert",
            "value": flow,
            "published": flow_days + pd.Timedelta(days=1, hours=6),
        }
    )
    energy = pd.concat([snap.energy, flows.astype(snap.energy.dtypes.to_dict())])
    s2 = Snapshot(energy, pd.concat(parts), snap.capacity, snap.manifest)
    cfg.site_weather = SiteWeather(
        sites=[
            # Schwelle mitten in den Werten, damit die Rampe greift
            CoolingSite(code="BUG", mw=3600, t7_from=130),
            CoolingSite(
                code="SAL",
                mw=2600,
                flows=["river_flow_rhone_ternay", "river_flow_rhone_st_rambert"],
                t7_from=24,
                flow_below=0.5,
            ),
        ]
    )
    cfg.series_groups["kuehlwasser"] = SeriesGroup(
        mode="kuehlwasser", codes=["river_flow_rhone_ternay", "river_flow_rhone_st_rambert"]
    )
    cfg.variants[-1].groups.append("kuehlwasser")
    issue = date(2023, 5, 10)
    frame = FeatureBuilder(s2, cfg).build([issue])
    assert {"kw_bug_t7", "kw_sal_q_rel", "kw_risiko_mw"} <= set(frame.groups["kuehlwasser"])
    assert "kw_bug_q_rel" not in frame.X.columns
    x = frame.X[frame.X["wx_lead_h"].notna()]
    target = pd.DatetimeIndex(frame.meta.loc[x.index, "ts"]).tz_convert("Europe/Berlin")
    kt = (target.normalize().tz_localize(None) - pd.Timestamp("2023-01-01")).days.to_numpy()
    # Stundenwerte sind Mittel über die Stunde: die letzte Stunde des Tages reicht in den
    # nächsten hinein (+0,5/24)
    np.testing.assert_allclose(x["kw_bug_t1"], kt, atol=0.03)
    np.testing.assert_allclose(x["kw_bug_t7"], kt - 3, atol=0.03)
    np.testing.assert_allclose(x["kw_bug_t30"], kt - 14.5, atol=0.03)
    np.testing.assert_allclose(x["kw_sal_t7"], 25.0)
    # zuletzt veröffentlicht ist der 8.5. (30 m³/s), Median der 365 Tage davor 100 m³/s
    np.testing.assert_allclose(x["kw_sal_q_rel"], 0.3, rtol=1e-6)
    # BUG: (t7 - 130) / 4 begrenzt auf 0..1; SAL: Abfluss voll (0,5 - 0,3) / 0,2 = 1
    heat_bug = np.clip((x["kw_bug_t7"].to_numpy() - 130) / 4, 0, 1) * 3600
    assert heat_bug.min() == 0 and 0 < heat_bug.max() < 3600
    np.testing.assert_allclose(x["kw_hitze_mw"], heat_bug + 0.25 * 2600, rtol=1e-5)
    np.testing.assert_allclose(x["kw_niedrigwasser_mw"], 2600.0)
    np.testing.assert_allclose(x["kw_risiko_mw"], heat_bug + 2600, rtol=1e-5)
    with pytest.raises(ValueError, match="site_weather"):
        ModelConfig.model_validate({**cfg.model_dump(), "site_weather": None})
    bad = cfg.model_dump()
    bad["series_groups"]["kuehlwasser"]["codes"] = ["river_flow_rhone_ternay"]
    with pytest.raises(ValueError, match="fehlen in codes"):
        ModelConfig.model_validate(bad)


def test_weather_alignment_interval_and_instant() -> None:
    """@relation(SWR-MLT-023, scope=function)"""
    run = pd.Timestamp("2024-01-01", tz="UTC")
    valid = run + pd.to_timedelta([120, 123], unit="h")
    w = pd.DataFrame(
        {
            "run_time": run,
            "valid_time": np.repeat(valid, 2),
            "feature": ["pv_roof_ghi", "pv_roof_t2m"] * 2,
            "value": [100.0, 0.0, 300.0, 3.0],
        }
    )
    t = WeatherTable(w).table.loc[run]
    # Energiestunde 120-121 h: Intervallwert von 123 h (gilt für 120-123 h), Mittel der Momente
    assert t.loc[run + pd.Timedelta(hours=120), "wx_pv_roof_ghi"] == pytest.approx(300)
    assert t.loc[run + pd.Timedelta(hours=120), "wx_pv_roof_t2m"] == pytest.approx(0.5)
    assert t.loc[run + pd.Timedelta(hours=121), "wx_interp"] == 1


class RecordingJob(JobLog):
    """Schritte ohne Datenbank mitschreiben."""

    def __init__(self) -> None:
        super().__init__(None)
        self.labels: list[str] = []

    def step(self, label: str) -> None:
        self.labels.append(label)


@pytest.fixture(scope="module")
def backtest(snap):  # type: ignore[no-untyped-def]
    """Ein voller Backtest für alle Tests, die nur sein Ergebnis brauchen (teuerster Schritt)."""
    c = make_cfg()
    fb = FeatureBuilder(snap, c)
    job = RecordingJob()
    return fb, c, run_backtest(fb, c, job=job), job


def test_backtest_beats_naive_baselines(backtest) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-030, SWR-MLT-040, SWR-MLT-041, scope=function)"""
    fb, cfg, res, job = backtest
    # Fortschritt im Dashboard: angekündigte Schritte = gemeldete Schritte
    assert len(job.labels) == backtest_steps(fb, cfg)
    assert job.labels[1].startswith("Testfenster 1/")
    m = res.metrics(("method", "target")).set_index(["method", "target"])
    assert m.loc[("kalender", "load_actual"), "mae"] < m.loc[("naive_week", "load_actual"), "mae"]
    assert (
        m.loc[("wetter", "gen_wind_onshore"), "mae"]
        < m.loc[("kalender", "gen_wind_onshore"), "mae"]
    )
    assert (
        m.loc[("wetter", "da_price_de_lu"), "mae"] < m.loc[("naive_day", "da_price_de_lu"), "mae"]
    )
    assert 0.6 < m.loc[("wetter", "load_actual"), "coverage80"] < 0.95
    # ENTSO-E-Benchmark nur für den Folgetag
    bench = res.predictions[res.predictions["method"] == "bench_load_da_forecast"]
    assert set(bench["lead_day"]) == {1}


def test_compare_window_metrics(backtest, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-042, scope=function)"""
    import json

    from ml_train.cli import write_backtest
    from ml_train.config import CompareWindow

    _, cfg, res, _ = backtest
    inside = CompareWindow(name="w2308", start=date(2023, 8, 1), end=date(2023, 8, 31))
    assert all(res.window_methods(inside).values())
    early = CompareWindow(name="w2306", start=date(2023, 6, 1), end=date(2023, 8, 31))
    assert not any(res.window_methods(early).values())

    m = res.metrics_window(inside, ("method", "target")).set_index(["method", "target"])
    full = res.metrics(("method", "target")).set_index(["method", "target"])
    key = ("kalender", "load_actual")
    assert 0 < m.loc[key, "n"] < full.loc[key, "n"]
    assert m["complete"].all() and set(m["window"]) == {"w2308"}
    days = res.predictions["issue_time"].dt.date
    aug = res.predictions[(days >= inside.start) & (days <= inside.end)]
    assert m.loc[key, "n"] == len(
        aug[(aug["method"] == "kalender") & (aug["target"] == "load_actual")]
    )

    c = cfg.model_copy(update={"compare": inside})
    write_backtest(res, c, tmp_path, {})
    run = json.loads((tmp_path / "lauf.json").read_text())
    assert run["compare"]["name"] == "w2308" and "kalender" in run["compare"]["complete"]
    assert (tmp_path / "metrics_window.csv").exists()
    assert (tmp_path / "metrics_window_lead.csv").exists()


def test_season_comparison_ranks_methods(backtest) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-043, scope=function)"""
    _, _, res, _ = backtest
    sc = res.season_comparison()
    assert not sc["method"].str.startswith("bench_").any()
    assert {"Sommer", "Herbst", "all"} <= set(sc["season"])
    for _, g in sc.groupby(["target", "season"]):
        assert g["rank"].min() == 1 and abs(g["vs_best"].min()) < 1e-12
        # gemeinsame Zeilen: alle Verfahren einer Gruppe haben gleich viele Werte
        assert g["n"].nunique() == 1
    best = sc[(sc["target"] == "gen_wind_onshore") & (sc["season"] == "all") & (sc["rank"] == 1)]
    assert best["method"].tolist() == ["wetter"]


def test_backtest_resumes_from_checkpoint(snap, tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-044, scope=function)"""
    from ml_train.backtest import Checkpoint

    c = make_cfg()
    c.backtest.test_from = date(2023, 9, 1)
    fb = FeatureBuilder(snap, c)
    first = run_backtest(fb, c, ["kalender"], checkpoint=Checkpoint(tmp_path, "s1", c))
    assert len(list(tmp_path.glob("*.parquet"))) == 2  # Vergleichsverfahren + Variante

    def boom(*_: Any, **__: Any) -> None:
        raise AssertionError("fertiges Testfenster neu trainiert")

    monkeypatch.setattr(TwoStageModel, "fit", boom)
    ck = Checkpoint(tmp_path, "s1", c)
    again = run_backtest(fb, c, ["kalender"], checkpoint=ck)
    assert ck.reused == 2
    cols = ["method", "target", "issue_time", "ts"]
    a = first.predictions.sort_values(cols).reset_index(drop=True)
    b = again.predictions.sort_values(cols).reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b, check_dtype=False)
    # anderer Snapshot: Teile passen nicht mehr, die Variante wird neu trainiert
    with pytest.raises(AssertionError, match="neu trainiert"):
        run_backtest(fb, c, ["kalender"], checkpoint=Checkpoint(tmp_path, "s2", c))


def test_backtest_pauses_before_deadline_and_resumes(snap, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-046, scope=function)"""
    from datetime import UTC, datetime, timedelta

    from ml_train.backtest import Checkpoint, Paused

    c = make_cfg()  # zwei Testfenster (Juli/August und September 2023)
    fb = FeatureBuilder(snap, c)
    full = run_backtest(fb, c, ["kalender"], checkpoint=Checkpoint(tmp_path, "s1", c))
    late = sorted(tmp_path.glob("fold01_kalender_*.parquet"))
    assert len(late) == 1
    late[0].unlink()  # zweites Testfenster fehlt, das erste ist fertig
    t = datetime(2026, 11, 10, 7, 59, tzinfo=UTC)
    # Frist schon vorbei: hält vor den Merkmalen an
    with pytest.raises(Paused, match="Merkmalen"):
        run_backtest(
            fb,
            c,
            ["kalender"],
            checkpoint=Checkpoint(tmp_path, "s1", c),
            deadline=t,
            clock=lambda: t,
        )
    # noch eine Mikrosekunde: das erste Testfenster kommt aus dem Zwischenspeicher, das zweite
    # würde (nach der Dauer der ersten) über die Frist laufen
    ck = Checkpoint(tmp_path, "s1", c)
    with pytest.raises(Paused, match="Testfenster 1 kalender"):
        run_backtest(
            fb,
            c,
            ["kalender"],
            checkpoint=ck,
            deadline=t + timedelta(microseconds=1),
            clock=lambda: t,
        )
    assert ck.reused == 3  # beide Vergleichsteile und das erste Testfenster
    with pytest.raises(ValueError, match="Checkpoint"):
        run_backtest(fb, c, ["kalender"], deadline=t)
    # genug Zeit: der Rest läuft durch und ergibt dasselbe wie der Lauf ohne Pause
    again = run_backtest(
        fb,
        c,
        ["kalender"],
        checkpoint=Checkpoint(tmp_path, "s1", c),
        deadline=t + timedelta(days=1),
        clock=lambda: t,
    )
    cols = ["method", "target", "issue_time", "ts"]
    a = full.predictions.sort_values(cols).reset_index(drop=True)
    b = again.predictions.sort_values(cols).reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b, check_dtype=False)


def test_parse_deadline_next_local_time() -> None:
    """@relation(SWR-MLT-046, scope=function)"""
    from datetime import UTC, datetime

    from ml_train.cli import parse_deadline

    # 02:00 UTC im November = 03:00 Ortszeit: Frist 08:00 Ortszeit am selben Tag
    at = parse_deadline("08:00", datetime(2026, 11, 10, 2, 0, tzinfo=UTC))
    assert at.astimezone(UTC) == datetime(2026, 11, 10, 7, 0, tzinfo=UTC)
    # nach 08:00 gestartet: Frist am nächsten Morgen
    at = parse_deadline("08:00", datetime(2026, 11, 10, 9, 0, tzinfo=UTC))
    assert at.astimezone(UTC) == datetime(2026, 11, 11, 7, 0, tzinfo=UTC)
    assert parse_deadline("2026-11-10T08:00+01:00").hour == 8


def test_rolling_window_resolves_to_last_month_or_season() -> None:
    """@relation(SWR-MLT-045, scope=function)"""
    from ml_train.config import RollingWindow

    w = RollingWindow(months=24, until="month").resolve(date(2026, 11, 5))
    assert (w.start, w.end, w.name) == (
        date(2024, 11, 1),
        date(2026, 10, 31),
        "roll_24m_202411_202610",
    )
    # Jahreswechsel und Monatserster: der laufende Monat gehört nie dazu
    w = RollingWindow(months=12, until="month").resolve(date(2026, 1, 1))
    assert (w.start, w.end) == (date(2025, 1, 1), date(2025, 12, 31))
    # Jahreszeit: Ende der letzten vollen Jahreszeit (Herbst endet im November)
    w = RollingWindow(months=24, until="season").resolve(date(2026, 11, 5))
    assert (w.start, w.end) == (date(2024, 9, 1), date(2026, 8, 31))
    w = RollingWindow(months=24, until="season").resolve(date(2026, 3, 1))
    assert (w.start, w.end) == (date(2024, 3, 1), date(2026, 2, 28))
    w = RollingWindow(months=12, until="season").resolve(date(2026, 1, 15))
    assert (w.start, w.end) == (date(2024, 12, 1), date(2025, 11, 30))
    v2, _ = load_config(ROOT / "config/ml/de_lu_v2.yaml")
    names = [x.name for x in v2.compare_windows(date(2026, 11, 5))]
    assert names == ["w2024_2025", "roll_24m_202411_202610"]


def test_dbsync_rolling_window_rows() -> None:
    """@relation(SWR-MLT-045, scope=function)"""
    from ml_train.config import RollingWindow
    from ml_train.dbsync import metric_rows

    issue = pd.date_range("2025-12-01 08:00", "2026-03-10 08:00", freq="D", tz="UTC")
    bt = pd.DataFrame(
        {
            "target": "load_actual",
            "issue_time": issue,
            "ts": issue + pd.Timedelta(hours=20),
            "lead_day": 1,
            "actual": 10.0,
            "q50": 11.0,
        }
    )
    w = RollingWindow(months=3, until="season").resolve(date(2026, 3, 10))
    assert w.name == "roll_3m_202512_202602"
    rows, checked = metric_rows("v", bt, [w], {"all"})
    assert {r["scope"] for r in rows} == {w.name}
    assert checked == [{"version": "v", "scope": w.name, "covered": True}]
    n = next(r["n"] for r in rows if r["lead_day"] == -1 and r["season"] == "all")
    assert n == 31 + 31 + 28  # Dez bis Feb, ein Ausgabetag je Tag


def test_compare_window_config_checks() -> None:
    """@relation(SWR-MLT-042, scope=function)"""
    from pydantic import ValidationError

    from ml_train.config import CompareWindow

    for bad in (
        {"name": "all", "start": "2024-01-01", "end": "2024-12-31"},
        {"name": "w", "start": "2024-12-31", "end": "2024-01-01"},
        {"name": "W 24", "start": "2024-01-01", "end": "2024-12-31"},
    ):
        with pytest.raises(ValidationError):
            CompareWindow.model_validate(bad)
    v2, _ = load_config(ROOT / "config/ml/de_lu_v2.yaml")
    assert v2.compare is not None and v2.compare.start >= v2.backtest.test_from


def test_folds_expand(cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-040, scope=function)"""
    folds = make_folds(cfg, date(2023, 9, 20))
    assert [f.test_from for f in folds] == [date(2023, 7, 1), date(2023, 9, 1)]
    assert folds[-1].test_to == date(2023, 9, 20)
    assert all(f.train_to < f.test_from for f in folds)


def test_snapshot_roundtrip_checks_hash(snap, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-010, scope=function)"""
    snap.save(tmp_path)
    back = load_snapshot(tmp_path)
    assert back.snapshot_id == snap.manifest["snapshot_id"]
    assert len(back.energy) == len(snap.energy)
    (tmp_path / "energy.parquet").write_bytes(b"kaputt")
    with pytest.raises(ValueError):
        load_snapshot(tmp_path)


def _assert_ordinals(labels: list[str], m: TwoStageModel) -> None:
    """Vollständige Beschriftung: Durchgang, Stufe, Ziel i/n und Out-of-Fold in Reihenfolge."""
    oof = m.uses_stage1 and bool(m.cfg.stage2)
    once: list[str] = []
    for i, t in enumerate(m.cfg.stage1, 1):
        once.append(f"Stufe 1 · {i}/{len(m.cfg.stage1)} {t.code}")
        if oof:
            once.append(f"Stufe 1 · {i}/{len(m.cfg.stage1)} {t.code} · Out-of-Fold")
    once += [f"Stufe 2 · {i}/{len(m.cfg.stage2)} {t.code}" for i, t in enumerate(m.cfg.stage2, 1)]
    if len(labels) == 2 * len(once):
        expected = [f"1/2 Kalibrierung · {x}" for x in once]
        expected += [f"2/2 Endmodell · {x}" for x in once]
    else:
        expected = once
    assert labels == expected


def test_registry_champion_challenger(backtest, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-050, SWR-MLT-051, scope=function)"""
    fb, cfg, res, _ = backtest
    frame = fb.build([date(2023, 3, 1) + pd.Timedelta(days=i) for i in range(0, 120, 3)])
    reg = Registry(str(tmp_path), cfg)
    preds = res.predictions
    man = {"snapshot_id": "synthetic"}
    base = TwoStageModel(cfg, cfg.variant("kalender")).fit(frame)
    v1 = reg.register(
        base, man, preds[preds.method == "kalender"].drop(columns="method"), "champion"
    )
    wx, labels = TwoStageModel(cfg, cfg.variant("wetter")), list[str]()
    wx.fit(frame, progress=labels.append)
    assert len(labels) == wx.fit_steps(frame) and "Stufe 1 · 1/" in labels[0]
    _assert_ordinals(labels, wx)
    v2 = reg.register(wx, man, preds[preds.method == "wetter"].drop(columns="method"))
    assert reg.state()["champion"] == v1 and reg.state()["challengers"] == [v2]
    assert set(reg.active()) == {v1, v2}
    d = reg.evaluate(v2)
    assert not d.overall.empty
    # Laden und Vorhersagen ergibt dieselben Werte wie das Modell im Speicher
    loaded = reg.load(v2, tmp_path / "cache")
    test = fb.build([date(2023, 9, 1)], need_weather=True)
    a, b = wx.predict(test), loaded.predict(test)
    pd.testing.assert_frame_equal(a["da_price_de_lu"], b["da_price_de_lu"])


def test_attach_backtest_to_registered_version(backtest, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-052, scope=function)"""
    fb, cfg, res, _ = backtest
    frame = fb.build([date(2023, 3, 1) + pd.Timedelta(days=i) for i in range(0, 60, 3)])
    reg = Registry(str(tmp_path), cfg)
    model = TwoStageModel(cfg, cfg.variant("kalender")).fit(frame)
    v = reg.register(model, {"snapshot_id": "synthetic"}, None, "champion")
    assert reg.backtest(v) is None
    bt = res.predictions.query("method == 'kalender'").drop(columns="method")
    reg.attach_backtest(v, bt, {"backtest_seconds": 1.0})
    got = reg.backtest(v)
    assert got is not None and len(got) == len(bt)
    man = reg.manifest(v)
    assert man["files"][-2:] == ["backtest.parquet", "manifest.json"]
    assert man["backtest_seconds"] == 1.0 and man["variant"]["name"] == "kalender"


def test_compare_blocks_group_regression() -> None:
    """@relation(SWR-MLT-051, scope=function)"""
    rng = np.random.default_rng(1)
    ts = pd.date_range("2024-01-01", periods=2000, freq="h", tz="UTC")
    base = pd.DataFrame(
        {
            "target": "x",
            "issue_time": ts.floor("D"),
            "ts": ts,
            "lead_day": 1,
            "actual": rng.normal(0, 1, len(ts)),
        }
    )
    champ = base.assign(q10=-1.3, q50=0.0, q90=1.3)
    # Challenger überall etwas besser, aber im Winter deutlich schlechter
    better = base["actual"] * 0.3
    winter = ts.month.isin([1, 2])
    chal = base.assign(q50=np.where(winter, 2.0, better))
    chal = chal.assign(q10=chal["q50"] - 1.0, q90=chal["q50"] + 1.0)
    from ml_train.config import PromotionRule

    d = compare(champ, chal, PromotionRule(max_group_loss=0.05, min_group_n=50))
    assert not d.promote
    assert any("Winter" in r for r in d.reasons)


def test_compare_mean_over_targets_recent_years_weigh_more() -> None:
    """@relation(SWR-MLT-051, scope=function)"""
    from ml_train.config import PromotionRule
    from ml_train.registry import year_weights

    years = pd.Series([2020, 2021, 2022, 2023, 2024, 2025, 2026])
    assert year_weights(years, 5).tolist() == [1, 1, 1, 2, 3, 4, 5]

    rng = np.random.default_rng(3)
    ts = pd.date_range("2025-01-01", "2026-12-31 23:00", freq="h", tz="UTC")
    rows = []
    for target in ("a", "b"):
        rows.append(
            pd.DataFrame(
                {
                    "target": target,
                    "issue_time": ts.floor("D") - pd.Timedelta(days=1),
                    "ts": ts,
                    "lead_day": 1,
                    "actual": rng.normal(0, 1, len(ts)),
                }
            )
        )
    base = pd.concat(rows, ignore_index=True)
    champ = _quantiles(base, np.zeros(len(base)))
    noise = rng.normal(0, 1, len(base))
    # Ziel a deutlich besser, Ziel b etwas schlechter: im Mittel gewinnt der Challenger
    q50 = np.where(base["target"] == "a", base["actual"] * 0.5, 0.3 * noise)
    d = compare(champ, _quantiles(base, q50), PromotionRule())
    assert d.promote, d.reasons
    gain = d.overall.set_index("target")["gain"]
    assert gain["a"] > 0 > gain["b"]
    # Ein Ziel ohne Vergleich (Challenger ohne Werte) gibt keine Freigabe
    blind = _quantiles(base, np.where(base["target"] == "b", np.nan, q50))
    d = compare(champ, blind, PromotionRule())
    assert not d.promote
    assert any("kein Vergleich für b" in r for r in d.reasons), d.reasons

    # 2022 deutlich besser, 2026 etwas schlechter: gleich gewichtet gewänne er, aber 2026 zählt
    # 5-fach und 2022 nur einfach
    ts = pd.date_range("2022-01-01", "2022-06-30", freq="h", tz="UTC").append(
        pd.date_range("2026-01-01", "2026-06-30", freq="h", tz="UTC")
    )
    base = pd.DataFrame(
        {
            "target": "a",
            "issue_time": ts.floor("D") - pd.Timedelta(days=1),
            "ts": ts,
            "lead_day": 1,
            "actual": rng.normal(0, 1, len(ts)),
        }
    )
    champ = _quantiles(base, np.zeros(len(base)))
    q50 = np.where(ts.year == 2026, 0.5 * rng.normal(0, 1, len(ts)), base["actual"] * 0.5)
    assert compare(champ, _quantiles(base, q50), PromotionRule(recent_weight=1)).promote
    d = compare(champ, _quantiles(base, q50), PromotionRule())
    assert not d.promote
    assert any("gewichteten Mittel" in r for r in d.reasons)


def _horizon_rows(leads: list[int], rng: np.random.Generator) -> pd.DataFrame:
    ts = pd.date_range("2024-01-01", periods=24 * 120, freq="h", tz="UTC")
    hour = np.arange(len(ts))
    actual = np.sin(2 * np.pi * hour / 168) + rng.normal(0, 0.3, len(ts))
    parts = [
        pd.DataFrame(
            {
                "target": "x",
                "issue_time": ts.floor("D") - pd.Timedelta(days=lead),
                "ts": ts,
                "lead_day": lead,
                "actual": actual,
            }
        )
        for lead in leads
    ]
    return pd.concat(parts, ignore_index=True)


def _quantiles(df: pd.DataFrame, q50: np.ndarray) -> pd.DataFrame:
    return df.assign(q50=q50, q10=q50 - 0.5, q90=q50 + 0.5)


def test_compare_by_horizon_class() -> None:
    """@relation(SWR-MLT-051, scope=function)"""
    from ml_train.config import PromotionRule
    from ml_train.registry import week_reference

    rng = np.random.default_rng(2)
    rule = PromotionRule(min_group_n=50)
    short = _horizon_rows([1], rng)
    champ = _quantiles(short, short["actual"].to_numpy() + 0.4)
    full = _horizon_rows([1, 10], rng)
    good = full["actual"].to_numpy() + rng.normal(0, 0.1, len(full))
    # Vorwoche nur aus Werten vor der Ausgabe: für D+10 der Wert von vor zwei Wochen
    ref = week_reference(full)
    row = full.index[(full["lead_day"] == 10)][400]
    want = full.loc[(full["ts"] == full.loc[row, "ts"] - pd.Timedelta(days=14)), "actual"]
    assert ref.loc[row, "q50"] == pytest.approx(want.iloc[0])

    # D+15-Challenger gegen D+7-Champion: kurz gegen Champion, lang gegen Vorwoche
    d = compare(champ, _quantiles(full, good), rule)
    assert d.promote, d.reasons
    assert set(zip(d.overall["class"], d.overall["reference"], strict=True)) == {
        ("kurz", "champion"),
        ("lang", "vorwoche"),
    }
    # Gut bis D+7, aber ab D+8 schlechter als die Vorwoche: keine Freigabe
    bad = np.where(full["lead_day"] == 10, full["actual"] + 3.0, good)
    d = compare(champ, _quantiles(full, bad), rule)
    assert not d.promote
    assert any("lang gegen vorwoche" in r for r in d.reasons)
    assert not any("kurz" in r for r in d.reasons)
    # Kurzer Challenger gegen langen Champion: Vorlauftage gingen verloren
    d = compare(_quantiles(full, good), champ, rule)
    assert not d.promote
    assert any(r.startswith("lang: Challenger deckt") for r in d.reasons)


def test_dbsync_roles_and_metrics() -> None:
    """@relation(SWR-MLT-053, scope=function)"""
    from ml_train.dbsync import metric_rows, roles

    st = {
        "champion": "c-kalender-2-x",
        "challengers": ["c-wetter-3-x"],
        "baseline": "c-kalender-1-x",
        "previous": ["c-kalender-0-x"],
        "history": [{"version": v} for v in ("c-old-0-x", "c-kalender-0-x", "c-kalender-2-x")],
    }
    assert roles(st) == {
        "c-old-0-x": "retired",
        "c-kalender-0-x": "previous",
        "c-kalender-1-x": "baseline",
        "c-wetter-3-x": "challenger",
        "c-kalender-2-x": "champion",
    }
    ts = pd.date_range("2024-01-01", periods=48, freq="h", tz="UTC")
    bt = pd.DataFrame(
        {
            "target": "load_actual",
            "issue_time": ts[0],
            "ts": ts,
            "lead_day": [1] * 24 + [2] * 24,
            "actual": 10.0,
            "q10": 8.0,
            "q50": [11.0] * 24 + [13.0] * 24,
            "q90": 12.0,
        }
    )
    out, checked = metric_rows("v", bt)
    rows = {r["lead_day"]: r for r in out if r["season"] == "all"}
    winter = {r["lead_day"]: r for r in out if r["season"] == "Winter"}
    assert {r["season"] for r in out} == {"all", "Winter"} and winter[-1]["mae"] == 2.0
    assert set(rows) == {-1, 1, 2} and {r["scope"] for r in out} == {"all"}
    assert rows[1]["mae"] == 1.0 and rows[2]["mae"] == 3.0 and rows[-1]["mae"] == 2.0
    assert rows[-1]["n"] == 48 and rows[1]["coverage80"] == 1.0
    assert checked == [{"version": "v", "scope": "all", "covered": True}]


def test_dbsync_window_metrics_once() -> None:
    """@relation(SWR-MLT-042, SWR-MLT-053, scope=function)"""
    from ml_train.config import CompareWindow
    from ml_train.dbsync import metric_rows

    issue = pd.date_range("2024-01-01 08:00", periods=10, freq="D", tz="UTC")
    bt = pd.DataFrame(
        {
            "target": "load_actual",
            "issue_time": issue,
            "ts": issue + pd.Timedelta(hours=20),
            "lead_day": 1,
            "actual": 10.0,
            "q50": [11.0] * 5 + [14.0] * 5,  # Fehler 1 in den ersten, 4 in den letzten 5 Tagen
        }
    )
    w = CompareWindow(name="w1", start=date(2024, 1, 6), end=date(2024, 1, 10))
    rows, checked = metric_rows("v", bt, [w])
    win = {r["lead_day"]: r for r in rows if r["scope"] == "w1" and r["season"] == "all"}
    assert win[1]["n"] == 5 and win[1]["mae"] == 4.0
    assert {(c["scope"], c["covered"]) for c in checked} == {("all", True), ("w1", True)}
    # schon geprüfte Sichten werden nicht neu berechnet
    assert metric_rows("v", bt, [w], {"all", "w1"}) == ([], [])
    rows, checked = metric_rows("v", bt, [w], {"all"})
    assert {r["scope"] for r in rows} == {"w1"}
    # Fenster über das Ende des Backtests hinaus: vermerkt, aber ohne Kennzahlen
    late = CompareWindow(name="w2", start=date(2024, 1, 6), end=date(2024, 1, 20))
    rows, checked = metric_rows("v", bt, [late], {"all"})
    assert rows == [] and checked == [{"version": "v", "scope": "w2", "covered": False}]


def test_due_issues_catches_up_missed_hours() -> None:
    """@relation(SWR-MLT-061, scope=function)"""
    now = pd.Timestamp("2026-10-26T10:01:30", tz="UTC")
    assert due_issues(now, None, 24) == [pd.Timestamp("2026-10-26T10", tz="UTC")]
    last = pd.Timestamp("2026-10-26T07", tz="UTC")
    assert due_issues(now, last, 24) == list(
        pd.date_range("2026-10-26T08", "2026-10-26T10", freq="h", tz="UTC")
    )
    assert due_issues(now, pd.Timestamp("2026-10-26T10", tz="UTC"), 24) == []
    # Nachholen ist nach hinten begrenzt
    assert len(due_issues(now, pd.Timestamp("2026-10-20T00", tz="UTC"), 3)) == 4


def test_next_wake_on_full_hour() -> None:
    """@relation(SWR-MLT-061, scope=function)"""
    assert next_wake(pd.Timestamp("2026-10-26T09:59", tz="UTC"), 3600) == pd.Timestamp(
        "2026-10-26T10:01", tz="UTC"
    )
    assert next_wake(pd.Timestamp("2026-10-26T10:00:30", tz="UTC"), 3600) == pd.Timestamp(
        "2026-10-26T10:01", tz="UTC"
    )
    assert next_wake(pd.Timestamp("2026-10-26T10:05", tz="UTC"), 3600) == pd.Timestamp(
        "2026-10-26T11:01", tz="UTC"
    )


def test_by_issue_groups_versions_per_issue() -> None:
    """@relation(SWR-MLT-060, scope=function)"""
    a, b, c = (pd.Timestamp(f"2026-10-26T{h:02d}", tz="UTC") for h in (8, 9, 10))
    assert by_issue({"neu1": [c, a], "neu2": [a, b], "neu3": []}) == {
        a: ["neu1", "neu2"],
        b: ["neu2"],
        c: ["neu1"],
    }
    assert list(by_issue({"neu1": [c, a, b]})) == [a, b, c]


def test_compare_issue_matches_dashboard_hours() -> None:
    """@relation(SWR-MLT-062, scope=function)"""
    assert compare_issue(pd.Timestamp("2026-10-27T08", tz="UTC"))
    # 10 Uhr Ortszeit: im Winter 09 UTC, im Sommer 08 UTC
    assert compare_issue(pd.Timestamp("2026-10-27T09", tz="UTC"))
    assert compare_issue(pd.Timestamp("2026-07-01T08", tz="UTC"))
    assert not compare_issue(pd.Timestamp("2026-07-01T09", tz="UTC"))
    assert not compare_issue(pd.Timestamp("2026-10-27T18", tz="UTC"))


def test_needs_weather_from_manifest_variant(cfg_v2) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-063, scope=function)"""

    class Reg:
        def manifest(self, version: str) -> dict[str, dict[str, str]]:
            return {"variant": {"name": version}}

    reg: Any = Reg()
    assert not needs_weather(cfg_v2, reg, ["kalender", "frei"])
    assert needs_weather(cfg_v2, reg, ["frei", "wetter_frei"])
    assert needs_weather(cfg_v2, reg, ["gibt_es_nicht"])


def test_grenzkosten_only_uses_known_hours(snap, cfg_v2) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-021, SWR-MLT-026, scope=function)"""
    sg = cfg_v2.series_groups["grenzkosten"]
    assert {"residual_load", "gen_lignite", "gen_gas"} <= set(sg.stored_codes)
    fb = FeatureBuilder(snap, cfg_v2)
    frame = fb.build([date(2023, 5, 10)])
    X = frame.X
    assert set(frame.groups["grenzkosten"]) >= {"gk_hoch_14d", "gk_braunkohle_56d", "gk_niveau"}
    # Fenster endet mit der letzten bekannten Ist-Stunde (08 UTC - 2 h), Preise danach zählen
    # nicht, obwohl der Preis des Liefertags schon feststeht
    issue = pd.Timestamp("2023-05-10 08:00", tz="UTC")
    end = issue - pd.Timedelta(hours=2)
    e = fb.energy.loc[end - pd.Timedelta(days=14) : end - pd.Timedelta(hours=1)]
    high = e["residual_load"] >= e["residual_load"].quantile(0.75)
    expected = e.loc[high, "da_price_de_lu"].median()
    assert X["gk_hoch_14d"].iloc[0] == pytest.approx(expected, rel=1e-5)
    assert X["gk_niveau"].iloc[0] == pytest.approx(max(expected, sg.floor), rel=1e-5)
    # ein Liefertag später ändert den Wert erst ab der nächsten Ausgabe
    shifted = fb.energy.copy()
    shifted.loc[end:, "da_price_de_lu"] += 1000.0
    fb.energy = shifted
    fb._gk_hours.clear()
    assert fb.build([date(2023, 5, 10)]).X["gk_hoch_14d"].iloc[0] == pytest.approx(expected)


def test_scaled_target_trains_and_predicts(snap, cfg_v2, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-027, scope=function)"""
    cfg_v2.lgbm.n_estimators = 30
    fb = FeatureBuilder(snap, cfg_v2)
    frame = fb.build([date(2022, 10, 1) + pd.Timedelta(days=i) for i in range(0, 200, 4)])
    m = TwoStageModel(cfg_v2, cfg_v2.variant("frei_gk_skaliert")).fit(frame)
    price = m.stage2["da_price_de_lu"]
    assert price.scale == "gk_niveau" and "gk_niveau" in m.features()
    assert m.stage1["load_actual"].scale is None
    test = fb.build([date(2023, 6, 1)])
    out = m.predict(test)["da_price_de_lu"]
    assert out["q50"].notna().all()
    # Prognose = Zentrum + Baumausgabe x Niveau (Baum lernt die Abweichung relativ zum Niveau)
    s1 = {c: q.predict(test.X)["q50"].to_numpy() for c, q in m.stage1.items()}
    X1 = m._with_stage1(test.X, s1)
    raw = np.sort(
        np.column_stack([b.predict(X1[price.features]) for b in price.boosters.values()]), axis=1
    )[:, 1]
    expected = X1[price.center].to_numpy() + raw * X1["gk_niveau"].to_numpy()
    assert price.predict(X1)["q50"].to_numpy() == pytest.approx(expected, rel=1e-6)
    # Ablage und Laden behalten die Bezugsspalte
    d = price.save(tmp_path)
    assert type(price).load(d, tmp_path, cfg_v2.lgbm).scale == "gk_niveau"


def test_run_job_snapshot_has_no_variant(cfg, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-003, scope=function)"""
    from ml_train import cli

    job = RecordingJob()
    started: list[Any] = []
    monkeypatch.setattr(cli, "open_job_log", lambda: job)
    monkeypatch.setattr(job, "start", lambda *a: started.append(a))
    monkeypatch.setattr(cli, "cmd_snapshot", lambda cfg, a, job: 0)
    a = cli.build_parser().parse_args(["snapshot", "--out", "/tmp/x"])
    assert cli.run_job(cfg, "sha", a) == 0
    assert started[0][2] == []


def test_rotating_issue_hours_and_rest_of_day(snap, cfg_v2) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-020, scope=function)"""
    cfg_v2.issue.hours_utc = [2, 8, 14, 20]
    cfg_v2.issue.lead_days = [0, 1, 2]
    fb = FeatureBuilder(snap, cfg_v2)
    days = [date(2023, 5, 8) + pd.Timedelta(days=i) for i in range(4)]
    issues = fb.issues(days)
    # reihum nach Datum: jede Stunde einmal in vier aufeinanderfolgenden Tagen
    assert sorted(i.hour for i in issues) == [2, 8, 14, 20]
    frame = fb.build(days)
    meta = frame.meta
    # Vorlauftag 0: nur Stunden ab der Ausgabe bis Mitternacht Ortszeit
    rest = meta[meta["lead_day"] == 0]
    assert (rest["ts"] >= rest["issue_time"]).all()
    late = next(i for i in issues if i.hour == 14)
    assert len(rest[rest["issue_time"] == late]) == 8  # 16 bis 24 Uhr Ortszeit (Sommerzeit)
    # Ausgabe 14 UTC (16 Uhr): Preis für D+1 steht fest, ist kein Lernziel und wird übernommen
    at_late = (meta["issue_time"] == late).to_numpy()
    d1 = at_late & (meta["lead_day"] == 1).to_numpy()
    assert frame.y.loc[d1, "da_price_de_lu"].isna().all()
    assert frame.known is not None
    assert frame.known.loc[d1, "da_price_de_lu"].notna().all()
    assert frame.y.loc[d1, "load_actual"].notna().all()
    assert frame.known.loc[at_late, "load_actual"].isna().all()
    # Ausgabe 08 UTC (10 Uhr): D+1 noch offen
    early = (meta["issue_time"].dt.hour == 8).to_numpy() & (meta["lead_day"] == 1).to_numpy()
    assert frame.y.loc[early, "da_price_de_lu"].notna().all()
    # Prognose übernimmt bekannte Preise in allen Quantilen
    cfg_v2.lgbm.n_estimators = 20
    train = fb.build([date(2022, 9, 1) + pd.Timedelta(days=i) for i in range(0, 200, 3)])
    m = TwoStageModel(cfg_v2, cfg_v2.variant("kalender")).fit(train)
    out = m.predict(frame)["da_price_de_lu"]
    kn = frame.known["da_price_de_lu"].to_numpy()
    assert np.allclose(out.loc[d1, "q10"], kn[d1]) and np.allclose(out.loc[d1, "q90"], kn[d1])


def test_calibration_widens_bands_per_lead_day(snap, cfg, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-031, scope=function)"""
    cfg.lgbm.n_estimators = 40
    cfg.calibration.months = 3
    cfg.calibration.min_rows = 50
    fb = FeatureBuilder(snap, cfg)
    frame = fb.build([date(2022, 7, 1) + pd.Timedelta(days=i) for i in range(0, 420, 2)])
    m = TwoStageModel(cfg, cfg.variant("kalender"))
    labels: list[str] = []
    m.fit(frame, progress=labels.append)
    assert len(labels) == m.fit_steps(frame) == m.fit_steps()
    assert labels[0] == "1/2 Kalibrierung · Stufe 1 · 1/3 load_actual"
    assert labels[-1].startswith("2/2 Endmodell · Stufe 2 · ")
    _assert_ordinals(labels, m)
    # zu wenig Daten für die Kalibrierung: nur ein Durchgang, und so viele Schritte zählt fit_steps
    small = frame.subset(np.arange(len(frame)) < 500)
    assert m.fit_steps(small) == m.fit_steps() // 2
    sh = m.stage2["da_price_de_lu"].shifts
    assert set(sh) == set(cfg.issue.lead_days)
    assert set(sh[1]) == {"q10", "q90"}
    # Abstand P10-P90 wird nach Kalibrierung nicht schmaler, wenn das Band zu schmal war
    assert all(np.isfinite(v) for d in sh.values() for v in d.values())
    # Ablage und Laden behalten die Verschiebungen und die Vorlauftage
    from ml_train.registry import Registry

    reg = Registry(str(tmp_path), cfg)
    v = reg.register(m, {"snapshot_id": "synthetic"}, None, "champion")
    loaded = reg.load(v, tmp_path / "cache")
    assert loaded.stage2["da_price_de_lu"].shifts == sh
    assert loaded.lead_days == cfg.issue.lead_days
    test = fb.build([date(2023, 9, 1)])
    pd.testing.assert_frame_equal(
        m.predict(test)["da_price_de_lu"], loaded.predict(test)["da_price_de_lu"]
    )


def test_calibration_keeps_median(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """Verschiebt die Kalibrierung P90 unter P50, bleibt der Median gleich.

    @relation(SWR-MLT-031, scope=function)
    """
    cfg.lgbm.n_estimators = 20
    cfg.calibration.months = 0
    fb = FeatureBuilder(snap, cfg)
    frame = fb.build([date(2022, 7, 1) + pd.Timedelta(days=i) for i in range(0, 200, 4)])
    m = TwoStageModel(cfg, cfg.variant("kalender"))
    m.fit(frame)
    test = fb.build([date(2023, 9, 1)])
    before = m.predict(test)["da_price_de_lu"]
    qm = m.stage2["da_price_de_lu"]
    qm.shifts = {d: {"q90": -500.0} for d in cfg.issue.lead_days}
    after = m.predict(test)["da_price_de_lu"]
    pd.testing.assert_series_equal(after["q50"], before["q50"])
    assert (after["q10"] <= after["q50"]).all() and (after["q90"] >= after["q50"]).all()


def test_feature_importance_by_group(snap, cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-072, scope=function)"""
    cfg.lgbm.n_estimators = 10
    cfg.lgbm.n_jobs = 1
    variant = Variant(name="t", groups=["calendar", "lags", "capacity", "weather", "stage1"])
    frame = FeatureBuilder(snap, cfg).build(
        issue_days_between(date(2023, 3, 1), date(2023, 5, 1), 7)
    )
    model = TwoStageModel(cfg, variant).fit(frame)
    table = feature_importance(model)
    assert set(table["target"]) == set(cfg.targets)
    assert set(table["stage"]) == {"stage1", "stage2"}
    np.testing.assert_allclose(table.groupby("target")["gain_pct"].sum(), 100.0)
    groups = by_group(table)
    assert set(groups["group"]) <= {"calendar", "lags", "capacity", "weather", "stage1"}
    price = groups[groups["target"] == "da_price_de_lu"]
    assert price["gain_pct"].is_monotonic_decreasing
    assert price.loc[price["group"] == "stage1", "gain_pct"].iloc[0] > 0


def test_feature_group_from_name(cfg) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-072, scope=function)"""
    v2, _ = load_config(ROOT / "config/ml/de_lu_v2.yaml")
    variant = v2.variant("wetter_frei_gk_skaliert_nachbarwetter")
    expected = {
        "hour": "calendar",
        "lead_h": "calendar",
        "s1_load_actual": "stage1",
        "cap_pv": "capacity",
        "wx_gfs_v": "nwp_version",
        "wx_nb_fr_wind_cf": "nachbarwetter",
        "wx_en_de_wind_on_wind_cf_mean": "gefs",
        "wx_pv_roof_ghi": "weather",
        "gk_niveau": "grenzkosten",
        "lag_da_price_fr_mean_7d": "nachbarn",
        "lag_da_price_de_lu_mean_day": "lags",
        "fc_load_da_forecast": "lastprognose",
        "asof_mw_base_chg": "marktwerte",
        "asof_gas_eu_m": "brennstoffe",
        "unbekannt": "sonstige",
    }
    assert {k: feature_group(k, v2, variant) for k in expected} == expected


def test_compact_weather_parts() -> None:
    """@relation(SWR-MLT-010, scope=function)"""
    from ml_train.snapshot import compact_weather

    def part(features: list[str]) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "run_time": pd.Timestamp("2026-01-01", tz="UTC"),
                "valid_time": pd.date_range("2026-01-01", periods=len(features), tz="UTC"),
                "feature": features,
                "value": np.arange(len(features), dtype="float64"),
                "region": "gefs:DE:area",
            }
        )

    raw = part(["x", "y"])
    a, b = compact_weather(raw), compact_weather(part(["z", "x"]))
    assert list(a.columns) == ["run_time", "valid_time", "feature", "value"]
    assert a["feature"].dtype == "category" and a["value"].dtype == np.float32
    np.testing.assert_array_equal(a["value"].to_numpy(), np.asarray(raw["value"], dtype=np.float32))
    for col in ("run_time", "valid_time"):
        pd.testing.assert_series_equal(a[col], raw[col].dt.tz_convert("UTC"), check_dtype=False)
    both = pd.concat([a, b], ignore_index=True)
    assert list(both["feature"].astype(object)) == ["x", "y", "z", "x"]
    assert both["valid_time"].dt.tz is not None


def test_snapshot_source_classes() -> None:
    """Lizenzklasse je Energiequelle im Snapshot-Manifest.

    @relation(SWR-MLT-010, scope=function)
    """
    from ml_train.snapshot import source_classes

    classes = source_classes(
        [("smard", True, True), ("regelleistung", False, True), ("entsoe", False, False)]
    )
    assert classes == {"smard": "frei", "regelleistung": "nur Training", "entsoe": "unfrei"}


def test_backtest_per_fold_then_assemble(snap, tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Je Testfenster ein Lauf (Matrix-Job), danach Zusammensetzen ohne Merkmale und Training.

    @relation(SWR-MLT-048, scope=function)
    """
    from ml_train.backtest import Checkpoint, fold_plan

    c = make_cfg()
    fb = FeatureBuilder(snap, c)
    plan = fold_plan(fb, c)
    assert [p["fold"] for p in plan] == [0, 1] and plan[0]["test_from"] == "2023-07-01"
    whole = run_backtest(fb, c, ["kalender"])
    for p in plan:  # jedes Testfenster in einem eigenen Ordner, wie in getrennten Jobs
        job = RecordingJob()
        part = run_backtest(
            fb,
            c,
            ["kalender"],
            job=job,
            checkpoint=Checkpoint(tmp_path / f"job{p['fold']}", "s1", c),
            only_folds=[int(p["fold"])],
        )
        assert set(part.predictions["fold"]) == {p["fold"]}
        # Nenner sind alle Testfenster, nicht nur die des Jobs (früher „Testfenster 2/1“)
        assert job.labels[1].startswith(f"Testfenster {int(p['fold']) + 1}/{len(plan)} · ")
    merged = tmp_path / "teile"
    merged.mkdir()
    for f in tmp_path.glob("job*/*"):
        f.rename(merged / f.name)

    def boom(*_: Any, **__: Any) -> None:
        raise AssertionError("beim Zusammensetzen neu gerechnet")

    monkeypatch.setattr(TwoStageModel, "fit", boom)
    monkeypatch.setattr(FeatureBuilder, "build", boom)
    ck = Checkpoint(merged, "s1", c)
    again = run_backtest(fb, c, ["kalender"], checkpoint=ck)
    assert ck.reused == 4
    cols = ["method", "target", "issue_time", "ts"]
    a = whole.predictions.sort_values(cols).reset_index(drop=True)
    b = again.predictions.sort_values(cols).reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b, check_dtype=False)
    with pytest.raises(ValueError, match="gibt es nicht"):
        run_backtest(fb, c, ["kalender"], only_folds=[7])


def test_job_log_off_without_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """``PDB_ML_JOB_LOG=false`` (Actions) öffnet keine Datenbank und warnt nicht."""
    from ml_train import jobs

    monkeypatch.setenv("PDB_ML_JOB_LOG", "false")
    monkeypatch.setattr(jobs.log, "warning", lambda *a, **k: pytest.fail("warnt"))
    job = jobs.open_job_log()
    assert job.engine is None
    seen: list[dict[str, Any]] = []
    monkeypatch.setattr(jobs.log, "info", lambda event, **kw: seen.append(kw))
    job.start("backtest", "de_lu_v2", total=4)
    job.step("Snapshot laden")
    job.step("Merkmale bilden")
    # Zählerstand auch ohne Datenbank
    assert [s["progress"] for s in seen] == ["1/4, 0 % erledigt", "2/4, 25 % erledigt"]


# --- Knappheit: Merit-Order-Basis, Gewichtung, Kalibrierung je Klasse, Spitzenkennzahlen ------


def test_merit_order_curve_fits_knee_and_extrapolates() -> None:
    """@relation(SWR-MLT-035, scope=function)"""
    from ml_train.merit_order import MeritOrderCurve

    rng = np.random.default_rng(3)
    r = rng.uniform(20, 66, 4000)
    z = 0.2 + 0.015 * r + 0.008 * np.maximum(0, r - 58) ** 2 + rng.normal(0, 0.03, len(r))
    mo = MeritOrderCurve.fit(r, z)
    assert abs(mo.knee - 58) <= 2
    assert mo.c > 0
    # über den Trainingsbereich hinaus steigt die Kurve weiter
    assert mo.z(np.array([70.0]))[0] > mo.z(np.array([66.0]))[0] + 0.1
    # Erwartungswert über die Streuung: oberhalb des Knicks höher, ohne Streuung gleich
    x = np.array([62.0, 62.0])
    zm = mo.z_mean(x, np.array([0.0, 4.0]))
    assert zm[0] == pytest.approx(mo.z(x)[0])
    assert zm[1] > zm[0]
    assert MeritOrderCurve.from_dict(mo.to_dict()) == mo
    with pytest.raises(ValueError, match="zu wenige"):
        MeritOrderCurve.fit(np.array([30.0, 40.0]), np.array([1.0, 1.0]))


def test_merit_order_basis_trains_predicts_and_loads(snap, cfg_v2, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-035, SWR-MLT-036, SWR-MLT-037, scope=function)"""
    from ml_train.models import MO_COLUMNS
    from ml_train.registry import Registry

    cfg_v2.lgbm.n_estimators = 20
    cfg_v2.calibration.months = 3
    cfg_v2.calibration.min_rows = 50
    v = cfg_v2.variant("frei_gk_skaliert").model_copy(
        update={
            "name": "frei_gk_mobasis",
            "merit_order": "basis",
            "scarcity_weight": 1.0,
            "calibrate_residual_gw": [40.0],
        }
    )
    cfg_v2.variants.append(v)
    fb = FeatureBuilder(snap, cfg_v2)
    frame = fb.build([date(2022, 7, 1) + pd.Timedelta(days=i) for i in range(0, 420, 3)])
    m = TwoStageModel(cfg_v2, v)
    w = m._weights(cfg_v2.stage2[0], frame)
    assert w is not None
    r = m._actual_residual_gw(frame)
    low, high = r < 50, r > 60
    assert low.any() and high.any()
    assert np.allclose(w[low], 1.0)
    assert np.allclose(w[high], 1.0 + np.clip((r[high] - 50) / 10, 0, 2))
    assert m._weights(cfg_v2.stage1[0], frame) is None
    m.fit(frame)
    assert m.merit_order is not None
    price = m.stage2["da_price_de_lu"]
    assert price.center == "mo_preis" and price.scale == "gk_niveau"
    assert set(MO_COLUMNS) <= set(price.features)
    assert price.class_col == "s1_residual_load" and price.class_edges == [40000.0]
    assert price.class_shifts and all(
        set(sh) == {"q10", "q90"} for sh in price.class_shifts.values()
    )
    assert "gk_niveau" in m.features() and not set(MO_COLUMNS) & set(m.features())
    test = fb.build([date(2023, 9, 1)])
    out = m.predict(test)["da_price_de_lu"]
    assert out["q50"].notna().all()
    reg = Registry(str(tmp_path), cfg_v2)
    ver = reg.register(m, {"snapshot_id": "synthetic"}, None, "champion")
    loaded = reg.load(ver, tmp_path / "cache")
    assert loaded.merit_order == m.merit_order
    assert loaded.stage2["da_price_de_lu"].class_shifts == price.class_shifts
    pd.testing.assert_frame_equal(out, loaded.predict(test)["da_price_de_lu"])


def test_merit_order_needs_grenzkosten(snap, cfg_v2) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-035, scope=function)"""
    groups = cfg_v2.variant("frei").groups
    with pytest.raises(ValueError, match="grenzkosten"):
        Variant(name="x", groups=groups, merit_order="merkmal")
    no_s1 = [g for g in groups if g != "stage1"]
    for opt in ({"scarcity_weight": 1.0}, {"calibrate_residual_gw": [55.0]}):
        with pytest.raises(ValueError, match="stage1"):
            Variant(name="x", groups=no_s1, **opt)
    # mehrere Preisziele: eine Kurve passt nicht für alle
    cfg_v2.lgbm.n_estimators = 5
    v = cfg_v2.variant("frei_gk_skaliert").model_copy(update={"merit_order": "merkmal"})
    cfg_v2.stage2 = [*cfg_v2.stage2, cfg_v2.stage2[0].model_copy(update={"code": "da_price_at"})]
    fb = FeatureBuilder(snap, cfg_v2)
    frame = fb.build([date(2022, 10, 1) + pd.Timedelta(days=i) for i in range(0, 60, 6)])
    with pytest.raises(ValueError, match="genau ein Preisziel"):
        TwoStageModel(cfg_v2, v).fit(frame)


def test_class_shift_moves_only_its_class() -> None:
    """@relation(SWR-MLT-037, scope=function)"""
    from ml_train.config import LgbmParams
    from ml_train.models import QuantileModel

    rng = np.random.default_rng(1)
    X = pd.DataFrame(
        {"x": rng.normal(size=400), "r": np.r_[np.full(200, 30e3), np.full(200, 60e3)]}
    )
    X["lead_day"] = 1
    y = X["x"].to_numpy() + np.where(X["r"] > 50e3, rng.normal(0, 3, 400), rng.normal(0, 0.3, 400))
    p = LgbmParams(num_leaves=4, n_estimators=10, n_jobs=1)
    m = QuantileModel("y", [0.1, 0.5, 0.9], ["x"], p).fit(X, y)
    m.class_col, m.class_edges = "r", [50e3]
    from ml_train.config import CalibrationConfig

    cal = CalibrationConfig(months=1, min_rows=50)
    lead = m.calibration_shifts(X, y, cal)
    cls = m.calibration_class_shifts(X, y, cal, lead)
    assert set(cls) == {0, 1}
    # die laute Klasse bekommt das breitere Band
    assert cls[1]["q90"] > cls[0]["q90"] and cls[1]["q10"] < cls[0]["q10"]
    m.shifts, m.class_shifts = lead, cls
    out = m.predict(X)
    high = (X["r"] > 50e3).to_numpy()
    width = (out["q90"] - out["q10"]).to_numpy()
    assert width[high].mean() > 2 * width[~high].mean()


def test_score_reports_peak_hours() -> None:
    """@relation(SWR-MLT-049, scope=function)"""
    from ml_train.metrics import add_context, peak_rows, score

    ts = pd.date_range("2025-01-01", periods=24 * 60, freq="h", tz="UTC")
    actual = np.r_[100 + np.random.default_rng(2).normal(0, 5, len(ts) - 100), np.full(100, 600.0)]
    pred = pd.DataFrame(
        {
            "ts": ts,
            "issue_time": ts.floor("D") - pd.Timedelta(hours=16),
            "lead_day": 1,
            "target": "da_price_de_lu",
            "method": "m",
            "actual": actual,
            "q50": np.full(len(ts), 100.0),
            "q10": 80.0,
            "q90": 120.0,
        }
    )
    peak = peak_rows(pred)
    assert peak[-100:].all() and peak.sum() < 0.2 * len(ts)
    s = score(add_context(pred), ["method", "target"]).iloc[0]
    assert s["mae_spitze"] > 3 * s["mae"]
    assert s["ueber_p90_spitze"] > 0.5
    assert s["n_spitze"] == peak.sum()
    assert s["tagesfehler_p95"] > 0


def test_compare_weights_peak_hours() -> None:
    """Ein Challenger, der Spitzen glättet, verliert mit ``spike_weight``, sonst gewinnt er.

    @relation(SWR-MLT-054, scope=function)
    """
    from ml_train.config import PromotionRule

    ts = pd.date_range("2025-01-01", periods=24 * 60, freq="h", tz="UTC")
    rng = np.random.default_rng(0)
    actual = 100 + rng.normal(0, 10, len(ts))
    actual[::20] += 400
    base = pd.DataFrame(
        {
            "ts": ts,
            "issue_time": ts.floor("D") - pd.Timedelta(hours=16),
            "lead_day": 1,
            "target": "da_price_de_lu",
            "actual": actual,
        }
    )
    peak = np.zeros(len(ts), dtype=bool)
    peak[::20] = True
    # Champion: trifft Spitzen zu einem Viertel, im Normalbereich deutlich daneben
    champ = base.assign(q50=np.where(peak, actual - 300, actual + 25))
    # Challenger: im Normalbereich genau, Spitzen ganz geglättet
    chall = base.assign(q50=np.where(peak, actual - 400, actual))
    for d in (champ, chall):
        d["q10"], d["q90"] = d["q50"] - 1, d["q50"] + 1
    assert compare(champ, chall, PromotionRule()).promote
    assert not compare(champ, chall, PromotionRule(spike_weight=0.5)).promote


def test_merit_order_mix_centers_halfway(snap, cfg_v2) -> None:  # type: ignore[no-untyped-def]
    """@relation(SWR-MLT-035, scope=function)"""
    from ml_train.models import MO_MIX

    cfg_v2.lgbm.n_estimators = 10
    v = cfg_v2.variant("frei_gk_skaliert").model_copy(
        update={"name": "frei_gk_momisch", "merit_order": "misch"}
    )
    fb = FeatureBuilder(snap, cfg_v2)
    frame = fb.build([date(2022, 7, 1) + pd.Timedelta(days=i) for i in range(0, 420, 4)])
    m = TwoStageModel(cfg_v2, v).fit(frame)
    price = m.stage2["da_price_de_lu"]
    assert price.center == MO_MIX and MO_MIX not in m.features()
    test = fb.build([date(2023, 9, 1)])
    s1 = {c: q.predict(test.X)["q50"].to_numpy() for c, q in m.stage1.items()}
    X = m._with_stage1(test.X, s1)
    ref = X[cfg_v2.stage2[0].center].to_numpy()
    assert X[MO_MIX].to_numpy() == pytest.approx(0.5 * (X["mo_preis"].to_numpy() + ref))
    # Prognose = Mischbezug + Baumausgabe x Niveau
    raw = np.sort(
        np.column_stack([b.predict(X[price.features]) for b in price.boosters.values()]), axis=1
    )[:, 1]
    expected = X[MO_MIX].to_numpy() + raw * X["gk_niveau"].to_numpy()
    assert m.predict(test)["da_price_de_lu"]["q50"].to_numpy() == pytest.approx(expected, rel=1e-6)


def _level_preds(days: int, bias: float, gk: list[float] | None = None) -> pd.DataFrame:
    """Synthetische Preisprognosen: täglich eine Ausgabe 12 UTC, Vorlauf 1 bis 3 Tage."""
    from ml_train.config import LevelCorrection  # noqa: F401  (Import prüft das Modell)

    rows = []
    for i in range(days):
        issue = pd.Timestamp("2026-01-01 12:00", tz="UTC") + pd.Timedelta(days=i)
        g = gk[i] if gk else 100.0
        for lead in (1, 2, 3):
            for h in range(24):
                ts = issue.normalize() + pd.Timedelta(days=lead, hours=h)
                rows.append(
                    {
                        "issue_time": issue,
                        "ts": ts,
                        "lead_day": lead,
                        "q10": g + bias - 10,
                        "q50": g + bias,
                        "q90": g + bias + 10,
                        "actual": 100.0,
                        "method": "v",
                        "target": "da_price_de_lu",
                        "fold": 0,
                        "gk_niveau": g,
                    }
                )
    return pd.DataFrame(rows)


def test_level_correction_removes_constant_bias() -> None:
    """@relation(SWR-MLT-086, scope=function)"""
    from ml_train.backtest import level_corrected, level_corrections
    from ml_train.config import LevelCorrection

    lc = LevelCorrection(window_days=14, min_days=7, share=0.75, gk_exponent=0.5)
    p = _level_preds(30, bias=40.0)
    k = level_corrections(p, "v", lc)
    # erst ab genug Vortagen mit Vorlauf 2 (Ausgabe i sieht Liefertage bis i-1)
    assert len(k) > 0 and k.index.min() > p["issue_time"].min()
    assert np.allclose(k.to_numpy(), 30.0)
    out = level_corrected(p, "v", lc)
    assert set(out["method"]) == {"v_niveau"}
    assert len(out) == len(p)
    late = out[out["issue_time"] == p["issue_time"].max()]
    assert np.allclose(late["q50"], 110.0) and np.allclose(late["q90"] - late["q10"], 20.0)
    early = out[out["issue_time"] == p["issue_time"].min()]
    assert np.allclose(early["q50"], 140.0)  # ohne Vortage unverändert


def test_level_correction_counts_only_level_the_model_has_not_caught_up() -> None:
    """Fällt ``gk_niveau`` und das Modell zieht nach, darf die Korrektur nicht doppelt abziehen.

    @relation(SWR-MLT-086, scope=function)
    """
    from ml_train.backtest import level_corrections
    from ml_train.config import LevelCorrection

    # Modell folgt gk_niveau voll (P50 = gk); Ist 100. Erst gk 150, ab Tag 26 gk 100.
    gk = [150.0] * 26 + [100.0] * 4
    p = _level_preds(30, bias=0.0, gk=gk)
    p["q50"] = p["gk_niveau"]
    lc1 = LevelCorrection(share=1.0, gk_exponent=1.0)
    lc0 = LevelCorrection(share=1.0, gk_exponent=0.0)
    last = p["issue_time"].max()
    assert abs(level_corrections(p, "v", lc1)[last]) < 1e-9
    assert level_corrections(p, "v", lc0)[last] > 40  # einfache Korrektur zöge 50 ab


def test_level_correction_needs_grenzkosten() -> None:
    """@relation(SWR-MLT-086, scope=function)"""
    from ml_train.config import Variant

    with pytest.raises(ValueError, match="grenzkosten"):
        Variant(name="x", groups=["calendar"], level_correction={})


def test_backtest_keeps_gk_niveau_for_level_correction(snap, cfg_v2) -> None:  # type: ignore[no-untyped-def]
    """Der Champion trägt ``level_correction``; der Backtest übernimmt dafür ``gk_niveau``.

    @relation(SWR-MLT-086, scope=function)
    """
    from ml_train.backtest import _long

    champ = "wetter_frei_gk_skaliert_gefs_momisch_gewichtet"
    assert cfg_v2.variant(champ).level_correction is not None
    frame = FeatureBuilder(snap, cfg_v2).build([date(2023, 9, 1)])
    q = pd.DataFrame({"q50": np.ones(len(frame))})
    out = _long("v", {"da_price_de_lu": q}, frame, 0, ("gk_niveau",))[0]
    assert np.allclose(out["gk_niveau"], frame.X["gk_niveau"])
    assert "gk_niveau" not in _long("v", {"da_price_de_lu": q}, frame, 0)[0]
