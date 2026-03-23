from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import dcc, html

from stratos.dashboard.components.header import header
from stratos.dashboard.components.tabs.live_race import tab_live_race
from stratos.dashboard.components.tabs.simulation import tab_simulation
from stratos.dashboard.components.tabs.telemetry import tab_telemetry

# For backwards compatibility with other modules (e.g. app.py importing colors)
from stratos.dashboard.components.core import RED, BG, CARD_BG, BORDER, TEXT, MUTED

def layout() -> html.Div:
    """Return the root Layout of the Dash app via modular components."""
    return html.Div([
        header(),
        dbc.Container([
            dcc.Tabs(
                id="main-tabs",
                value="tab-live",
                children=[
                    tab_live_race(),
                    tab_simulation(),
                    tab_telemetry(),
                ],
                className="f1-tabs mt-4",
            )
        ], fluid=True, style={"maxWidth": "1600px"}),
        
        # Interval components for app state updates
        dcc.Interval(id="interval-live", interval=3000, n_intervals=0),
        dcc.Interval(id="interval-slow", interval=30000, n_intervals=0),

        # State storage
        dcc.Store(id="store-session-key", storage_type="memory"),
        dcc.Store(id="store-race-state", storage_type="memory"),
        dcc.Store(id="store-sim-results", storage_type="memory"),
        dcc.Store(id="store-focus-driver", storage_type="memory"),
        dcc.Store(id="store-last-sim-lap", storage_type="memory", data=0),
        
        # Replay storage
        dcc.Store(id="store-replay-time", storage_type="memory", data={"offset": 0, "fixed": False}),
        dcc.Store(id="store-replay-playing", storage_type="memory", data=False),
    ])
