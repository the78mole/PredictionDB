"""Aktualität: STEO-Prognosereihen dürfen bis 400 Tage alt sein

Der EIA Short-Term Energy Outlook reicht immer bis zum Dezember des Folgejahres. Die Ausgabe
vom Monat m enthält deshalb nur die Vorläufe h00 bis h(24 - m): h14 kommt zuletzt mit der
Oktober-Ausgabe, h19 mit der Mai-Ausgabe, h23 nur mit der Januar-Ausgabe. Danach bekommen diese
Reihen bis zum nächsten Januar keine Werte, ohne dass etwas kaputt ist. Mit 75 Tagen meldete
„Reihe veraltet“ im Dezember 2026 zwölf solche Reihen (steo_brent_h14..h19,
steo_henry_hub_h14..h19). 400 Tage decken die längste Lücke (h23, ein Jahr) ab.

Revision ID: 0029_freshness_steo
Revises: 0028_source_train
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0029_freshness_steo"
down_revision: str | None = "0028_source_train"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_VIEW = """
    CREATE OR REPLACE VIEW energy.series_freshness AS
    SELECT src.code AS source, s.code, s.resolution, src.enabled, last.ts AS last_ts,
           CASE WHEN s.resolution <= interval '1 hour' THEN interval '2 days'
                WHEN s.resolution <= interval '1 day' THEN interval '7 days'
                WHEN s.resolution <= interval '7 days' THEN interval '21 days'
                {steo}WHEN s.resolution <= interval '31 days' AND src.code = 'eurostat'
                     AND (s.code LIKE 'coal\\_%'
                          OR (s.code LIKE 'oil\\_%' AND s.code LIKE '%\\_eu\\_m'))
                     THEN interval '240 days'
                WHEN s.resolution <= interval '31 days' AND src.code = 'eurostat'
                     THEN interval '150 days'
                WHEN s.resolution <= interval '31 days' THEN interval '75 days'
                ELSE interval '800 days' END AS max_age
      FROM energy.series s
      JOIN meta.source src ON src.source_id = s.source_id
      LEFT JOIN LATERAL (
        SELECT max(v.ts) AS ts FROM energy.value v WHERE v.series_id = s.series_id
      ) last ON true"""

_STEO = """WHEN s.resolution <= interval '31 days' AND src.code = 'eia_steo'
                     THEN interval '400 days'
                """


def upgrade() -> None:
    # Bezeichner/SQL aus Modulkonstanten, keine externe Eingabe; DDL nimmt keine Parameter
    # nosemgrep
    op.execute(_VIEW.format(steo=_STEO))


def downgrade() -> None:
    # nosemgrep
    op.execute(_VIEW.format(steo=""))
