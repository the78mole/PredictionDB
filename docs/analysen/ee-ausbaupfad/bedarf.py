"""Wasserstoff- und CO2-Bedarf für die Eigenversorgung (Ergänzung zu auswertung.py).

Rechnet aus den Werten in job.yaml (inputs.manual.h2_bedarf_twh, reversible_festoxid) und der
Stöchiometrie, wie viel Wasserstoff und CO2 die Stufen der Eigenversorgung brauchen und wie viel
CO2 das Biogas liefert. Schreibt tabellen/wasserstoff_stufen.csv und tabellen/co2_bilanz.csv und
trägt den Lauf in tabellen/lauf.json nach.

Aufruf aus dem Wurzelverzeichnis des Repositories (nach auswertung.py):
    uv run --no-project --with pandas --with pyyaml \
        python docs/analysen/ee-ausbaupfad/bedarf.py
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml  # type: ignore[import-untyped,unused-ignore]

HIER = Path(__file__).resolve().parent
JOB: dict[str, Any] = yaml.safe_load((HIER / "job.yaml").read_text())
MAN = JOB["inputs"]["manual"]

H2_KWH_KG = 33.33  # Heizwert Wasserstoff
CH4_KWH_KG = 13.9  # Heizwert Methan
M_H2, M_CO2, M_CH4, M_CH2 = 2.016, 44.01, 16.04, 14.03  # g/mol
# Methanol: CO2 + 3 H2 -> CH3OH + H2O, also 44,01 / (3 x 2,016) t CO2 je t H2
CO2_JE_H2_METHANOL = M_CO2 / (3 * M_H2)
# Kerosin (Fischer-Tropsch, -CH2-): CO2 + 3 H2 -> -CH2- + 2 H2O, je t Kraftstoff 44,01/14,03 t CO2
CO2_JE_T_KEROSIN = M_CO2 / M_CH2
KEROSIN_MT = 10.0  # en2x/AGEB: Jet A1 Q1-Q3 2023 7,1 Mt, aufs Jahr rund 10 Mt
H2_KEROSIN_TWH = 175.0  # Teil von kraftstoffe (210), rund 65 % Wirkungsgrad H2 -> Kerosin
H2_SCHIFF_TWH = 35.0  # Rest von kraftstoffe, als Methanol gerechnet
BIOGAS_STROM_GW = 3.0  # 73 % der Biomasse 2025 (lauf.json: biomethan_zufluss_gw_2025)
ETA_BHKW = 0.40


def main() -> None:
    b = MAN["h2_bedarf_twh"]
    g, k, c = float(b["grundstoffe"]), float(b["kraftstoffe"]), float(b["chemie_rohstoffe"])
    # 50 % Import: Ammoniak (14), Methanol (Teil von grundstoffe, 5), Schiff, Chemie über Methanol
    import_50 = 0.5 * (14 + 5 + H2_SCHIFF_TWH + c)
    stufen = pd.DataFrame([
        {"stufe": "grundstoffe", "inhalt": "Ammoniak 14, Methanol und Sonstiges 10, Stahl 30",
         "h2_twh": g},
        {"stufe": "plus_kraftstoffe", "inhalt": "zusätzlich Kerosin 175, Schiffskraftstoffe 35",
         "h2_twh": g + k},
        {"stufe": "import_50", "inhalt": "alles, aber 50 % von Ammoniak und Methanol importiert",
         "h2_twh": round(g + k + c - import_50, 0)},
        {"stufe": "alles", "inhalt": "zusätzlich Chemie-Rohstoffe über Methanol",
         "h2_twh": g + k + c},
    ])  # fmt: skip
    stufen.to_csv(HIER / "tabellen" / "wasserstoff_stufen.csv", index=False)

    # CO2 aus Biogas: Methan im Biogas (als Gas) und CO2 im gleichen Molverhältnis wie job.yaml
    gas_twh = BIOGAS_STROM_GW / ETA_BHKW * 8.76
    ch4_mt = gas_twh * 1e9 / CH4_KWH_KG / 1e9
    co2_biogas = ch4_mt / M_CH4 * float(MAN["reversible_festoxid"]["co2_je_ch4"]) * M_CO2
    h2_mt = {
        "chemie": c * 1e9 / H2_KWH_KG / 1e9,
        "schiff": H2_SCHIFF_TWH * 1e9 / H2_KWH_KG / 1e9,
    }
    bedarf = {
        "kerosin": KEROSIN_MT * CO2_JE_T_KEROSIN,
        "chemie_methanol": h2_mt["chemie"] * CO2_JE_H2_METHANOL,
        "schiff_methanol": h2_mt["schiff"] * CO2_JE_H2_METHANOL,
    }
    zeilen = [
        {"posten": "biogas_gas_twh", "wert": round(gas_twh, 1)},
        {"posten": "co2_aus_biogas_mt", "wert": round(co2_biogas, 1)},
        {"posten": "co2_bedarf_kerosin_mt", "wert": round(bedarf["kerosin"], 1)},
        {"posten": "co2_bedarf_chemie_mt", "wert": round(bedarf["chemie_methanol"], 1)},
        {"posten": "co2_bedarf_schiff_mt", "wert": round(bedarf["schiff_methanol"], 1)},
        {"posten": "co2_bedarf_alles_mt", "wert": round(sum(bedarf.values()), 1)},
        {"posten": "co2_bedarf_import_50_mt", "wert": round(
            bedarf["kerosin"] + 0.5 * (bedarf["chemie_methanol"] + bedarf["schiff_methanol"]), 1)},
        {"posten": "deckung_kerosin_anteil", "wert": round(co2_biogas / bedarf["kerosin"], 2)},
        {"posten": "deckung_import_50_anteil", "wert": round(co2_biogas / (
            bedarf["kerosin"] + 0.5 * (bedarf["chemie_methanol"] + bedarf["schiff_methanol"])), 2)},
    ]  # fmt: skip
    d = pd.DataFrame(zeilen)
    d.to_csv(HIER / "tabellen" / "co2_bilanz.csv", index=False)
    print(stufen.to_string())
    print(d.to_string())

    lauf_pfad = HIER / "tabellen" / "lauf.json"
    lauf = json.loads(lauf_pfad.read_text())
    lauf["bedarf_py"] = {
        "beendet": datetime.now(UTC).isoformat(timespec="seconds"),
        "tabellen": ["wasserstoff_stufen", "co2_bilanz"],
        "konstanten": {
            "h2_kwh_kg": H2_KWH_KG,
            "ch4_kwh_kg": CH4_KWH_KG,
            "co2_je_t_kerosin": round(CO2_JE_T_KEROSIN, 3),
            "co2_je_t_h2_methanol": round(CO2_JE_H2_METHANOL, 3),
            "kerosin_mt": KEROSIN_MT,
        },
    }
    lauf_pfad.write_text(json.dumps(lauf, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
