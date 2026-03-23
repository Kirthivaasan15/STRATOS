from __future__ import annotations

import asyncio
import logging
from typing import Any

from stratos.agents.base import BaseAgent, Event
from stratos.ingestion.openf1_client import OpenF1Client
from stratos.state.state_manager import StateManager

logger = logging.getLogger(__name__)

class TelemetryAgent(BaseAgent):
    """
    Ingests live data from the OpenF1 network and normalizes it.
    Instead of broadcasting raw data, it synchronizes with the `StateManager`.
    After a successful polling cycle, it issues a `STATE_UPDATED` event.
    """
    def __init__(self, name: str, state_manager: StateManager, session_key: str | int = "latest"):
        super().__init__(name)
        self.state_manager = state_manager
        self.session_key = session_key
        self.client = OpenF1Client()
        self._poll_task: asyncio.Task | None = None

    def start(self):
        super().start()
        if self._poll_task is None:
            self._poll_task = asyncio.create_task(self._telemetry_loop())

    def stop(self):
        super().stop()
        if self._poll_task:
            self._poll_task.cancel()
            self._poll_task = None
        
        # Cleanup client
        asyncio.create_task(self.client.close())

    async def _telemetry_loop(self):
        logger.info(f"[{self.name}] Connecting to OpenF1 (Session: {self.session_key})...")
        
        # Bootstrap
        try:
            session, drivers = await self.client.bootstrap_session(self.session_key)
            self.state_manager.bootstrap_session(session, drivers)
            logger.info(f"[{self.name}] Bootstrapped {len(drivers)} drivers.")
        except Exception as e:
            logger.error(f"[{self.name}] Bootstrap failed: {e}")
            return

        last_ts = session.date_start
        
        while True:
            try:
                state = self.state_manager.state
                
                # Fetch recent telemetry
                # Instead of full updates every time, we get position, intervals, etc.
                pos_data = await self.client.fetch_position_data(self.session_key, last_ts)
                int_data = await self.client.fetch_intervals(self.session_key, last_ts)
                pit_data = await self.client.fetch_pit_stops(self.session_key)
                lap_data = await self.client.fetch_laps(self.session_key, last_ts)
                # car_data = await self.client.fetch_car_data(self.session_key, last_ts) # omitted for core strategy
                
                updated = False
                
                if pos_data:
                    for d in pos_data:
                        self.state_manager.update_position(d.driver_number, d.position, d.date)
                    updated = True
                    last_ts = max(last_ts, pos_data[-1].date)
                
                if int_data:
                    for d in int_data:
                        self.state_manager.update_interval(d.driver_number, d.gap_to_leader, d.interval, d.date)
                
                if pit_data:
                    for d in pit_data:
                        self.state_manager.update_pit(d.driver_number, d.date)
                        
                if lap_data:
                    for d in lap_data:
                        self.state_manager.update_lap(d.driver_number, d.lap_number, d.lap_duration, d.date)
                        
                if updated:
                    # Broadcast that the state has progressed
                    await self.publish(Event(topic="STATE_UPDATED", payload={"current_lap": self.state_manager.state.current_lap}))
                
                await asyncio.sleep(3.0) # 3-second cycle
            
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[{self.name}] Polling error: {e}")
                await asyncio.sleep(5.0) # Backoff
