from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import dcc, html

from stratos.dashboard.components.core import _label, TEXT, MUTED

def header() -> html.Div:
    return html.Div([
        dbc.Row([
            dbc.Col([
                html.Div([
                    html.Span("STRATOS", className="logo-text"),
                    html.Span("F1 COMMAND", style={"color": MUTED, "fontSize": "11px", "marginLeft": "12px", "letterSpacing": "0.3em", "fontWeight": "300"}),
                ], style={"display": "flex", "alignItems": "baseline"}),
            ], xs=12, lg=4),
            
            dbc.Col([
                dbc.Row([
                    dbc.Col([
                        _label("Live Lap"),
                        html.Div(id="header-lap", style={"color": TEXT, "fontWeight": "800", "fontSize": "18px", "fontFamily": "'JetBrains Mono'"})
                    ], width=4),
                    dbc.Col([
                        _label("Track Status"),
                        html.Div(id="header-flag", style={"marginTop": "4px"})
                    ], width=4),
                    dbc.Col([
                        _label("Environment"),
                        html.Div(id="header-weather", style={"fontSize": "12px", "marginTop": "4px"})
                    ], width=4),
                ])
            ], xs=12, lg=5),
            
            dbc.Col([
                html.Div([
                    html.Div(className="badge-live", children=[
                        html.Div(style={"width": "6px", "height": "6px", "borderRadius": "50%", "background": "#fff", "marginRight": "6px"}),
                        "LIVE DATA"
                    ])
                ], style={"textAlign": "right"})
            ], xs=12, lg=3),
        ], className="align-items-center"),
        
        # Lower header controls
        dbc.Row([
            dbc.Col([
                dcc.Dropdown(
                    id="header-year-select",
                    options=[{"label": str(y), "value": y} for y in range(2023, 2027)],
                    value=2026,
                    clearable=False,
                    className="f1-dropdown"
                )
            ], width=2),
            dbc.Col([
                dcc.Dropdown(
                    id="header-meeting-select",
                    placeholder="Select GP...",
                    className="f1-dropdown"
                )
            ], width=5),
            dbc.Col([
                dcc.Dropdown(
                    id="header-session-select",
                    placeholder="Select Session...",
                    className="f1-dropdown"
                )
            ], width=5),
        ], className="mt-3 g-2"),
    ], className="stratos-header")
