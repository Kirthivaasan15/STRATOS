from __future__ import annotations

from typing import Any

from pydantic import BaseModel

class ErrorBoundary(BaseModel):
    """
    Error Boundary conceptual model or generic error handling wrapper component.
    (This is a placeholder for actual boundary implementations using dash.html)
    """
    pass

def with_error_boundary(component_func):
    """Decorator to wrap a layout component with a generic fallback."""
    from dash import html
    
    def wrapper(*args, **kwargs):
        try:
            return component_func(*args, **kwargs)
        except Exception as e:
            return html.Div(
                f"Error loading component: {e}",
                style={
                    "color": "#E8002D",
                    "padding": "20px",
                    "border": "1px dashed #E8002D",
                    "borderRadius": "8px",
                    "background": "rgba(232, 0, 45, 0.1)"
                }
            )
    return wrapper
