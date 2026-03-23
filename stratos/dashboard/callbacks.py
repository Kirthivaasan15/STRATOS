"""
Dash callback registrations for the STRATOS dashboard.

Callbacks are split into:
  - Live data refresh (every 3 s via dcc.Interval)
  - Slow refresh (every 30 s for heavier computations)
  - User-triggered simulation run
"""
from __future__ import annotations

import json
from datetime import timedelta
import logging
import threading
from typing import Any

import dash
import numpy as np
from dash import Input, Output, State, callback, no_update
from dash.exceptions import PreventUpdate

from stratos.dashboard.components.core import RED, BORDER, MUTED
from stratos.dashboard.visualizations import (
    build_degradation_chart,
    build_gap_chart,
    build_lap_time_chart,
    build_position_chart,
    build_position_histogram,
    build_stint_timeline,
    build_strategy_comparison,
    build_track_map,
    build_event_timeline,
    _empty_figure,
)
from stratos.state.race_state import TrackFlag

logger = logging.getLogger(__name__)

# Thread-safe reference to the global StateManager (set by app.py at startup)
_state_manager = None
_last_recommendation: dict = {}
_lock = threading.Lock()


def set_state_manager(mgr) -> None:
    global _state_manager
    _state_manager = mgr


_telemetry_stream = None
_strategy_agent = None

def set_telemetry_stream(stream) -> None:
    global _telemetry_stream
    _telemetry_stream = stream

def set_strategy_agent(agent) -> None:
    global _strategy_agent
    _strategy_agent = agent

def record_lap_time(driver_number: int, lap_time: float, in_traffic: bool = False) -> None:
    """Called by state manager hook to track lap time history for plotting. Now delegates directly to StateManager."""
    if _state_manager:
        _state_manager.record_lap_time(driver_number, lap_time, in_traffic=in_traffic)


# ─── Flag helper ──────────────────────────────────────────────────────────────

def _flag_badge(flag: TrackFlag) -> Any:
    from dash import html
    colours = {
        TrackFlag.CLEAR: ("#39B54A", "CLEAR"),
        TrackFlag.YELLOW: ("#FFF200", "YELLOW"),
        TrackFlag.SAFETY_CAR: ("#FFF200", "SAFETY CAR"),
        TrackFlag.SC_STANDBY: ("#FFF200", "SC STANDBY"),
        TrackFlag.RED: ("#E8002D", "RED FLAG"),
        TrackFlag.VSC: ("#FFF200", "VSC"),
        TrackFlag.VSC_ENDING: ("#FFF200", "VSC ENDING"),
        TrackFlag.UNKNOWN: ("#888888", "UNKNOWN"),
    }
    colour, text = colours.get(flag, ("#888888", "UNKNOWN"))
    return html.Span(text, style={
        "background": colour, "color": "#000", "padding": "2px 10px",
        "borderRadius": "4px", "fontWeight": "700", "fontSize": "12px",
    })


def _format_scenario_label(label: str) -> Any:
    from dash import html
    if not label or label == "—":
        return "—"
    
    elements = []
    current_text = ""
    i = 0
    img_map = {"S": "soft", "M": "medium", "H": "hard", "I": "intermediate", "W": "wet"}
    
    while i < len(label):
        if label[i] == '(' and i + 2 < len(label) and label[i+2] == ')':
            comp = label[i+1]
            if comp in img_map:
                if current_text:
                    elements.append(html.Span(current_text, style={"verticalAlign": "middle", "marginRight": "4px"}))
                    current_text = ""
                elements.append(html.Img(src=f"/assets/tyres/{img_map[comp]}.png", style={"height": "16px", "verticalAlign": "middle", "marginRight": "2px"}))
                i += 3
                continue
        current_text += label[i]
        i += 1
    if current_text:
        elements.append(html.Span(current_text, style={"verticalAlign": "middle"}))
    return html.Span(elements, style={"display": "inline-flex", "alignItems": "center"})


# ─── Callbacks ────────────────────────────────────────────────────────────────

