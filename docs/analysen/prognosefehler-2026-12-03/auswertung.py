"""Prognosefehler 03.12.2026: Warum lag die Champion-Prognose so weit unter dem Day-Ahead-Preis?

Aufruf (aus der Repo-Wurzel)::

    uv run --no-project --with pandas --with matplotlib --with httpx --with pyyaml \\
        python docs/analysen/prognosefehler-2026-12-03/auswertung.py --cache /tmp/prognosefehler

Liest den Auftrag aus ``job.yaml``, holt die freien Reihen und die eigenen Pages-Prognosen über
``daten.py`` (Cache) und schreibt ``tabellen/`` und ``grafiken/``.
"""

from __future__ import annotations

import argparse
import hashlib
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
from daten import (
    TZ,
    ec_erzeugung,
    ec_handel,
    ec_preis,
    ec_uenb_prognose,
    pages_json,
    pages_ziel,
    smard_reihe,
)

ORDNER = Path(__file__).resolve().parent
TAB = ORDNER / "tabellen"
GRA = ORDNER / "grafiken"
GAS_REGIME_AB = "2026-10-28"
KLASSE_GW = 5.0
HOCH_GW = 55.0


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tag(s: pd.Series | pd.DataFrame, datum: str) -> Any:
    if len(s) == 0:
        return s
    d = pd.Timestamp(datum).date()
    return s[s.index.date == d]


