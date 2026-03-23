"""
STRATOS Dashboard entry point.

Starts the background telemetry polling loop and launches
the Plotly Dash server.

Run with::

    python -m stratos.dashboard.app
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading

import dash
import dash_bootstrap_components as dbc
from dotenv import load_dotenv

from stratos.dashboard.layout import layout as build_layout
from stratos.dashboard import callbacks as cb_module
from stratos.state.state_manager import StateManager

load_dotenv()
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger(__name__)

HOST = os.getenv("DASH_HOST", "127.0.0.1")
PORT = int(os.getenv("DASH_PORT", "8050"))
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL_SECONDS", "3"))


# ─── App singleton ─────────────────────────────────────────────────────────────

app = dash.Dash(
    __name__,
    external_stylesheets=[
        dbc.themes.DARKLY,
        "https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css",
        "https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;800;900&family=JetBrains+Mono:wght@400;700&display=swap",
    ],
    suppress_callback_exceptions=True,
    title="STRATOS · F1 Strategy",
    update_title=None,
)
app.layout = build_layout()

# ─── State manager & callback wiring ──────────────────────────────────────────

DB_PATH = os.path.join(os.getcwd(), "stratos.db")
_state_manager = StateManager(total_laps=58, db_path=DB_PATH)
cb_module.set_state_manager(_state_manager)
cb_module.register_callbacks(app)


# ─── Background telemetry polling ─────────────────────────────────────────────

def _lap_time_hook(driver_number: int, lap_time: float, in_traffic: bool = False) -> None:
    """Bridge StateManager lap events to the callback lap-time history."""
    cb_module.record_lap_time(driver_number, lap_time, in_traffic=in_traffic)


def _run_agent_orchestrator() -> None:
    """Entry point for the background Multi-Agent System thread."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    from stratos.agents import AgentOrchestrator, TelemetryAgent, SimulationAgent, StrategyAgent
    
    orchestrator = AgentOrchestrator()
    tel_agent = TelemetryAgent("TelemetryAgent", _state_manager, session_key=os.getenv("SESSION_KEY", "latest"))
    sim_agent = SimulationAgent("SimulationAgent", _state_manager)
    strat_agent = StrategyAgent("StrategyAgent")
    
    # Expose strategy agent globally for dashboard callbacks
    cb_module.set_strategy_agent(strat_agent)
    
    orchestrator.register_agent(tel_agent)
    orchestrator.register_agent(sim_agent)
    orchestrator.register_agent(strat_agent)
    
    # We also might want to run demo injects if OpenF1 fails to bootstrap in TelemetryAgent,
    # but for now we leave it simple.
    
    logger.info("Multi-Agent System Orchestrator started.")
    loop.run_forever()


# ─── Demo / fallback state ─────────────────────────────────────────────────────

def _inject_demo_state() -> None:
    """
    Populate the race state with representative demo data when no
    live session is available. Useful for development and testing.
    """
    import random
    from datetime import datetime
    from stratos.state.race_state import DriverState, DriverStint, RaceState, TyreCompound

    demo_drivers = [
        (1, "VER", "Red Bull Racing", "#3671C6"),
        (11, "PER", "Red Bull Racing", "#3671C6"),
        (16, "LEC", "Ferrari", "#E8002D"),
        (55, "SAI", "Ferrari", "#E8002D"),
        (44, "HAM", "Mercedes", "#27F4D2"),
        (63, "RUS", "Mercedes", "#27F4D2"),
        (4,  "NOR", "McLaren", "#FF8000"),
        (81, "PIA", "McLaren", "#FF8000"),
        (14, "ALO", "Aston Martin", "#358C75"),
        (18, "STR", "Aston Martin", "#358C75"),
        (10, "GAS", "Alpine", "#0093CC"),
        (31, "OCO", "Alpine", "#0093CC"),
        (77, "BOT", "Alfa Romeo", "#C92D4B"),
        (24, "ZHO", "Alfa Romeo", "#C92D4B"),
        (20, "MAG", "Haas", "#B6BABD"),
        (27, "HUL", "Haas", "#B6BABD"),
        (3,  "RIC", "AlphaTauri", "#5E8FAA"),
        (22, "TSU", "AlphaTauri", "#5E8FAA"),
        (2,  "SAR", "Williams", "#37BEDD"),
        (23, "ALB", "Williams", "#37BEDD"),
    ]

    compounds = [TyreCompound.SOFT, TyreCompound.MEDIUM, TyreCompound.HARD]

    with _state_manager._lock:
        s = _state_manager._state
        s.session_name = "DEMO – 2024 Bahrain Grand Prix"
        s.circuit = "Bahrain"
        s.total_laps = 57
        s.current_lap = 18
        s.laps_remaining = 39
        s.track_temp = 46.0
        s.air_temp = 30.0

        # Inject demo track map (simplified rectangle for visual testing)
        s.track_map_coords = [
            (0, 0), (2000, 0), (2400, 400), (2400, 1000), (2000, 1400), 
            (0, 1400), (-400, 1000), (-400, 400), (0, 0)
        ]

        for pos, (num, acronym, team, colour) in enumerate(demo_drivers, start=1):
            rng = random.Random(num)
            compound = rng.choice(compounds)
            stint_laps = rng.randint(5, 18)
            last_lap = 95.0 + rng.uniform(-1.5, 3.0) + pos * 0.1
            gap_ahead = 0.0 if pos == 1 else rng.uniform(0.3, 5.0)

            # Assign a demo location on the track
            track_idx = (pos * 2) % len(s.track_map_coords)
            tx, ty = s.track_map_coords[track_idx]

            s.drivers[num] = DriverState(
                driver_number=num,
                name_acronym=acronym,
                team_name=team,
                team_colour=colour,
                position=pos,
                gap_ahead=gap_ahead,
                last_lap_time=last_lap,
                best_lap_time=last_lap - rng.uniform(0.1, 0.8),
                current_lap=18,
                stint=DriverStint(compound=compound, stint_laps=stint_laps),
                pit_count=rng.randint(0, 1),
                x=tx + rng.randint(-50, 50),
                y=ty + rng.randint(-50, 50),
            )

            # Inject some demo lap times via the thread-safe StateManager API
            if num in [1, 16, 44, 4]:
                for t in [last_lap + rng.gauss(0, 0.3) for _ in range(18)]:
                    _state_manager.record_lap_time(num, t)

        s.position_order = [num for _, (num, *_) in enumerate(demo_drivers)]

    logger.info("Demo race state injected (18 laps into Bahrain GP).")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    logger.info("Starting STRATOS – F1 Strategy Engine")

    # Start background agent orchestrator thread
    t = threading.Thread(target=_run_agent_orchestrator, daemon=True, name="agent-orchestrator")
    t.start()
    logger.info("Agent Orchestrator thread started.")

    # Launch Dash server
    logger.info("Dashboard starting at http://%s:%d (Press Ctrl+C to stop)", HOST, PORT)
    try:
        app.run(host=HOST, port=PORT, debug=False)
    except KeyboardInterrupt:
        logger.info("STRATOS server shutting down...")


if __name__ == "__main__":
    main()
