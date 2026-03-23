"""
Background telemetry polling loop.

Polls the OpenF1 API every POLL_INTERVAL_SECONDS and feeds
updates into the shared StateManager.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time

from dotenv import load_dotenv

from stratos.ingestion.openf1_client import OpenF1Client
from stratos.ingestion.schemas import (
    LapData,
    PitEvent,
    PositionSnapshot,
    LocationSnapshot,
    TrackStatus,
    WeatherSnapshot,
    CarTelemetry,
)

load_dotenv()

logger = logging.getLogger(__name__)

POLL_INTERVAL = float(os.getenv("POLL_INTERVAL_SECONDS", "10"))


class TelemetryStream:
    """
    Continuous polling loop that ingests live OpenF1 data.

    Designed to be started as an asyncio background task::

        stream = TelemetryStream(state_manager)
        asyncio.create_task(stream.run())

    The *state_manager* object must expose an ``update(...)`` coroutine /
    method matching the signature used in ``_dispatch``.
    """

    def __init__(self, state_manager, session_key: int | str = "latest") -> None:
        self._state_manager = state_manager
        self._session_key = session_key
        self._running = False
        self._last_lap: dict[int, int] = {}         # driver_number → last seen lap
        self._last_pit: dict[int, int] = {}         # driver_number → last seen pit lap
        self._active_session: int | str | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(self) -> None:
        """Start polling loop. Runs until ``stop()`` is called."""
        self._running = True
        logger.info(
            "TelemetryStream started (session=%s, interval=%.1fs)",
            self._session_key,
            POLL_INTERVAL,
        )
        async with OpenF1Client() as client:
            while self._running:
                # Reset caches if session changed
                if getattr(self, "_active_session", None) != self._session_key:
                    self._last_lap = {}
                    self._last_pit = {}
                    self._active_session = self._session_key

                tick_start = time.monotonic()
                try:
                    await self._poll(client)
                except Exception as exc:  # noqa: BLE001
                    logger.error("Poll cycle error: %s", exc, exc_info=True)

                elapsed = time.monotonic() - tick_start
                sleep_time = max(0.0, POLL_INTERVAL - elapsed)
                await asyncio.sleep(sleep_time)

    def stop(self) -> None:
        """Signal the polling loop to stop after the current cycle."""
        self._running = False
        logger.info("TelemetryStream stop requested.")

    def switch_session(self, session_key: int | str) -> None:
        """Update the session key to poll."""
        self._session_key = session_key
        logger.info("TelemetryStream switched to session: %s", session_key)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _poll(self, client: OpenF1Client) -> None:
        """Single poll cycle – fetch all endpoints with slight staggering."""
        # Fetch sequentially or in small groups to avoid triggering 429
        laps = await client.get_laps(session_key=self._session_key)
        await asyncio.sleep(0.5)
        positions = await client.get_positions(session_key=self._session_key)
        await asyncio.sleep(0.5)
        pits = await client.get_pit_stops(session_key=self._session_key)
        await asyncio.sleep(0.5)
        weather = await client.get_weather(session_key=self._session_key)
        await asyncio.sleep(0.5)
        track = await client.get_track_status(session_key=self._session_key)
        await asyncio.sleep(0.5)
        
        # OpenF1 /location often requires a driver_number or a specific filter to avoid 422.
        # We fetch for a reference driver (e.g. #1 or #44) to get the track layout.
        ref_drivers = [1, 44, 63, 4, 16]
        locations = []
        
        # 1. Try to get positions for map initialization if needed
        state = self._state_manager.state
        if not state.track_map_coords:
            for drv in ref_drivers:
                locs = await client.get_locations(session_key=self._session_key, driver_number=drv)
                if locs and len(locs) > 300:
                    logger.info("Initializing track map using driver %d (%d points)", drv, len(locs))
                    # Extract a representative lap by finding a full loop.
                    # As a simpler but better heuristic: take the last ~1000 points.
                    raw_coords = [(l.x, l.y) for l in locs]
                    
                    # Take up to 1200 points from the middle/end
                    count = len(raw_coords)
                    start_idx = max(0, count - 1200)
                    full_coords = raw_coords[start_idx:]
                    
                    self._state_manager.set_track_map(full_coords)
                    break
                await asyncio.sleep(0.1)
        
        # 2. Get latest location and car data for all active drivers
        active_nums = state.position_order[:20] if state.position_order else ref_drivers
        car_telemetry = []
        for drv in active_nums:
            l = await client.get_locations(session_key=self._session_key, driver_number=drv)
            if l: locations.append(l[-1])
            await asyncio.sleep(0.05)
            c = await client.get_car_data(session_key=self._session_key, driver_number=drv)
            if c: car_telemetry.append(c[-1])
            await asyncio.sleep(0.05)

        await self._dispatch(laps, positions, pits, weather, track, locations, car_telemetry)

    async def _dispatch(
        self,
        laps: list[LapData],
        positions: list[PositionSnapshot],
        pits: list[PitEvent],
        weather: list[WeatherSnapshot],
        track: list[TrackStatus],
        locations: list[LocationSnapshot],
        car_telemetry: list[CarTelemetry],
    ) -> None:
        """Push fetched telemetry into the state manager."""
        mgr = self._state_manager

        # Car Telemetry - latest per driver
        latest_car: dict[int, CarTelemetry] = {}
        for c in car_telemetry:
            prev = latest_car.get(c.driver_number)
            if prev is None or c.date > prev.date:
                latest_car[c.driver_number] = c
        for snap in latest_car.values():
            mgr.update_car_data(snap)

        # Positions – send latest snapshot per driver
        latest_pos: dict[int, PositionSnapshot] = {}
        for p in positions:
            prev = latest_pos.get(p.driver_number)
            if prev is None or p.date > prev.date:
                latest_pos[p.driver_number] = p
        for snap in latest_pos.values():
            mgr.update_position(snap)

        # Laps – only new laps (deduplication by lap_number)
        for lap in laps:
            prev_lap = self._last_lap.get(lap.driver_number, 0)
            if lap.lap_number > prev_lap:
                self._last_lap[lap.driver_number] = lap.lap_number
                mgr.update_lap(lap)

        # Pit events
        for pit in pits:
            prev_pit_lap = self._last_pit.get(pit.driver_number, -1)
            if pit.lap_number != prev_pit_lap:
                self._last_pit[pit.driver_number] = pit.lap_number
                mgr.update_pit(pit)

        # Weather – most recent record
        if weather:
            latest_w = max(weather, key=lambda w: w.date)
            mgr.update_weather(latest_w)

        # Track status – most recent
        if track:
            latest_t = max(track, key=lambda t: t.date)
            mgr.update_track_status(latest_t)

        # Locations – latest per driver
        latest_loc: dict[int, LocationSnapshot] = {}
        for l in locations:
            prev = latest_loc.get(l.driver_number)
            if prev is None or l.date > prev.date:
                latest_loc[l.driver_number] = l
        for snap in latest_loc.values():
            mgr.update_location(snap)

        # ─── RECALCULATE GAPS ────────────────────
        mgr.recalculate_gaps()

        logger.info(
            "Telemetry Update: %d laps, %d positions, %d pits, weather=%s, track=%s",
            len(laps),
            len(positions),
            len(pits),
            "OK" if weather else "N/A",
            "OK" if track else "N/A",
        )
