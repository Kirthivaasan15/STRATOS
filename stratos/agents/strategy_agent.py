from __future__ import annotations

import asyncio
import logging

from stratos.agents.base import BaseAgent, Event

logger = logging.getLogger(__name__)

class StrategyAgent(BaseAgent):
    """
    Subscribes to SIMULATION_RESULTs and TRACK_STATUS changes.
    Issues ACTION_COMMAND events (PIT or STAY).
    """
    def __init__(self, name: str):
        super().__init__(name)
        self.latest_insight: dict[int, dict] = {} # driver_num -> latest rec payload
        self.subscribe("SIMULATION_RESULT", self._handle_sim_result)
        self.subscribe("STATE_UPDATED", self._handle_state_updated)

    async def _handle_sim_result(self, event: Event):
        driver_num = event.payload.get("driver_number")
        rec = event.payload.get("recommendation")
        if driver_num and rec:
            self.latest_insight[driver_num] = rec
            logger.info(f"[{self.name}] New strategy computed for driver {driver_num}: {rec.get('action')}")
            # Broadcast the updated insight so UI can pick it up
            await self.publish(Event(topic="STRATEGY_INSIGHTS_UPDATED", payload={"insights": self.latest_insight}))

    async def _handle_state_updated(self, event: Event):
        # Trigger an automatic simulation request for a specific target if needed,
        # or just wait for the UI to trigger it
        pass
