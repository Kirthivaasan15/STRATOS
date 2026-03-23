"""
Plotly chart builders for the STRATOS dashboard.

All functions return Plotly Figure objects suitable for
embedding in Dash dcc.Graph components.
"""
from __future__ import annotations

from typing import Optional

import plotly.graph_objects as go
import plotly.express as px
import numpy as np
import datetime
from stratos.state.race_state import RaceState, TyreCompound

# ─── Colour palette ────────────────────────────────────────────────────────────
COMPOUND_COLOURS: dict[str, str] = {
    "SOFT": "#E8002D",
    "MEDIUM": "#FFF200",
    "HARD": "#FFFFFF",
    "INTERMEDIATE": "#39B54A",
    "WET": "#0067FF",
    "UNKNOWN": "#888888",
}
# ─── Professional Theme ────────────────────────────────────────────────────────
RED = "#E8002D"
TEXT = "#F0F0F0"
MUTED = "#8E8E93"
GRID = "rgba(255, 255, 255, 0.05)"
BG_TRANSPARENT = "rgba(0,0,0,0)"

_LAYOUT_BASE = dict(
    paper_bgcolor=BG_TRANSPARENT,
    plot_bgcolor=BG_TRANSPARENT,
    font=dict(family="Outfit, sans-serif", size=12, color=TEXT),
    margin=dict(t=40, r=20, b=40, l=40),
    xaxis=dict(
        gridcolor=GRID, zeroline=False, showline=True, linecolor=GRID,
        tickfont=dict(family="JetBrains Mono, monospace", size=10, color=MUTED)
    ),
    yaxis=dict(
        gridcolor=GRID, zeroline=False, showline=True, linecolor=GRID,
        tickfont=dict(family="JetBrains Mono, monospace", size=10, color=MUTED)
    ),
    hovermode="closest",
    dragmode="pan",
    legend=dict(
        bgcolor="rgba(0,0,0,0.5)", bordercolor=GRID, borderwidth=1,
        font=dict(size=10, color=TEXT),
        orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1
    )
)


# ─── 1. Race position timeline ─────────────────────────────────────────────────

def build_position_chart(state: RaceState) -> go.Figure:
    """Bar chart of current driver positions."""
    drivers = state.drivers_sorted()
    if not drivers:
        return _empty_figure("No position data yet")

    names = [d.name_acronym or str(d.driver_number) for d in drivers]
    positions = [d.position for d in drivers]
    colours = ["#E8002D" if i == 0 else "#888888" for i in range(len(drivers))]

    fig = go.Figure(
        go.Bar(
            x=names,
            y=positions,
            marker_color=colours,
            text=positions,
            textposition="outside",
        )
    )
    layout_args = {k: v for k, v in _LAYOUT_BASE.items() if k != "yaxis"}
    fig.update_layout(
        **layout_args,
        title="Current Race Positions",
        yaxis=dict(
            **_LAYOUT_BASE["yaxis"],
            autorange="reversed",
            title="Position",
        ),
        xaxis_title="Driver",
    )
    return fig


# ─── 2. Lap time trace ─────────────────────────────────────────────────────────

def build_lap_time_chart(
    lap_times: dict[int, list[float]],
    driver_names: dict[int, str],
    highlight: Optional[int] = None,
    traffic_history: Optional[dict[int, list[bool]]] = None,
) -> go.Figure:
    """
    Multi-driver lap time line chart.

    Args:
        lap_times: {driver_number: [lap_time_lap1, lap_time_lap2, ...]}
        driver_names: {driver_number: name_acronym}
        highlight: driver_number to draw thicker / brighter.
    """
    fig = go.Figure()
    for drv_num, times in lap_times.items():
        name = driver_names.get(drv_num, str(drv_num))
        width = 2.5 if drv_num == highlight else 1.0
        opacity = 1.0 if drv_num == highlight else 0.4
        fig.add_trace(
            go.Scatter(
                x=list(range(1, len(times) + 1)),
                y=times,
                mode="lines",
                name=name,
                line=dict(width=width),
                opacity=opacity,
            )
        )
        
        # Add traffic indicators (Dirty Air)
        if traffic_history is not None and drv_num in traffic_history:
            traffic_flags = traffic_history[drv_num]
            tx = [i + 1 for i, t in enumerate(traffic_flags) if t and i < len(times)]
            ty = [times[i] for i, t in enumerate(traffic_flags) if t and i < len(times)]
            if tx:
                fig.add_trace(go.Scatter(
                    x=tx, y=ty,
                    mode="markers",
                    marker=dict(
                        color=RED, size=7, symbol="x",
                        line=dict(width=1, color="white"),
                    ),
                    name=f"{name} (Traffic)",
                    showlegend=False,
                    hoverinfo="skip",
                ))
    fig.update_layout(
        **_LAYOUT_BASE,
        title="Lap Times",
        xaxis_title="Lap",
        yaxis_title="Lap Time (s)",
    )
    return fig


