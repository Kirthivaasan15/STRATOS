from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import dcc, html

from stratos.dashboard.components.core import _card, CARD_BG, BORDER, RED, MUTED
from stratos.dashboard.components.recommendation import recommendation_panel
from stratos.dashboard.components.driver_hud import driver_hud
from stratos.dashboard.components.replay_controls import replay_controls

def tab_live_race() -> dcc.Tab:
    return dcc.Tab(
        label="Live Race",
        value="tab-live",
        style={"background": CARD_BG, "color": MUTED, "border": f"1px solid {BORDER}"},
        selected_style={"background": RED, "color": "#fff", "border": "none"},
        children=[
            dbc.Row([
                # Left: Leaderboard + Driver HUD
                dbc.Col([
                    _card([
                        html.Div("LIVE LEADERBOARD", style={
                            "color": MUTED, "fontSize": "10px", "letterSpacing": "0.15em",
                            "marginBottom": "12px", "fontWeight": "600",
                        }),
                        html.Div(id="live-leaderboard", style={"height": "350px", "overflowY": "auto", "paddingRight": "5px"}),
                    ], style={"padding": "12px", "marginBottom": "12px"}),
                    driver_hud(),
                ], xs=12, lg=3),
                # Center: Track Map
                dbc.Col([
                    _card([
                        dcc.Graph(id="chart-track-map", style={"height": "560px"}),
                        replay_controls()
                    ], style={"padding": "0"}),
                ], xs=12, lg=6),
                # Right: Strategy Engine
                dbc.Col([
                    recommendation_panel(),
                    html.Div(id="rec-alternatives", style={"marginTop": "12px", "maxHeight": "380px", "overflowY": "auto"}),
                ], xs=12, lg=3),
            ], className="mt-3 g-2"),
            dbc.Row([
                dbc.Col([
                    _card([
                        dcc.Graph(id="chart-event-timeline", style={"height": "100px"})
                    ], style={"padding": "0", "marginTop": "12px"})
                ], width=12)
            ])
        ],
    )
