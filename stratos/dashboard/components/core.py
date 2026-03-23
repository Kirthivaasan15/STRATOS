from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import html

# Brand colours (from your theme)
RED = "#E8002D"
BG = "#0D0D0D"
CARD_BG = "rgba(25, 25, 25, 0.7)"
BORDER = "#2A2A2A"
TEXT = "#E0E0E0"
MUTED = "#A0A0A5"

def _card(children, **kwargs):
    style = kwargs.get("style", {})
    if "padding" not in style:
        style["padding"] = "20px"
    return html.Div(children, style=style, className=f"card-premium {kwargs.get('className', '')}")

def _label(text: str, id_str: str = None):
    kwargs = {"style": {
        "color": MUTED, "fontSize": "10px", "textTransform": "uppercase", 
        "letterSpacing": "0.12em", "fontWeight": "600", "marginBottom": "4px"
    }}
    if id_str:
        kwargs["id"] = id_str
    return html.Div(text, **kwargs)

def _value(text: str, accent: bool = False, small: bool = False):
    return html.Div(text, style={
        "color": RED if accent else TEXT, 
        "fontSize": "18px" if small else "26px", 
        "fontWeight": "800",
        "fontFamily": "'Outfit', sans-serif"
    })