# ─── 3. Gap to car ahead ────────────────────────────────────────────────────────

def build_gap_chart(state: RaceState) -> go.Figure:
    """Horizontal bar chart showing gap to car ahead for each driver."""
    drivers = state.drivers_sorted()
    if not drivers:
        return _empty_figure("No gap data")

    names = [d.name_acronym or str(d.driver_number) for d in drivers]
    gaps = [d.gap_ahead for d in drivers]

    colours = [
        COMPOUND_COLOURS.get(d.stint.compound.value, "#888888") for d in drivers
    ]

    fig = go.Figure(
        go.Bar(
            x=gaps,
            y=names,
            orientation="h",
            marker_color=colours,
            text=[f"+{g:.2f}s" for g in gaps],
            textposition="outside",
        )
    )
    layout_args = {k: v for k, v in _LAYOUT_BASE.items() if k != "yaxis"}
    fig.update_layout(
        **layout_args,
        title="Gap to Car Ahead",
        xaxis_title="Gap (s)",
        yaxis=dict(**_LAYOUT_BASE["yaxis"], autorange="reversed"),
    )
    return fig


# ─── 4. Tyre degradation curves ────────────────────────────────────────────────

def build_degradation_chart(track_temp: float = 40.0) -> go.Figure:
    """Overlay degradation curves for all dry-weather compounds."""
    from stratos.models.tyre_degradation import Compound, degradation_curve

    fig = go.Figure()
    for comp in [Compound.SOFT, Compound.MEDIUM, Compound.HARD]:
        laps, losses = degradation_curve(comp, max_laps=40, track_temp=track_temp)
        fig.add_trace(
            go.Scatter(
                x=laps,
                y=losses,
                mode="lines",
                name=comp.value.capitalize(),
                line=dict(color=COMPOUND_COLOURS[comp.value], width=2),
            )
        )
    fig.update_layout(
        **_LAYOUT_BASE,
        title=f"Tyre Degradation Curves (Track {track_temp:.0f}°C)",
        xaxis_title="Laps in Stint",
        yaxis_title="Cumulative Time Loss (s)",
    )
    return fig


# ─── 5. Finishing position distribution ────────────────────────────────────────

def build_position_histogram(
    position_samples: list[float],
    scenario_label: str,
    max_pos: int = 20,
) -> go.Figure:
    """Histogram of finishing position across Monte Carlo trials."""
    if not position_samples:
        return _empty_figure("Run simulation to see results")

    arr = np.clip(position_samples, 1, max_pos)
    fig = go.Figure(
        go.Histogram(
            x=arr,
            nbinsx=max_pos,
            marker_color=RED,
            opacity=0.8,
            name=scenario_label,
        )
    )
    fig.update_layout(
        **_LAYOUT_BASE,
        title=f"Finishing Position Distribution – {scenario_label}",
        xaxis_title="Finishing Position",
        yaxis_title="# Simulations",
        bargap=0.05,
    )
    return fig


# ─── 6. Strategy comparison bar chart ──────────────────────────────────────────

def build_strategy_comparison(
    labels: list[str],
    mean_positions: list[float],
    p10: list[float],
    p90: list[float],
) -> go.Figure:
    """Bar chart comparing expected finishing position across strategies."""
    if not labels:
        return _empty_figure("No strategies to compare")

    error_minus = [m - lo for m, lo in zip(mean_positions, p10)]
    error_plus  = [hi - m for m, hi in zip(mean_positions, p90)]

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=mean_positions,
            error_y=dict(
                type="data",
                symmetric=False,
                array=error_plus,
                arrayminus=error_minus,
                color="#888888",
            ),
            marker_color=[RED] + ["#444444"] * (len(labels) - 1),
            text=[f"P{p:.1f}" for p in mean_positions],
            textposition="outside",
        )
    )
    layout_args = {k: v for k, v in _LAYOUT_BASE.items() if k != "yaxis"}
    fig.update_layout(
        **layout_args,
        title="Strategy Comparison – Expected Finishing Position",
        yaxis=dict(**_LAYOUT_BASE["yaxis"], autorange="reversed", title="Est. Position"),
        xaxis_title="Strategy",
    )
    return fig


