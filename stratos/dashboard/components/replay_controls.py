from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import dcc, html

from stratos.dashboard.components.core import RED, TEXT, MUTED

def replay_controls() -> html.Div:
    """Return the Replay Control component."""
    return html.Div([
        dbc.Row([
            # Control Buttons
            dbc.Col([
                dbc.ButtonGroup([
                    dbc.Button(id="btn-replay-rw", children=html.I(className="bi bi-rewind-fill"), color="dark", outline=True),
                    dbc.Button(id="btn-replay-play", children=html.I(className="bi bi-play-fill"), color="dark", outline=True),
                    dbc.Button(id="btn-replay-ff", children=html.I(className="bi bi-fast-forward-fill"), color="dark", outline=True),
                ], style={"background": "rgba(0,0,0,0.4)", "borderRadius": "8px", "border": "1px solid #2A2A2A"})
            ], width="auto"),

            # Scrubbing Bar / Timeline
            dbc.Col([
                dcc.Slider(
                    id="replay-slider",
                    min=0,
                    max=100,
                    step=1,
                    value=100,
                    marks={0: "START", 100: "LIVE"},
                    updatemode="drag"
                )
            ], className="px-4"),

            # Speed Selector
            dbc.Col([
                dcc.Dropdown(
                    id="replay-speed",
                    options=[
                        {"label": "0.5x", "value": 0.5},
                        {"label": "1x", "value": 1},
                        {"label": "2x", "value": 2},
                        {"label": "4x", "value": 4},
                        {"label": "8x", "value": 8},
                    ],
                    value=1,
                    clearable=False,
                    style={"width": "80px", "backgroundColor": "transparent", "border": "none"}
                )
            ], width="auto")
        ], align="center")
    ], style={
        "padding": "15px 30px", 
        "background": "rgba(10,10,10,0.8)", 
        "backdropFilter": "blur(5px)",
        "borderRadius": "15px",
        "border": "1px solid #1A1A1A",
        "margin": "10px 0"
    })