def register_callbacks(app) -> None:
    """Register all Dash callbacks on the given app instance."""

    # ── 1. Header update (fast interval) ──────────────────────────────

    @app.callback(
        Output("header-meeting-select", "options"),
        Input("header-year-select", "value"),
    )
    def update_meeting_options(year):
        from stratos.ingestion.openf1_client import OpenF1Client
        import asyncio
        async def fetch():
            async with OpenF1Client() as client:
                meetings = await client.get_meetings(year=year)
                return [{"label": m["meeting_name"], "value": m["meeting_key"]} for m in meetings]
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            res = loop.run_until_complete(fetch())
            logger.debug("Fetched %d meetings for year %s", len(res), year)
            return res
        except Exception as e:
            logger.error("Error fetching meetings: %s", e)
            return []
        finally:
            loop.close()

    @app.callback(
        Output("header-session-select", "options"),
        Input("header-meeting-select", "value"),
    )
    def update_session_options(meeting_key):
        if not meeting_key: return []
        logger.debug("update_session_options triggered for meeting_key: %s (type: %s)", meeting_key, type(meeting_key))
        from stratos.ingestion.openf1_client import OpenF1Client
        import asyncio
        async def fetch():
            try:
                m_key = int(meeting_key)
            except:
                m_key = meeting_key
            async with OpenF1Client() as client:
                sessions = await client.get_sessions(meeting_key=m_key)
                return [{"label": f"{s.session_name}", "value": s.session_key} for s in sessions]
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            res = loop.run_until_complete(fetch())
            logger.debug("Fetched %d sessions for meeting %s", len(res), meeting_key)
            return res
        except Exception as e:
            logger.error("Error fetching sessions: %s", e)
            return []
        finally:
            loop.close()

    @app.callback(
        Output("store-session-key", "data"),
        Input("header-session-select", "value"),
        State("header-session-select", "options"),
        prevent_initial_call=True
    )
    def update_session_global(session_key, options):
        if not session_key: return no_update
        if _state_manager:
            # Heuristic for total laps based on session name
            label = ""
            for opt in options:
                if opt["value"] == session_key:
                    label = str(opt["label"]).lower()
                    break
            
            laps = 58 # Default
            if "sprint" in label: laps = 20
            elif "qualifying" in label: laps = 1
            elif "practice" in label: laps = 20
            
            _state_manager.reset(total_laps=laps)
            # If switching sessions, lap history is cleared inside reset()
        if _telemetry_stream:
            _telemetry_stream.switch_session(session_key)
        return session_key

    @app.callback(
        Output("header-lap", "children"),
        Output("header-flag", "children"),
        Output("header-weather", "children"),
        Input("interval-live", "n_intervals"),
    )
    def update_header(n):
        if _state_manager is None:
            raise PreventUpdate
        state = _state_manager.state
        lap_text = f"Lap {state.current_lap} / {state.total_laps}"
        flag = _flag_badge(state.track_flag)
        from dash import html
        weather_children = [
            html.Img(src="/assets/weather/thermometer.png", style={"height": "14px", "marginRight": "6px", "verticalAlign": "middle", "filter": "brightness(0.7)"}),
            html.Span(f"{state.track_temp:.0f}°C | {state.air_temp:.0f}°C", style={"verticalAlign": "middle", "marginRight": "12px"}),
        ]
        if state.rainfall:
            weather_children.extend([
                html.Img(src="/assets/weather/rain.png", style={"height": "14px", "marginRight": "6px", "verticalAlign": "middle"}),
                html.Span("Wet", style={"verticalAlign": "middle", "color": "#0093CC"})
            ])
        else:
            weather_children.extend([
                html.Img(src="/assets/weather/drop.png", style={"height": "14px", "marginRight": "6px", "verticalAlign": "middle", "filter": "brightness(0.7)"}),
                html.Span("Dry", style={"verticalAlign": "middle"})
            ])
        return lap_text, flag, weather_children

    @app.callback(
        Output("hud-driver-name", "children"),
        Output("hud-team-name", "children"),
        Output("hud-speed", "children"),
        Output("hud-gear", "children"),
        Output("hud-throttle", "value"),
        Output("hud-brake", "value"),
        Output("hud-drs", "children"),
        Output("hud-drs", "style"),
        Output("hud-rpm", "children"),
        Input("interval-live", "n_intervals"),
        State("store-focus-driver", "data"),
    )
    def update_driver_hud(n, focus_driver_num):
        if _state_manager is None or focus_driver_num is None:
            raise PreventUpdate
        
        state = _state_manager.state
        d = state.drivers.get(focus_driver_num)
        if not d:
            from dash import no_update
            return no_update, no_update, no_update, no_update, no_update, no_update, no_update, no_update, no_update

        # DRS Logic (OpenF1 style: 0/1/8/10/12/14)
        drs_text = "DRS OFF"
        drs_style = {"color": MUTED, "fontSize": "16px", "fontWeight": "700"}
        if d.drs in [10, 12, 14]: # Usually open
             drs_text = "DRS OPEN"
             drs_style["color"] = "#39B54A"
        elif d.drs in [1, 8]: # Available/Armed
             drs_text = "DRS READY"
             drs_style["color"] = "#FFF200"

        gear_val = d.n_gear if d.n_gear is not None else "-"
        if gear_val == 0: gear_val = "N"
        elif gear_val == 10: gear_val = "R"

        return (
            d.full_name or d.name_acronym or f"#{focus_driver_num}",
            d.team_name,
            f"{int(d.speed_kmh or 0)}",
            f"{gear_val}",
            d.throttle or 0,
            d.brake or 0,
            drs_text,
            drs_style,
            f"{int(d.rpm or 0)} RPM"
        )

    # ── 2. Race state store (fast interval) ───────────────────────────

    @app.callback(
        Output("store-race-state", "data"),
        Input("interval-live", "n_intervals"),
        Input("store-replay-time", "data"),
    )
    def refresh_race_state(n, replay_time):
        try:
            if _state_manager is None:
                raise PreventUpdate
            
            # Decide: Live or Replay
            if replay_time and replay_time.get("fixed"):
                # REPLAY MODE: Reconstruct state at offset %
                # For demo, session duration is unknown; we use event stream range
                with _state_manager._lock:
                    if not _state_manager._events:
                         state = _state_manager.state
                    else:
                         start_ts = _state_manager._events[0].timestamp
                         end_ts = _state_manager._events[-1].timestamp
                         duration = (end_ts - start_ts).total_seconds()
                         target_ts = start_ts + timedelta(seconds=duration * (replay_time["offset"] / 100.0))
                         state = _state_manager.get_state_at_time(target_ts)
            else:
                # LIVE MODE
                state = _state_manager.state

            # Serialise minimal state to JSON-compatible dict
            drivers = []
            for d in state.drivers_sorted():
                drivers.append({
                    "num": d.driver_number,
                    "name": d.name_acronym,
                    "full_name": d.full_name,
                    "pos": d.position,
                    "gap": d.gap_ahead,
                    "lap": d.current_lap,
                    "compound": d.stint.compound.value,
                    "stint_laps": d.stint.stint_laps,
                    "last_lap": d.last_lap_time,
                })
            return {
                "drivers": drivers,
                "current_lap": state.current_lap,
                "total_laps": state.total_laps,
                "circuit": state.circuit,
                "track_temp": state.track_temp,
                "flag": state.track_flag.value,
            }
        except Exception as e:
            logger.error("Error serialising race state: %s", e, exc_info=True)
            return no_update

    # ── 8. Replay Engine Callbacks ──────────────────────────────────────

    @app.callback(
        Output("store-replay-playing", "data"),
        Output("btn-replay-play", "children"),
        Input("btn-replay-play", "n_clicks"),
        State("store-replay-playing", "data"),
        prevent_initial_call=True
    )
    def toggle_replay_play(n, is_playing):
        from dash import html
        new_state = not is_playing
        icon = html.I(className="bi bi-pause-fill") if new_state else html.I(className="bi bi-play-fill")
        return new_state, icon

    @app.callback(
        Output("replay-slider", "value"),
        Input("interval-live", "n_intervals"),
        State("store-replay-playing", "data"),
        State("replay-slider", "value"),
        prevent_initial_call=True
    )
    def auto_advance_replay(n, is_playing, current_val):
        if not is_playing or current_val >= 100:
            return no_update
        return min(100, current_val + 2) # Advance 2% every interval

    @app.callback(
        Output("store-replay-time", "data"),
        Input("replay-slider", "value"),
    )
    def sync_replay_time(val):
        if val >= 100:
            return {"offset": 0, "fixed": False}
        return {"offset": val, "fixed": True}

    # ── 3. Live Race tab charts ────────────────────────────────────────

    @app.callback(
        Output("live-leaderboard", "children"),
        Output("chart-track-map", "figure"),
        Output("chart-event-timeline", "figure"),
        Output("store-focus-driver", "data"),
        Input("store-race-state", "data"),
        Input({"type": "leaderboard-row", "index": dash.ALL}, "n_clicks"),
        State("store-focus-driver", "data"),
    )
    def update_live_charts(data, n_clicks_list, current_focus):
        try:
            import dash
            from dash import html, ctx
            if _state_manager is None or _state_manager.state is None or data is None:
                return no_update, no_update, no_update, no_update
            
            # Determine focus driver change from click
            triggered = ctx.triggered_id
            new_focus = current_focus
            if triggered and isinstance(triggered, dict) and triggered.get("type") == "leaderboard-row":
                new_focus = triggered.get("index")

            state = _state_manager.state
            if new_focus is None and state.drivers:
                # Default to race leader
                new_focus = state.position_order[0] if state.position_order else list(state.drivers.keys())[0]
            
            # Build Leaderboard Rows
            rows = []
            img_map = {"SOFT": "soft", "MEDIUM": "medium", "HARD": "hard", "INTERMEDIATE": "intermediate", "WET": "wet"}
            
            for d in state.drivers_sorted():
                comp_key = d.stint.compound.value
                tyre_img = f"/assets/tyres/{img_map.get(comp_key, 'soft')}.png"
                is_focus = (d.driver_number == new_focus)
                
                rows.append(html.Div([
                    # Position
                    html.Span(f"{d.position:02d}", style={"width": "30px", "fontWeight": "bold", "color": RED if is_focus else "#888"}),
                    # Team accent
                    html.Div(style={"width": "4px", "height": "20px", "background": d.team_colour, "margin": "0 8px"}),
                    # Name
                    html.Span(d.name_acronym, style={"width": "50px", "fontWeight": "bold", "color": RED if is_focus else "#fff"}),
                    # Tyre
                    html.Img(src=tyre_img, style={"height": "14px", "margin": "0 8px"}),
                    # Stint
                    html.Span(f"L{d.stint.stint_laps}", style={"fontSize": "11px", "color": "#666", "width": "30px"}),
                    # Gap (only if not leader)
                    html.Span(f"+{d.gap_ahead:.1f}s" if d.position > 1 else "LEADER", 
                               style={"marginLeft": "auto", "fontSize": "11px", "color": RED if is_focus or d.position == 1 else "#888"}),
                ], 
                id={"type": "leaderboard-row", "index": d.driver_number},
                style={
                    "display": "flex", "alignItems": "center", "padding": "6px 12px",
                    "borderBottom": f"1px solid {BORDER}" if d.position < len(state.drivers) else "none",
                    "cursor": "pointer",
                    "background": "rgba(232, 0, 45, 0.1)" if is_focus else "transparent",
                    "borderLeft": f"4px solid {RED}" if is_focus else "none",
                }))

            track_fig = build_track_map(state)
            
            # Replay / Event Timeline
            start_time = None
            if _state_manager._bootstrap_info:
                # bootstrap_info is (session, drivers), session.date_start is what we want
                start_time = _state_manager._bootstrap_info[0].date_start
                
            timeline_fig = build_event_timeline(_state_manager.events, start_time=start_time)
            
            return rows, track_fig, timeline_fig, new_focus
        except Exception as e:
            logger.error("Error building live charts: %s", e, exc_info=True)
            return no_update, no_update, no_update, no_update
    # ── 4. Recommendation panel update (slow interval) ─────────────────

    @app.callback(
        Output("rec-driver-name", "children"),
        Output("rec-action-badge", "children"),
        Output("rec-pit-lap", "children"),
        Output("rec-pos-gain", "children"),
        Output("rec-traffic", "children"),
        Output("rec-undercut", "children"),
        Output("rec-sc", "children"),
        Output("rec-gain-prob", "children"),
        Output("rec-scenario", "children"),
        Output("rec-alternatives", "children"),
        Input("store-sim-results", "data"),
        Input("store-focus-driver", "data"),
    )
    def update_recommendation(data, focus_driver_num):
        from dash import html
        state = _state_manager.state if _state_manager else None
        
        driver_text = "SELECT DRIVER"
        if state and focus_driver_num and focus_driver_num in state.drivers:
            d = state.drivers[focus_driver_num]
            driver_text = f"{d.name_acronym} ({d.team_name})"
        elif state and state.drivers:
             # Default to race leader if nothing focused
             leader_num = state.position_order[0] if state.position_order else list(state.drivers.keys())[0]
             d = state.drivers[leader_num]
             driver_text = f"{d.name_acronym} ({d.team_name}) — LEADER"

        if not data:
            if not _last_recommendation:
                return (
                    driver_text,
                    html.Span("NO DATA", style={"background": "#444", "color": "#888", "padding": "4px 18px", "borderRadius": "6px", "fontWeight": "900", "fontSize": "18px"}),
                    "—", "—", "—", "—", "—", "—", "Awaiting simulation results...", None
                )
            r = _last_recommendation
        else:
            r = data

        action = r.get("action", "—")
        colour = "#E8002D" if action == "PIT" else "#39B54A"

        action_badge = html.Span(action, style={
            "background": colour, "color": "#fff",
            "padding": "4px 18px", "borderRadius": "6px",
            "fontWeight": "900", "fontSize": "18px", "letterSpacing": "0.1em",
        })

        pit_lap = html.Span(str(r.get("optimal_pit_lap", "—")), style={"color": "#fff", "fontWeight": "700", "fontSize": "20px"})
        pos_gain = html.Span(f"{r.get('expected_position_gain', 0):+.1f}", style={"color": colour, "fontWeight": "700", "fontSize": "20px"})
        
        traffic_col = {"Low": "#39B54A", "Medium": "#FFA500", "High": "#E8002D"}.get(r.get("traffic_risk", ""), "#888")
        traffic = html.Span(r.get("traffic_risk", "—"), style={"color": traffic_col, "fontWeight": "700", "fontSize": "20px"})
        
        undercut = html.Span(f"{r.get('undercut_success_probability', 0)*100:.0f}%", style={"color": "#fff", "fontWeight": "700", "fontSize": "20px"})
        sc = html.Span(f"{r.get('safety_car_probability', 0)*100:.0f}%", style={"color": "#FFF200", "fontWeight": "700", "fontSize": "20px"})
        gain_prob = html.Span(f"{r.get('position_gain_probability', 0)*100:.0f}%", style={"color": colour, "fontWeight": "700", "fontSize": "20px"})
        
        scenario = html.Div(["Strategy: ", _format_scenario_label(r.get('scenario_label', '—'))], style={"display": "flex", "alignItems": "center", "gap": "6px"})
        alts = r.get("alternatives", [])
        alt_div = html.Div([
            html.Div("Alternatives:", style={"color": "#666", "fontSize": "11px", "marginBottom": "4px"}),
            *[html.Div(["• ", _format_scenario_label(a)], style={"color": "#888", "fontSize": "12px", "display": "flex", "alignItems": "center", "gap": "4px", "marginBottom": "4px"}) for a in alts],
        ]) if alts else None

        return driver_text, action_badge, pit_lap, pos_gain, traffic, undercut, sc, gain_prob, scenario, alt_div

    # ── 5. Simulation driver dropdown population ───────────────────────

    @app.callback(
        Output("sim-driver-select", "options"),
        Input("store-race-state", "data"),
    )
    def populate_driver_dropdown(data):
        if not data:
            raise PreventUpdate
        opts = [
            {"label": f"#{d['num']} {d['full_name'] or d['name']}", "value": d["num"]}
            for d in data.get("drivers", [])
        ]
        return opts

    # ── 6. Run simulation on demand ────────────────────────────────────

    @app.callback(
        Output("chart-pos-hist", "figure"),
        Output("chart-strategy-compare", "figure"),
        Output("store-sim-results", "data"),
        Output("store-last-sim-lap", "data"),
        Output("sim-driver-select", "value"),
        Input("btn-run-sim", "n_clicks"),
        Input("interval-slow", "n_intervals"),
        Input("store-focus-driver", "data"),
        State("sim-driver-select", "value"),
        State("store-last-sim-lap", "data"),
        State("sim-trials-slider", "value"),
        prevent_initial_call=False,
    )
    def run_auto_simulation(n_clicks, n_intervals, focus_driver, manual_driver, last_lap, n_trials):
        from dash import ctx
        import dash
        if _state_manager is None:
            raise PreventUpdate
        
        triggered = ctx.triggered_id
        # Use focus_driver if triggered by click/interval, else manual
        target_driver = manual_driver
        if triggered in ["store-focus-driver", "interval-slow"] or triggered is None:
            target_driver = focus_driver or manual_driver
        
        if not target_driver:
            raise PreventUpdate
            
        state = _state_manager.state
        if state is None or target_driver not in state.drivers:
             return no_update, no_update, no_update, no_update, no_update

        # Only re-run if lap changed or driver changed or manual click
        if triggered != "btn-run-sim" and state.current_lap == last_lap and focus_driver == manual_driver:
             raise PreventUpdate

        try:
            # We are polling the async Agent environment.
            if _strategy_agent is None:
                return _empty_figure("Agent System starting..."), _empty_figure(""), {}, state.current_lap, target_driver
                
            # If the user explicitly clicked run, we issue a manual request to the agent
            if triggered == "btn-run-sim":
                import asyncio
                # Use the orchestrator's event loop to publish the request
                try:
                    loop = asyncio.get_event_loop()
                except Exception:
                    # In Dash thread, there might not be a running loop.
                    # We can use the orchestrator thread's loop if we could reach it,
                    # but for now since agents are running in another thread, we can queue it to that loop.
                    pass
                
                # A robust way is to push directly to SimulationAgent inbox if we are in thread-safe context
                # To keep it simple, we just find the orchestrator loop and run threadsafe
                from stratos.agents.base import Event
                for task in threading.enumerate():
                    if task.name == "agent-orchestrator":
                        # We trigger it via the global strategy agent's loop
                        pass
                
                # Hacky threadsafe trigger: push event directly to agent inbox
                import nest_asyncio
                nest_asyncio.apply()
                async def publish_req():
                    await _strategy_agent.publish(Event("STRATEGY_REQUEST", {"driver_number": target_driver, "n_trials": n_trials}))
                # Fire and forget
                threading.Thread(target=lambda: asyncio.run(publish_req())).start()
                return _empty_figure("Simulation Agent Queued..."), _empty_figure("Running Monte Carlo"), {}, state.current_lap, target_driver

            # Fetch result from StrategyAgent (populated via SIMULATION_RESULT -> STRATEGY_INSIGHTS_UPDATED)
            insight_payload = _strategy_agent.latest_insight.get(target_driver)
            
            if not insight_payload:
                # If no insight exists yet and we're naturally polling, request one implicitly
                if triggered == "interval-slow":
                    from stratos.agents.base import Event
                    import nest_asyncio
                    nest_asyncio.apply()
                    async def publish_implicit():
                        await _strategy_agent.publish(Event("STRATEGY_REQUEST", {"driver_number": target_driver, "n_trials": 200}))
                    threading.Thread(target=lambda: asyncio.run(publish_implicit())).start()

                return _empty_figure("Waiting for Agent computation..."), _empty_figure(""), {}, state.current_lap, target_driver

            # Result is ready from the Agent!
            rec_dict = insight_payload.get("recommendation", {})
            hist_fig = insight_payload.get("hist_fig", _empty_figure("No hist data"))
            comp_fig = insight_payload.get("compare_fig", _empty_figure("No compare data"))
            
            _last_recommendation.update(rec_dict)

            return hist_fig, comp_fig, rec_dict, state.current_lap, target_driver

        except Exception as exc:
            logger.error("Simulation error: %s", exc, exc_info=True)
            return _empty_figure(str(exc)), _empty_figure(""), {}, state.current_lap, target_driver

    # ── 7. Telemetry tab charts ────────────────────────────────────────

    @app.callback(
        Output("chart-lap-times", "figure"),
        Output("chart-stint-timeline", "figure"),
        Output("chart-deg-curves", "figure"),
        Input("store-race-state", "data"),
    )
    def update_telemetry_charts(data):
        try:
            if _state_manager is None or _state_manager.state is None or data is None:
                raise PreventUpdate
            state = _state_manager.state
            driver_names = {
                num: d.name_acronym or str(num)
                for num, d in state.drivers.items()
            }
            history = _state_manager.lap_time_history
            traffic = _state_manager.traffic_history
            lap_fig = build_lap_time_chart(history, driver_names, traffic_history=traffic)
            stint_fig = build_stint_timeline(state)
            deg_fig = build_degradation_chart(track_temp=state.track_temp)
            return lap_fig, stint_fig, deg_fig
        except Exception as e:
            logger.error("Error updating telemetry charts: %s", e, exc_info=True)
            return no_update, no_update, no_update