# ─── 7. Stint / pit history timeline ───────────────────────────────────────────

def build_stint_timeline(state: RaceState) -> go.Figure:
    """Gantt-style timeline showing tyre stints for each driver."""
    drivers = state.drivers_sorted()
    if not drivers:
        return _empty_figure("No stint data")

    fig = go.Figure()
    for d in drivers:
        name = d.name_acronym or str(d.driver_number)
        # Current stint bar
        stint_start = max(1, d.current_lap - d.stint.stint_laps)
        fig.add_trace(
            go.Bar(
                name=d.stint.compound.value.capitalize(),
                y=[name],
                x=[d.stint.stint_laps],
                base=[stint_start],
                orientation="h",
                marker_color=COMPOUND_COLOURS.get(d.stint.compound.value, "#888888"),
                showlegend=False,
            )
        )
    layout_args = {k: v for k, v in _LAYOUT_BASE.items() if k != "yaxis"}
    fig.update_layout(
        **layout_args,
        title="Tyre Stint Timeline",
        xaxis_title="Lap",
        yaxis=dict(**_LAYOUT_BASE["yaxis"], autorange="reversed"),
        barmode="overlay",
    )
    return fig


# ─── 8. Live track map ───────────────────────────────────────────────────────

def build_track_map(state: RaceState) -> go.Figure:
    """Renders the circuit layout and live car positions."""
    if not state.track_map_coords:
        return _empty_figure("Track Map Initializing...")

    fig = go.Figure()

    # 1. Draw circuit layout
    coords = state.track_map_coords
    if len(coords) > 1000:
        step = len(coords) // 1000
        coords = coords[::step]
    
    x_track = [c[0] for c in coords]
    y_track = [c[1] for c in coords]
    
    # Glow effect (secondary trace)
    fig.add_trace(go.Scatter(
        x=x_track, y=y_track,
        mode="lines",
        line=dict(color=RED, width=8, shape='spline'),
        opacity=0.15,
        hoverinfo="skip",
        showlegend=False,
    ))

    # Main track line
    fig.add_trace(go.Scatter(
        x=x_track,
        y=y_track,
        mode="lines",
        line=dict(color="#444444", width=3, shape='spline'),
        hoverinfo="skip",
        showlegend=False,
    ))

    # 2. Add Start/Finish line
    if len(x_track) > 0:
        fig.add_trace(go.Scatter(
            x=[x_track[0]], y=[y_track[0]],
            mode="markers",
            marker=dict(size=14, symbol="line-ns", color="#FFF", line=dict(width=2, color=RED)),
            name="Start/Finish",
            hoverinfo="name",
            showlegend=False,
        ))

    # 3. Plot car positions (Consolidated for speed)
    active_drivers = [d for d in state.drivers_sorted() if d.x is not None and d.y is not None]
    if active_drivers:
        # Sort so leaders are on top
        active_drivers.sort(key=lambda x: x.position, reverse=True)
        
        x_cars = [d.x for d in active_drivers]
        y_cars = [d.y for d in active_drivers]
        colors = [d.team_colour for d in active_drivers]
        names = [f"<b>{d.name_acronym}</b>" for d in active_drivers]
        hover = [f"{d.name_acronym} (P{d.position})" for d in active_drivers]

        # Consolidated Car Glow
        fig.add_trace(go.Scatter(
            x=x_cars, y=y_cars,
            mode="markers",
            marker=dict(size=24, color=colors, opacity=0.3),
            hoverinfo="skip",
            showlegend=False,
        ))
        
        # Consolidated Car Markers + Labels
        fig.add_trace(go.Scatter(
            x=x_cars, y=y_cars,
            mode="markers+text",
            marker=dict(
                size=16,
                color=colors,
                line=dict(width=2, color="#FFFFFF")
            ),
            text=names,
            textposition="top center",
            textfont=dict(size=10, color="#FFFFFF", family="Outfit, bold"),
            hovertext=hover,
            hoverinfo="text",
            showlegend=False,
        ))

    fig.update_layout(_LAYOUT_BASE)
    
    # Calculate bounds for axis
    if x_track:
        x_min, x_max = min(x_track), max(x_track)
        y_min, y_max = min(y_track), max(y_track)
        padding_x = (x_max - x_min) * 0.15
        padding_y = (y_max - y_min) * 0.15
    else:
        x_min, x_max, y_min, y_max = -1000, 1000, -1000, 1000
        padding_x = padding_y = 200

    fig.update_layout(
        title=dict(
            text=f"LIVE CIRCUIT: {state.circuit.upper()}",
            x=0.04, y=0.95,
            font=dict(size=14, color=MUTED, family="Outfit", weight=600)
        ),
        xaxis=dict(
            range=[x_min - padding_x, x_max + padding_x],
            showgrid=False, zeroline=False, showticklabels=False,
            scaleanchor="y", scaleratio=1, fixedrange=True,
        ),
        yaxis=dict(
            range=[y_min - padding_y, y_max + padding_y],
            showgrid=False, zeroline=False, showticklabels=False,
            fixedrange=True,
        ),
        margin=dict(l=0, r=0, t=60, b=0),
        plot_bgcolor=BG_TRANSPARENT,
        paper_bgcolor=BG_TRANSPARENT,
    )
    return fig


