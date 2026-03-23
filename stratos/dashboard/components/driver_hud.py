from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import html

from stratos.dashboard.components.core import RED, TEXT, MUTED, _card, _label

def driver_hud() -> html.Div:
    """Return the Driver Inspector HUD component."""
    return _card([
        html.Div([
            # Driver Header
            html.Div([
                html.Span(id="hud-driver-name", style={"fontSize": "20px", "fontWeight": "800", "color": TEXT}),
                html.Span(id="hud-team-name", style={"fontSize": "12px", "color": MUTED, "marginLeft": "10px", "textTransform": "uppercase"}),
            ], className="mb-3", style={"borderLeft": f"4px solid {RED}", "paddingLeft": "12px"}),

            # Telemetry Cluster
            dbc.Row([
                dbc.Col([
                    _label("Speed"),
                    html.Div([
                        html.Span(id="hud-speed", style={"fontSize": "36px", "fontWeight": "900", "color": TEXT, "fontFamily": "JetBrains Mono"}),
                        html.Span(" km/h", style={"fontSize": "14px", "color": MUTED, "marginLeft": "4px"})
                    ])
                ], width=7),
                dbc.Col([
                    _label("Gear"),
                    html.Div(id="hud-gear", style={
                        "fontSize": "44px", "fontWeight": "900", "color": RED, 
                        "fontFamily": "JetBrains Mono", "textAlign": "right", "lineHeight": "1"
                    })
                ], width=5)
            ], className="mb-4 align-items-end"),

            # Pedal Traces
            html.Div([
                _label("Throttle"),
                dbc.Progress(id="hud-throttle", value=0, color="success", className="mb-3", style={"height": "12px", "backgroundColor": "rgba(0,0,0,0.3)"}),
                
                _label("Brake"),
                dbc.Progress(id="hud-brake", value=0, color="danger", className="mb-4", style={"height": "12px", "backgroundColor": "rgba(0,0,0,0.3)"}),
            ]),

            # Secondary Metrics
            dbc.Row([
                dbc.Col([
                    _label("DRS"),
                    html.Div(id="hud-drs", style={"fontSize": "16px", "fontWeight": "700", "color": MUTED})
                ], width=6),
                dbc.Col([
                    _label("RPM"),
                    html.Div(id="hud-rpm", style={"fontSize": "16px", "fontWeight": "700", "color": TEXT, "textAlign": "right"})
                ], width=6)
            ])
        ])
    ], style={"height": "100%", "background": "rgba(0,0,0,0.4)", "border": "1px solid #1A1A1A", "borderRadius": "12px"})
