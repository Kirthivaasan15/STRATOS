from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import dcc, html

from stratos.dashboard.components.core import _card, CARD_BG, BORDER, RED, MUTED, TEXT

def tab_simulation() -> dcc.Tab:
    return dcc.Tab(
        label="Simulation",
        value="tab-sim",
        style={"background": CARD_BG, "color": MUTED, "border": f"1px solid {BORDER}"},
        selected_style={"background": RED, "color": "#fff", "border": "none"},
        children=[
            dbc.Row([
                dbc.Col([
                    _card([
                        html.Label("Driver", style={"color": MUTED, "fontSize": "12px"}),
                        dcc.Dropdown(
                            id="sim-driver-select",
                            options=[],
                            placeholder="Select driver...",
                            style={"background": "#1A1A1A", "color": TEXT, "border": f"1px solid {BORDER}"},
                        ),
                    ], style={"overflow": "visible"}),
                ], xs=12, md=4),
                dbc.Col([
                    _card([
                        html.Label("Trials", style={"color": MUTED, "fontSize": "12px"}),
                        dcc.Slider(
                            id="sim-trials-slider",
                            min=1000, max=10000, step=1000, value=5000,
                            marks={1000: "1k", 5000: "5k", 10000: "10k"},
                        ),
                    ]),
                ], xs=12, md=4),
                dbc.Col([
                    dbc.Button("Run Simulation", id="btn-run-sim", color="danger", className="mt-3 w-100"),
                ], xs=12, md=4),
            ], className="mt-3", style={"position": "relative", "zIndex": 100}),

            dbc.Row([
                dbc.Col([dcc.Graph(id="chart-pos-hist", style={"height": "350px"})], xs=12, lg=6),
                dbc.Col([dcc.Graph(id="chart-strategy-compare", style={"height": "350px"})], xs=12, lg=6),
            ], className="mt-4", style={"marginTop": "50px", "position": "relative", "zIndex": 1}),

        ],
    )