def build_event_timeline(events: list[any], start_time: datetime.datetime | None = None) -> go.Figure:
    """
    Builds a horizontal timeline showing track status history (SC, VSC, Yellows).
    Events is a list of TelemetryEvent objects.
    """
    if not events:
        return _empty_figure("Waiting for session events...")

    relevant_events = [e for e in events if e.func_name == "update_track_status"]
    if not relevant_events:
         return _empty_figure("No track status changes recorded yet")

    if not start_time:
         start_time = events[0].timestamp

    fig = go.Figure()

    # Track Flags Mapping
    # 1=Clear, 2=Yellow, 3=SC, 4=SC Standby, 5=Red, 6=VSC, 7=VSC Ending
    colors = {
        "1": "rgba(57, 181, 74, 0.4)",  # Clear (Green)
        "2": "#FFF200",                 # Yellow
        "3": "#FFF200",                 # SC
        "4": "#FFF200",                 # SC Standby
        "5": "#E8002D",                 # Red
        "6": "#FFF200",                 # VSC
        "7": "#FFF200",                 # VSC Ending
    }
    labels = {
        "1": "CLEAR", "2": "YELLOW", "3": "SC", "4": "SC", "5": "RED", "6": "VSC", "7": "VSC"
    }

    last_ts = start_time
    last_status = "1"

    for i, ev in enumerate(relevant_events):
        curr_ts = ev.timestamp
        curr_status = ev.data.status if hasattr(ev.data, "status") else "1"
        
        duration = (curr_ts - last_ts).total_seconds() / 60.0 # minutes
        if duration > 0:
            fig.add_trace(go.Bar(
                name=labels.get(last_status, "UNKNOWN"),
                x=[duration],
                y=["STATUS"],
                base=[(last_ts - start_time).total_seconds() / 60.0],
                orientation="h",
                marker_color=colors.get(last_status, "#888"),
                showlegend=False,
                hoverinfo="name"
            ))
        
        last_ts = curr_ts
        last_status = curr_status

    # Add terminal segment to "now"
    now_ts = events[-1].timestamp
    duration = (now_ts - last_ts).total_seconds() / 60.0
    if duration > 0:
        fig.add_trace(go.Bar(
            name=labels.get(last_status, "UNKNOWN"),
            x=[duration],
            y=["STATUS"],
            base=[(last_ts - start_time).total_seconds() / 60.0],
            orientation="h",
            marker_color=colors.get(last_status, "#888"),
            showlegend=False
        ))

    fig.update_layout(
        **_LAYOUT_BASE,
        title=dict(text="SESSION HAZARD TIMELINE", font=dict(size=12, color=MUTED)),
        height=80,
        margin=dict(l=0, r=0, t=30, b=20),
        xaxis=dict(showgrid=False, title="Minutes into Session", linecolor="#333"),
        yaxis=dict(showgrid=False, showticklabels=False, zeroline=False),
        barmode="overlay",
        showlegend=False,
    )
    return fig


# ─── Helper ────────────────────────────────────────────────────────────────────

def _empty_figure(msg: str) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=msg, xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False,
        font=dict(size=14, color=TEXT, family="Outfit")
    )
    fig.update_layout(**_LAYOUT_BASE)
    return fig
