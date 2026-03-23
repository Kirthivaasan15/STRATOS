from __future__ import annotations

import asyncio
import logging

from stratos.agents.base import BaseAgent, Event
from stratos.state.state_manager import StateManager
from stratos.simulation.race_simulator import RaceSimulator
from stratos.strategy.optimizer import StrategyOptimizer
from stratos.strategy.recommendation import build_recommendation
from stratos.dashboard.visualizations import build_position_histogram, build_strategy_comparison

logger = logging.getLogger(__name__)

class SimulationAgent(BaseAgent):
    """
    Listens for STRATEGY_REQUEST events, generates Monte Carlo rollouts natively,
    and publishes SIMULATION_RESULT events.
    """
    def __init__(self, name: str, state_manager: StateManager):
        super().__init__(name)
        self.state_manager = state_manager
        self.subscribe("STRATEGY_REQUEST", self._handle_strategy_request)
        
    async def _handle_strategy_request(self, event: Event):
        payload = event.payload
        target_driver = payload.get("driver_number")
        n_trials = payload.get("n_trials", 1000)
        
        state = self.state_manager.state
        if state is None or target_driver not in state.drivers:
             return
             
        logger.info(f"[{self.name}] Running Monte Carlo simulation for driver {target_driver} (trials: {n_trials})")
        
        # Async-friendly wrapping for CPU bound task
        # In a strict production env you might offload to a ProcessPoolExecutor
        loop = asyncio.get_event_loop()
        
        def run_sim():
            sim = RaceSimulator(state)
            opt = StrategyOptimizer(sim, state)
            return opt.optimise(target_driver, n_trials=n_trials)
            
        scores = await loop.run_in_executor(None, run_sim)
        
        if scores:
            rec = build_recommendation(scores, state.drivers[target_driver].position)
            
            best = scores[0]
            # Must return the figure dict, not the go.Figure object itself for generic serialization, but Dash takes dicts natively anyway
            hist_fig = build_position_histogram(best.result.position_samples, best.scenario_label)
            
            top4 = scores[:4]
            compare_fig = build_strategy_comparison(
                labels=[s.scenario_label for s in top4],
                mean_positions=[s.expected_position for s in top4],
                p10=[s.result.position_p10 for s in top4],
                p90=[s.result.position_p90 for s in top4],
            )
            
            payload = {
                "driver_number": target_driver,
                "recommendation": rec.to_dict(),
                "hist_fig": hist_fig,
                "compare_fig": compare_fig
            }
            await self.publish(Event(topic="SIMULATION_RESULT", payload=payload))
        else:
            logger.warning(f"[{self.name}] Simulation returned empty scores.")