def mae(a: pd.Series, b: pd.Series) -> float:
    return float((a - b).abs().mean())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument(
        "--ist-teilweise",
        action="store_true",
        help="nur zum Testen: Ist-Werte des Liefertags dürfen unvollständig sein",
    )
    args = ap.parse_args()
    cache: Path = args.cache
    cache.mkdir(parents=True, exist_ok=True)
    gestartet = datetime.now(UTC)
    TAB.mkdir(exist_ok=True)
    GRA.mkdir(exist_ok=True)

    job_datei = ORDNER / "job.yaml"
    job = yaml.safe_load(job_datei.read_text())
    inp = job["inputs"]
    lt = str(inp["liefertag"])
    lt_ts = pd.Timestamp(lt, tz=TZ)
    vortag = (lt_ts - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    utc_von = lt_ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%MZ")
    utc_bis = (lt_ts + pd.Timedelta(days=1)).tz_convert("UTC").strftime("%Y-%m-%dT%H:%MZ")

    # ---- SMARD --------------------------------------------------------------------------
    sm = inp["smard"]
    hist_ab = str(sm["historie_ab"])
    sonst_ab = str(sm["sonst_ab"])
    reihen: dict[str, pd.Series] = {}
    for name, code in sm["reihen"].items():
        fid, region = str(code).split("/")
        von = hist_ab if name in ("preis", "residuallast_prognose") else sonst_ab
        reihen[name] = smard_reihe(int(fid), region, von, lt, cache)
    h = pd.DataFrame(reihen).sort_index()
    h = h[~h.index.duplicated()]
    kurz = h[h.index >= pd.Timestamp(sonst_ab, tz=TZ)]

    # ---- ÜNB-Prognose für den Liefertag (Energy-Charts) ---------------------------------
    uenb = pd.DataFrame(
        {
            t: ec_uenb_prognose(t, utc_von, utc_bis, cache)
            for t in inp["energy_charts"]["uenb_prognose_liefertag"]
        }
    )
    uenb = tag(uenb, lt)
    pv_uenb = tag(h.pv_prognose, lt)
    annahmen: list[str] = []

    # ---- eigene Prognosen ---------------------------------------------------------------
    pr = inp["prognose"]
    d2 = pages_json(str(pr["datei_d2"]), cache)
    d3 = pages_json(str(pr["datei_d3"]), cache)
    # Ausgabe am Vortag: Preis dort schon das Auktionsergebnis, Wind und Last noch Prognose
    d1 = pages_json(str(pr["datei_d1"]), cache)

    def modell(d: dict[str, Any]) -> pd.DataFrame:
        preis = tag(pages_ziel(d, "da_price_de_lu"), lt)
        df = pd.DataFrame(
            {
                "p10": preis.p10,
                "p50": preis.p50,
                "p90": preis.p90,
                "last": tag(pages_ziel(d, "load_actual"), lt).p50,
                "wind_on": tag(pages_ziel(d, "gen_wind_onshore"), lt).p50,
                "wind_off": tag(pages_ziel(d, "gen_wind_offshore"), lt).p50,
                "pv": tag(pages_ziel(d, "gen_solar"), lt).p50.clip(lower=0),
            }
        )
        return df

    m2 = modell(d2)
    m3 = modell(d3)
    m1 = modell(d1)

    if pv_uenb.notna().sum() < 20:
        pv_uenb = m2.pv
        annahmen.append(
            "PV-Prognose der ÜNB für den Liefertag fehlte beim Lauf; ersatzweise PV des Modells "
            "(im Dezember tagsüber 1-9 GW, Tagesmittel unter 2 GW)"
        )

    ist = tag(h.preis, lt)
    # 15-Minuten-Ergebnis von Energy-Charts als Gegenprobe und für die Spitze
    ec_de, _ = ec_preis("DE-LU", utc_von, utc_bis, cache)
    ec_roh = json.loads((cache / "ec" / f"preis_DE-LU_{utc_von}_{utc_bis}.json").read_text())
    viertel_max = float(np.nanmax(np.array(ec_roh["price"], dtype=float)))

    st = pd.DataFrame(
        {
            "ist": ist,
            "p50_d2": m2.p50,
            "p10_d2": m2.p10,
            "p90_d2": m2.p90,
            "p50_d3": m3.p50,
            "last_uenb": uenb["load"],
            "wind_uenb": uenb.wind_onshore + uenb.wind_offshore,
            "pv_uenb": pv_uenb,
            "last_modell": m2["last"],
            "wind_modell": m2.wind_on + m2.wind_off,
            "pv_modell": m2.pv,
        }
    )
    # Tageskennzahlen nur bei voller Stundenabdeckung (sonst wäre das Mittel ein Teilmittel)
    soll = int((lt_ts + pd.Timedelta(days=1) - lt_ts) / pd.Timedelta(hours=1))
    pflicht = ["ist", "p50_d2", "p10_d2", "p90_d2", "p50_d3", "last_uenb", "wind_uenb", "pv_uenb"]
    luecken = {c: soll - int(st[c].notna().sum()) for c in pflicht}
    if len(st) != soll or any(luecken.values()):
        raise RuntimeError(f"Liefertag unvollständig ({len(st)} von {soll} Stunden): {luecken}")
    st["residual_uenb"] = st.last_uenb - st.wind_uenb - st.pv_uenb
    # gleiche Last (ÜNB), nur Wind und PV des Modells: was das Modell an Residuallast „sah“
    st["residual_modellwind"] = st.last_uenb - st.wind_modell - st.pv_modell
    st["fehler_d2"] = st.p50_d2 - st.ist
    st.index.name = "zeit"
    aus = st.copy()
    for c in aus.columns:
        if c.startswith(("last", "wind", "pv", "residual")):
            aus[c] = aus[c] / 1000
    aus.round(2).to_csv(TAB / "stunden_03_12.csv")

    # ---- Eingänge Tagesmittel -----------------------------------------------------------
    # Ist-Last (SMARD 410, Ziel des Lastmodells) liegt systematisch über der ÜNB-Lastprognose
    vgl = kurz[["last", "last_prognose"]].dropna()
    vgl = vgl[vgl.index >= lt_ts - pd.Timedelta(days=30)]
    last_versatz = float((vgl["last"] - vgl.last_prognose).mean()) / 1000
    ein = pd.DataFrame(
        [
            ["Last", st.last_uenb.mean(), st.last_modell.mean(), m1["last"].mean()],
            ["Wind onshore", uenb.wind_onshore.mean(), m2.wind_on.mean(), m1.wind_on.mean()],
            ["Wind offshore", uenb.wind_offshore.mean(), m2.wind_off.mean(), m1.wind_off.mean()],
            [
                "Wind gesamt",
                st.wind_uenb.mean(),
                st.wind_modell.mean(),
                (m1.wind_on + m1.wind_off).mean(),
            ],
            ["PV", st.pv_uenb.mean(), st.pv_modell.mean(), m1.pv.mean()],
            [
                "Residuallast (Last ÜNB)",
                st.residual_uenb.mean(),
                st.residual_modellwind.mean(),
                (st.last_uenb - m1.wind_on - m1.wind_off - m1.pv).mean(),
            ],
            [
                "Wind 13-17 Uhr",
                st.wind_uenb.between_time("13:00", "16:59").mean(),
                st.wind_modell.between_time("13:00", "16:59").mean(),
                (m1.wind_on + m1.wind_off).between_time("13:00", "16:59").mean(),
            ],
        ],
        columns=["groesse", "uenb_prognose_gw", "modell_d2_gw", "modell_d1_gw"],
    )
    ein[["uenb_prognose_gw", "modell_d2_gw", "modell_d1_gw"]] /= 1000
    ein["differenz_gw"] = ein.modell_d2_gw - ein.uenb_prognose_gw
    ein.round(2).to_csv(TAB / "eingaenge.csv", index=False)

    # ---- Nachtrag: Ist-Werte des Liefertags (SMARD) -------------------------------------
    st["wind_ist"] = tag(h.wind_onshore + h.wind_offshore, lt)
    st["pv_ist"] = tag(h.pv, lt)
    st["last_ist"] = tag(h["last"], lt)
    st["residual_ist"] = tag(h.residuallast, lt)
    st["wind_modell_d1"] = m1.wind_on + m1.wind_off
    st["residual_modell"] = st.last_modell - st.wind_modell - st.pv_modell
    ist_luecken = {
        c: soll - int(st[c].notna().sum())
        for c in ["wind_ist", "pv_ist", "last_ist", "residual_ist"]
    }
    if any(ist_luecken.values()) and not args.ist_teilweise:
        raise RuntimeError(f"Ist-Werte des Liefertags unvollständig: {ist_luecken}")

    def nm(a: pd.Series, b: pd.Series) -> float:
        return float((a - b).abs().mean()) / 1000

    nachm = ("13:00", "16:59")
    iv_zeilen: list[list[Any]] = [
        ["Wind gesamt", st.wind_ist, st.wind_uenb, st.wind_modell, st.wind_modell_d1],
        [
            "Wind 13-17 Uhr",
            st.wind_ist.between_time(*nachm),
            st.wind_uenb.between_time(*nachm),
            st.wind_modell.between_time(*nachm),
            st.wind_modell_d1.between_time(*nachm),
        ],
        ["PV", st.pv_ist, st.pv_uenb, st.pv_modell, m1.pv],
        ["Last", st.last_ist, st.last_uenb, st.last_modell, m1["last"]],
        [
            "Residuallast",
            st.residual_ist,
            st.residual_uenb,
            st.residual_modell,
            m1["last"] - st.wind_modell_d1 - m1.pv,
        ],
    ]
    ist_vgl = pd.DataFrame(
        [
            {
                "groesse": name,
                "ist_gw": ist_s.mean() / 1000,
                "uenb_prognose_gw": u.mean() / 1000,
                "modell_d2_gw": md2.mean() / 1000,
                "modell_d1_gw": md1.mean() / 1000,
                "mae_uenb_gw": nm(u, ist_s),
                "mae_modell_d2_gw": nm(md2, ist_s),
                "mae_modell_d1_gw": nm(md1, ist_s),
            }
            for name, ist_s, u, md2, md1 in iv_zeilen
        ]
    )
    ist_vgl.round(2).to_csv(TAB / "ist_vergleich.csv", index=False)

    # ---- Nachtrag: Deckung der Residuallast (Energy-Charts) ----------------------------
    vt_ts = pd.Timestamp(vortag, tz=TZ)
    dv = vt_ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%MZ")
    erz = ec_erzeugung("de", dv, utc_bis, cache)
    # ohne Anteile und ohne Handelssaldo (der steht getrennt aus /cbet, sonst doppelt gezählt)
    weg = ("share", "cross border")
    erz = erz[[c for c in erz.columns if not any(w in c.lower() for w in weg)]] / 1000
    handel = ec_handel("de", dv, utc_bis, cache)
    erz_lt = tag(erz, lt)

    def luecken_je_reihe(df: pd.DataFrame) -> dict[str, int]:
        # Reihen ohne jeden Wert am Liefertag gibt es nicht (z. B. Träger ohne Erzeugung)
        gefuellt = [c for c in df.columns if df[c].notna().any()]
        return {c: soll - int(df[c].notna().sum()) for c in gefuellt if df[c].notna().sum() < soll}

    erz_fehlt = luecken_je_reihe(erz_lt) | luecken_je_reihe(tag(handel, lt))
    if len(erz_lt) != soll:
        erz_fehlt["stunden"] = soll - len(erz_lt)
    erz_luecken = sum(erz_fehlt.values())
    if erz_fehlt and not args.ist_teilweise:
        raise RuntimeError(f"Energy-Charts-Erzeugung/Handel unvollständig: {erz_fehlt}")
    deck = pd.concat(
        [
            pd.DataFrame(
                {
                    "quelle": "erzeugung",
                    "vortag_gw": tag(erz, vortag).mean(),
                    "liefertag_gw": erz_lt.mean(),
                }
            ),
            pd.DataFrame(
                {
                    "quelle": "handel",
                    "vortag_gw": tag(handel, vortag).mean(),
                    "liefertag_gw": tag(handel, lt).mean(),
                }
            ),
        ]
    )
    deck["differenz_gw"] = deck.liefertag_gw - deck.vortag_gw
    deck.index.name = "kategorie"
    deck.round(2).to_csv(TAB / "deckung.csv")
    handel_lt = tag(handel, lt)

    # ---- Trefferbilanz D+2 seit Beginn der Pages-Prognose -------------------------------
    index = pages_json(str(pr["verlauf"]), cache, neu=True)
    tb_zeilen = []
    for e in index["days"]:
        d = pages_json(str(e["file"]), cache)
        ausgabe = pd.Timestamp(str(e["day"]))
        ziel = (ausgabe + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
        p = tag(pages_ziel(d, "da_price_de_lu"), ziel)
        if p.empty:
            continue
        won = tag(pages_ziel(d, "gen_wind_onshore"), ziel)
        woff = tag(pages_ziel(d, "gen_wind_offshore"), ziel)
        wind_m = (won.p50 + woff.p50).mean() / 1000 if not won.empty else np.nan
        i = tag(h, ziel)
        tb_zeilen.append(
            {
                "ausgabe": e["day"],
                "liefertag": ziel,
                "preis_p50": p.p50.mean(),
                "preis_ist": i.preis.mean() if len(i) else np.nan,
                "wind_modell_gw": wind_m,
                "wind_uenb_prognose_gw": (i.wind_onshore_prognose + i.wind_offshore_prognose).mean()
                / 1000,
                "wind_ist_gw": (i.wind_onshore + i.wind_offshore).mean() / 1000,
                "residuallast_uenb_gw": i.residuallast_prognose.mean() / 1000,
            }
        )
    tb = pd.DataFrame(tb_zeilen)
    lt_zeile = tb.liefertag == lt
    tb.loc[lt_zeile, "wind_uenb_prognose_gw"] = st.wind_uenb.mean() / 1000
    tb.loc[lt_zeile, "residuallast_uenb_gw"] = st.residual_uenb.mean() / 1000
    tb["preisfehler"] = tb.preis_p50 - tb.preis_ist
    tb["windfehler_gw"] = tb.wind_modell_gw - tb.wind_ist_gw.fillna(tb.wind_uenb_prognose_gw)
    tb.round(2).to_csv(TAB / "trefferbilanz_d2.csv", index=False)
    frueher = tb[(tb.liefertag < lt) & tb.preis_ist.notna()]

    # ---- Preis je Residuallast (Gasregime) ----------------------------------------------
    reg = h[(h.index >= pd.Timestamp(GAS_REGIME_AB, tz=TZ)) & (h.index < lt_ts)]
    reg = reg[["preis", "residuallast_prognose"]].dropna()
    kl = (np.floor(reg.residuallast_prognose / 1000 / KLASSE_GW) * KLASSE_GW).astype(int)
    kurve = reg.groupby(kl).preis.describe(percentiles=[0.25, 0.5, 0.75])
    kurve = kurve[["count", "25%", "50%", "75%", "max"]]
    kurve.columns = ["stunden", "p25", "median", "p75", "max"]
    kurve.index.name = "residuallast_ab_gw"
    kl_lt = (np.floor(st.residual_uenb / 1000 / KLASSE_GW) * KLASSE_GW).astype(int)
    kurve = kurve.join(
        st.groupby(kl_lt)
        .ist.agg(["count", "median"])
        .rename(columns={"count": "stunden_03_12", "median": "median_03_12"}),
        how="outer",
    )
    kurve.round(1).to_csv(TAB / "preis_je_residuallast.csv")

    # Stunden mit sehr hoher Residuallast seit 2021
    hj = h[["preis", "residuallast_prognose"]].dropna()
    hj = hj[hj.index < lt_ts]
    hoch = hj[hj.residuallast_prognose >= HOCH_GW * 1000]
    jahre = pd.DataFrame(
        {
            "stunden_gesamt": hj.groupby(hj.index.year).size(),
            "stunden_ab_55gw": hoch.groupby(hoch.index.year).size(),
            "median_preis_ab_55gw": hoch.groupby(hoch.index.year).preis.median(),
            "max_residuallast_gw": hj.groupby(hj.index.year).residuallast_prognose.max() / 1000,
        }
    ).fillna({"stunden_ab_55gw": 0})
    jahre.index.name = "jahr"
    jahre.round(1).to_csv(TAB / "hohe_residuallast_jahre.csv")
    stunden_lt_hoch = int((st.residual_uenb >= HOCH_GW * 1000).sum())

    # ---- kontrafaktisch: Ist-Kurve mit ÜNB-Wind gegen Modellwind ------------------------
    mitte = kurve["median"].dropna()
    mitte = mitte[kurve.stunden.reindex(mitte.index).fillna(0) >= 10]
    x = (mitte.index.to_numpy(float) + KLASSE_GW / 2) * 1000
    y = mitte.to_numpy(float)
    st["kurve_uenb"] = np.interp(st.residual_uenb, x, y)
    st["kurve_modellwind"] = np.interp(st.residual_modellwind, x, y)
    kf = pd.DataFrame(
        [
            ["Ist (Day-Ahead)", st.ist.mean()],
            ["Champion D+2 (P50)", st.p50_d2.mean()],
            ["Kurve seit 28.10., Residuallast mit Modellwind", st.kurve_modellwind.mean()],
            ["Kurve seit 28.10., Residuallast mit ÜNB-Wind", st.kurve_uenb.mean()],
        ],
        columns=["variante", "tagesmittel_eur_mwh"],
    )
    kf.round(1).to_csv(TAB / "kontrafaktisch.csv", index=False)
    kurve_max_gw = float(x.max() / 1000)

    # ---- Nachbarn -----------------------------------------------------------------------
    ec = inp["energy_charts"]
    pz = ec["preise_zeitraum"]
    nv = pd.Timestamp(str(pz["von"]), tz=TZ).tz_convert("UTC").strftime("%Y-%m-%dT%H:%MZ")
    nb = (
        (pd.Timestamp(str(pz["bis"]), tz=TZ) + pd.Timedelta(days=1))
        .tz_convert("UTC")
        .strftime("%Y-%m-%dT%H:%MZ")
    )
    zonen = ["DE-LU", *ec["preise_nachbarn"]]
    np_zeilen = []
    abdeckung_nachbarn: dict[str, Any] = {}
    for z in zonen:
        s, _ = ec_preis(z, nv, nb, cache)
        abdeckung_nachbarn[z] = {
            "von": str(s.dropna().index.min()),
            "bis": str(s.dropna().index.max()),
            "stunden": int(s.notna().sum()),
        }
        tm = s.groupby(s.index.date).mean()
        zeile: dict[str, Any] = {"zone": z}
        for dd, v in tm.items():
            zeile[str(dd)] = v
        zeile["max_03_12"] = tag(s, lt).max()
        np_zeilen.append(zeile)
    nachbarn = pd.DataFrame(np_zeilen).set_index("zone")
    nachbarn["abstand_de_03_12"] = nachbarn[lt] - nachbarn.loc["DE-LU", lt]
    nachbarn["anstieg_02_03"] = nachbarn[lt] - nachbarn[vortag]
    nachbarn.round(1).to_csv(TAB / "nachbarpreise.csv")

    # ---- Nachrichten (von Hand übernommen, Quelle je Wert) ------------------------------
    nachr = pd.read_csv(ORDNER / "manuell" / "nachrichten.csv")
    if nachr[["wert", "quelle", "url"]].isna().any().any():
        raise RuntimeError("manuell/nachrichten.csv: Wert ohne Quelle")
    nachr.to_csv(TAB / "nachrichten.csv", index=False)

    # ---- Zusammenfassung ----------------------------------------------------------------
    zus = {
        "ist_tagesmittel": ist.mean(),
        "ist_max_stunde": ist.max(),
        "ist_max_viertelstunde": viertel_max,
        "ist_vortag": tag(h.preis, vortag).mean(),
        "d2_p50_tagesmittel": st.p50_d2.mean(),
        "d2_p90_tagesmittel": st.p90_d2.mean(),
        "d2_max_stunde": st.p50_d2.max(),
        "d2_mae": mae(st.p50_d2, st.ist),
        "d2_bias": float(st.fehler_d2.mean()),
        "d2_stunden_ueber_p90": int((st.ist > st.p90_d2).sum()),
        "d3_p50_tagesmittel": st.p50_d3.mean(),
        "d3_mae": mae(st.p50_d3, st.ist),
        "wind_uenb_gw": st.wind_uenb.mean() / 1000,
        "wind_modell_gw": st.wind_modell.mean() / 1000,
        "residual_uenb_gw": st.residual_uenb.mean() / 1000,
        "residual_uenb_max_gw": st.residual_uenb.max() / 1000,
        "residual_modellwind_gw": st.residual_modellwind.mean() / 1000,
        "wind_ist_gw": st.wind_ist.mean() / 1000,
        "wind_ist_13_17_gw": st.wind_ist.between_time(*nachm).mean() / 1000,
        "last_ist_gw": st.last_ist.mean() / 1000,
        "residual_ist_gw": st.residual_ist.mean() / 1000,
        "residual_ist_max_gw": st.residual_ist.max() / 1000,
        "gas_ist_gw": float(erz_lt["Fossil gas"].mean()),
        "gas_ist_max_gw": float(erz_lt["Fossil gas"].max()),
        "import_ist_gw": float(handel_lt["sum"].mean()),
        "import_ist_max_gw": float(handel_lt["sum"].max()),
        "stunden_03_12_ab_55gw": stunden_lt_hoch,
        "kurve_modellwind": st.kurve_modellwind.mean(),
        "kurve_uenb": st.kurve_uenb.mean(),
        "kurve_max_klasse_gw": kurve_max_gw,
        "ist_last_minus_uenb_last_30t_gw": last_versatz,
        "d2_frueher_mae_tagesmittel": mae(frueher.preis_p50, frueher.preis_ist),
        "d2_frueher_bias_tagesmittel": float(frueher.preisfehler.mean()),
        "d2_frueher_tage": len(frueher),
    }
    pd.Series(zus).round(2).to_csv(TAB / "zusammenfassung.csv", header=["wert"])

    # ---- Grafiken -----------------------------------------------------------------------
    plt.rcParams.update({"font.size": 9})
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 7), sharex=True, height_ratios=[3, 2])
    xs = st.index.tz_localize(None)
    a1.fill_between(
        xs,
        st.p10_d2,
        st.p90_d2,
        step="mid",
        color="#9db4d6",
        alpha=0.5,
        label="Champion D+2, P10-P90",
    )
    a1.step(xs, st.p50_d2, where="mid", color="#2c5d9e", label="Champion D+2, P50 (Ausgabe 01.12.)")
    a1.step(xs, st.p50_d3, where="mid", color="#2c5d9e", ls=":", label="Champion D+3 (30.11.)")
    a1.step(
        xs,
        st.kurve_uenb,
        where="mid",
        color="#7a7a7a",
        ls="--",
        label="Ist-Kurve seit 28.10. mit ÜNB-Wind",
    )
    a1.step(xs, st.ist, where="mid", color="#c0392b", lw=2, label="Day-Ahead Ist")
    a1.set_ylabel("EUR/MWh")
    a1.legend(fontsize=7, loc="upper left")
    a1.set_title("Do 03.12.2026: Day-Ahead-Preis gegen Champion-Prognose")
    a2.step(xs, st.wind_modell / 1000, where="mid", color="#2c5d9e", label="Wind Modell D+2")
    a2.step(xs, st.wind_uenb / 1000, where="mid", color="#c0392b", label="Wind ÜNB-Prognose")
    a2r = a2.twinx()
    a2r.step(
        xs,
        st.residual_uenb / 1000,
        where="mid",
        color="#555",
        ls="--",
        label="Residuallast ÜNB (rechts)",
    )
    a2r.set_ylabel("Residuallast GW")
    a2.set_ylabel("Wind GW")
    h1, l1 = a2.get_legend_handles_labels()
    h2, l2 = a2r.get_legend_handles_labels()
    a2.legend(h1 + h2, l1 + l2, fontsize=7, loc="upper right")
    a2.xaxis.set_major_formatter(mdates.DateFormatter("%H"))
    a2.set_xlabel("Stunde (Ortszeit)")
    fig.tight_layout()
    fig.savefig(GRA / "stunden_03_12.png", dpi=130)
    plt.close(fig)

    fig, (b1, b2) = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    xt = pd.to_datetime(tb.liefertag)
    b1.plot(xt, tb.preis_ist, "o-", color="#c0392b", label="Ist")
    b1.plot(xt, tb.preis_p50, "s--", color="#2c5d9e", label="Champion D+2 (P50)")
    b1.set_ylabel("EUR/MWh, Tagesmittel")
    b1.legend(fontsize=8)
    b1.set_title("Trefferbilanz D+2 seit Start der Pages-Prognose")
    b2.plot(xt, tb.wind_ist_gw, "o-", color="#c0392b", label="Wind Ist")
    b2.plot(xt, tb.wind_uenb_prognose_gw, "^:", color="#e67e22", label="Wind ÜNB-Prognose")
    b2.plot(xt, tb.wind_modell_gw, "s--", color="#2c5d9e", label="Wind Modell D+2")
    b2.set_ylabel("GW, Tagesmittel")
    b2.legend(fontsize=8)
    b2.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))
    fig.tight_layout()
    fig.savefig(GRA / "trefferbilanz_d2.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.scatter(
        reg.residuallast_prognose / 1000,
        reg.preis,
        s=6,
        color="#9a9a9a",
        alpha=0.5,
        label=f"Stunden {GAS_REGIME_AB[8:10]}.{GAS_REGIME_AB[5:7]}. bis "
        f"{vortag[8:10]}.{vortag[5:7]}.",
    )
    ax.plot(x / 1000, y, "-", color="#555", label="Median je 5-GW-Klasse")
    ax.scatter(
        st.residual_uenb / 1000, st.ist, s=28, color="#c0392b", label="03.12., ÜNB-Residuallast"
    )
    ax.scatter(
        st.residual_modellwind / 1000,
        st.p50_d2,
        s=22,
        marker="s",
        color="#2c5d9e",
        label="03.12., Champion D+2 bei Modellwind",
    )
    ax.set_xlabel("Residuallast (ÜNB-Prognose, GW)")
    ax.set_ylabel("Day-Ahead EUR/MWh")
    ax.legend(fontsize=7)
    ax.set_title("Preis je Residuallast: der 03.12. liegt am Rand der Erfahrung")
    fig.tight_layout()
    fig.savefig(GRA / "preis_je_residuallast.png", dpi=130)
    plt.close(fig)

    fig, (c1, c2) = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
    c1.step(xs, st.wind_ist / 1000, where="mid", color="#111", lw=2, label="Wind Ist")
    c1.step(xs, st.wind_uenb / 1000, where="mid", color="#c0392b", label="ÜNB-Prognose")
    c1.step(xs, st.wind_modell / 1000, where="mid", color="#2c5d9e", label="Modell D+2 (01.12.)")
    c1.step(
        xs,
        st.wind_modell_d1 / 1000,
        where="mid",
        color="#2c5d9e",
        ls=":",
        label="Modell D+1 (02.12.)",
    )
    c1.set_ylabel("Wind on+offshore GW")
    c1.legend(fontsize=7)
    c1.set_title("Do 03.12.2026: Wind und Deckung der Last (Ist)")
    gruppen = {
        "Braunkohle": ["Fossil brown coal / lignite"],
        "Steinkohle": ["Fossil hard coal"],
        "Erdgas": ["Fossil gas", "Fossil coal-derived gas"],
        "Öl": ["Fossil oil"],
        "Biomasse, Wasser, Müll, Sonst.": [
            "Biomass",
            "Hydro Run-of-River",
            "Hydro water reservoir",
            "Waste",
            "Others",
            "Geothermal",
        ],
        "Pumpspeicher (netto)": ["Hydro pumped storage", "Hydro pumped storage consumption"],
        "Wind": ["Wind onshore", "Wind offshore"],
        "PV": ["Solar"],
    }
    farben = [
        "#6b4f3a",
        "#333333",
        "#e67e22",
        "#8e44ad",
        "#27ae60",
        "#2980b9",
        "#7fb3d5",
        "#f4d03f",
        "#bbbbbb",
    ]
    flaechen = {k: erz_lt[[c for c in v if c in erz_lt]].sum(axis=1) for k, v in gruppen.items()}
    flaechen["Import (Saldo)"] = handel_lt["sum"].reindex(erz_lt.index).clip(lower=0)
    xe = erz_lt.index.tz_localize(None)
    c2.stackplot(xe, *flaechen.values(), labels=list(flaechen), colors=farben, step="mid")
    c2.step(xe, erz_lt["Load"], where="mid", color="#c0392b", lw=1.5, label="Last")
    c2.set_ylabel("GW")
    c2.legend(fontsize=6, loc="lower right", ncol=3, framealpha=0.9)
    c2.xaxis.set_major_formatter(mdates.DateFormatter("%H"))
    c2.set_xlabel("Stunde (Ortszeit)")
    fig.tight_layout()
    fig.savefig(GRA / "ist_wind_deckung.png", dpi=130)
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
        "liefertag": lt,
        "zeitraum_smard_historie": [str(hj.index.min()), str(hj.index.max())],
        "zeitraum_smard_sonst": [str(kurz.index.min()), str(kurz.index.max())],
        "stunden_smard": len(h),
        "stunden_liefertag_ist": int(ist.notna().sum()),
        "stunden_uenb_prognose": int(uenb.notna().all(axis=1).sum()),
        "fehlende_preisstunden_historie": int(hj.preis.isna().sum()),
        "pages_ausgaben": [e["day"] for e in index["days"]],
        "modell": d2["model"]["version"],
        "modell_manifest": d2["model"].get("manifest_sha256"),
        "wetterlauf_d2": d2.get("weather_run"),
        "pages_sha256": {
            str(pr["datei_d2"]): sha(cache / "pages" / str(pr["datei_d2"])),
            str(pr["datei_d3"]): sha(cache / "pages" / str(pr["datei_d3"])),
            str(pr["datei_d1"]): sha(cache / "pages" / str(pr["datei_d1"])),
        },
        "gegenprobe_tagesmittel_energy_charts": float(tag(ec_de, lt).mean()),
        "zeitraum_nachbarn_angefragt": [nv, nb],
        "abdeckung_nachbarn": abdeckung_nachbarn,
        "zeitraum_gasregime": [str(reg.index.min()), str(reg.index.max())],
        "stunden_gasregime": len(reg),
        "stunden_liefertag_soll": soll,
        "ist_luecken_liefertag": ist_luecken,
        "erzeugung_luecken_liefertag": erz_luecken,
        "erzeugung_luecken_je_reihe": erz_fehlt,
        "stunden_handel_liefertag": int(handel_lt["sum"].notna().sum()),
        "nachrichten_sha256": sha(ORDNER / "manuell" / "nachrichten.csv"),
        "nachrichten_werte": len(nachr),
        "annahmen": [
            *annahmen,
            "Preiskurve und Kontrafaktik mit der ÜNB-Day-Ahead-Residuallast, weil der Preis am "
            "Vortag auf Prognosen entsteht; Ist-Werte nur im Nachtrag (ist_vergleich, deckung)",
            "Kontrafaktische Kurve: Median je 5-GW-Klasse seit 28.10., linear interpoliert, "
            "oberhalb der letzten Klasse mit mindestens 10 Stunden konstant",
        ],
    }
    (TAB / "lauf.json").write_text(json.dumps(lauf, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(zus, indent=1, ensure_ascii=False, default=float))
    print(ein.round(2).to_string())
    print(tb.round(1).to_string())
    print(kurve.round(0).to_string())
    print(jahre.round(1).to_string())
    print(kf.round(0).to_string())
    print(nachbarn.round(0).to_string())


if __name__ == "__main__":
    main()
