from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import html

from stratos.dashboard.components.core import _card, _label, RED, BORDER, MUTED

def recommendation_panel() -> html.Div:
    return _card([
        html.Div([
            html.Span("STRATEGY ENGINE", style={"color": RED, "fontWeight": "900", "fontSize": "12px", "letterSpacing": "0.1em"}),
            html.Span("RECOMMENDATION", style={"color": MUTED, "fontSize": "11px", "marginLeft": "6px", "letterSpacing": "0.1em"}),
        ], style={"marginBottom": "8px", "borderBottom": f"1px solid {BORDER}", "paddingBottom": "8px"}),
        
        html.Div(id="rec-driver-name", style={
            "fontSize": "16px", "fontWeight": "800", "color": "#fff", "marginBottom": "16px", "textTransform": "uppercase"
        }),
        
        # Action badge
        html.Div(id="rec-action-badge", style={"marginBottom": "24px", "textAlign": "center"}),
        
        # Grid of metrics
        dbc.Row([
            dbc.Col([_label("Opt. Pit", "lbl-opt-pit"), html.Div(id="rec-pit-lap")], width=4),
            dbc.Col([_label("Est. Gain", "lbl-est-gain"), html.Div(id="rec-pos-gain")], width=4),
            dbc.Col([_label("Traffic", "lbl-traffic"), html.Div(id="rec-traffic")], width=4),
        ], className="mb-4"),
        
        dbc.Row([
            dbc.Col([_label("Undercut", "lbl-undercut"), html.Div(id="rec-undercut")], width=4),
            dbc.Col([_label("Safety Car", "lbl-sc"), html.Div(id="rec-sc")], width=4),
            dbc.Col([_label("Success", "lbl-success"), html.Div(id="rec-gain-prob")], width=4),
        ]),
        
        # Tooltips for Accessibility & Polish
        dbc.Tooltip("Predicted optimal lap to pit for maximum race time gain.", target="lbl-opt-pit", placement="top"),
        dbc.Tooltip("Expected net position change at the end of the race if pitting now versus staying out.", target="lbl-est-gain", placement="top"),
        dbc.Tooltip("Risk of emerging into dirty air after the pit stop.", target="lbl-traffic", placement="top"),
        dbc.Tooltip("Probability of successfully undercutting the car ahead (if within 2 seconds).", target="lbl-undercut", placement="top"),
        dbc.Tooltip("Historical probability of a Safety Car or VSC at this track and lap.", target="lbl-sc", placement="top"),
        dbc.Tooltip("Likelihood that this strategy yields a strictly better position than the baseline.", target="lbl-success", placement="top"),

        html.Div(id="rec-scenario", style={
            "marginTop": "20px", "padding": "12px", "background": "rgba(255,255,255,0.03)", 
            "borderRadius": "8px", "fontSize": "12px", "border": f"1px solid {BORDER}"
        }),
    ])
