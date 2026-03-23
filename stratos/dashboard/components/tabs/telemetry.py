from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import dcc

from stratos.dashboard.components.core import CARD_BG, BORDER, RED, MUTED

def tab_telemetry() -> dcc.Tab:
    return dcc.Tab(
        label="Telemetry",
        value="tab-tel",
        style={"background": CARD_BG, "color": MUTED, "border": f"1px solid {BORDER}"},
        selected_style={"background": RED, "color": "#fff", "border": "none"},
        children=[
            dbc.Row([
                dbc.Col([dcc.Graph(id="chart-lap-times", style={"height": "320px"})], width=12),
            ], className="mt-3"),
            dbc.Row([
                dbc.Col([dcc.Graph(id="chart-stint-timeline", style={"height": "280px"})], xs=12, lg=7),
                dbc.Col([dcc.Graph(id="chart-deg-curves", style={"height": "280px"})], xs=12, lg=5),
            ], className="mt-3"),
        ],
    )
