"""
Strategy Optimizer.

Generates candidate strategy scenarios, runs Monte Carlo simulations
for each, scores them, and returns the ranked list.

Strategy search space:
  - Pit windows: current_lap ± PIT_WINDOW_HALF_RANGE laps
  - Compounds: any compound that is realistically usable (soft/medium/hard)
  - Number of remaining stops: 0, 1, or 2
"""
from __future__ import annotations

import logging
import os

from stratos.models.tyre_degradation import Compound
from stratos.simulation.race_simulator import RaceSimulator, SimulationResult
from stratos.simulation.scenario import PitWindow, StrategyScenario
from stratos.strategy.evaluator import StrategyScore, evaluate

logger = logging.getLogger(__name__)

# Search window: evaluate pit laps (current + 1) to (current + half_range * 2)
PIT_WINDOW_HALF_RANGE: int = 8

# Simulation count per strategy (can be overridden via env)
SIM_COUNT: int = int(os.getenv("SIM_COUNT", "2500"))

# Compounds to evaluate for the next stint
NEXT_STINT_COMPOUNDS = [Compound.SOFT, Compound.MEDIUM, Compound.HARD]


class StrategyOptimizer:
    """
    Generates and evaluates all viable pit strategies for a given driver.

    Usage::

        optimizer = StrategyOptimizer(simulator, race_state)
        ranked = optimizer.optimise(driver_number=1, n_trials=10_000)
        best = ranked[0]
    """

    def __init__(self, simulator: RaceSimulator, race_state) -> None:
        self._sim = simulator
        self._state = race_state

    def optimise(
        self,
        driver_number: int,
        n_trials: int = SIM_COUNT,
        rival_pit_lap: int | None = None,
    ) -> list[StrategyScore]:
        """
        Evaluate all strategy candidates for a given driver.

        Returns a list of StrategyScore objects ranked best-first
        (lowest composite_score = best).
        """
        driver = self._state.drivers.get(driver_number)
        if driver is None or driver.driver_number < 1:
            return []

        scenarios = self._generate_scenarios(driver_number, driver)
        logger.info(
            "Optimising %d scenarios for driver %d (%d trials each)",
            len(scenarios), driver_number, n_trials,
        )

        results: list[SimulationResult] = self._sim.compare(
            scenarios,
            n_trials=n_trials,
            baseline_position=driver.position or 10,
        )

        scores = [
            evaluate(
                result=res,
                current_position=driver.position or 10,
                rival_pit_lap=rival_pit_lap,
                planned_pit_lap=scen.next_pit.pit_lap if scen.next_pit else None,
            )
            for res, scen in zip(results, scenarios)
        ]

        # Sort by composite score (ascending = better)
        scores.sort(key=lambda s: s.composite_score)
        return scores

    # ------------------------------------------------------------------

    def _generate_scenarios(
        self,
        driver_number: int,
        driver,
    ) -> list[StrategyScenario]:
        """Build the search space of candidate strategies."""
        total_laps = self._state.total_laps
        current_lap = self._state.current_lap
        circuit = self._state.circuit
        current_compound = Compound(driver.stint.compound.value)
        stint_laps = driver.stint.stint_laps

        scenarios: list[StrategyScenario] = []
        laps_remaining = total_laps - current_lap

        # ── Option A: Stay out (no more stops) ─────────────────────────
        if laps_remaining <= PIT_WINDOW_HALF_RANGE * 2:
            scenarios.append(
                StrategyScenario(
                    driver_number=driver_number,
                    current_lap=current_lap,
                    current_stint_laps=stint_laps,
                    starting_compound=current_compound,
                    pit_windows=[],
                    total_race_laps=total_laps,
                    circuit=circuit,
                )
            )

        # ── Option B: One-stop – various pit laps + compounds ──────────
        earliest_pit = current_lap + 2
        latest_pit = min(total_laps - 5, current_lap + PIT_WINDOW_HALF_RANGE * 2)

        for pit_lap in range(earliest_pit, latest_pit + 1, 2):
            for next_compound in NEXT_STINT_COMPOUNDS:
                if next_compound == current_compound and stint_laps < 5:
                    continue  # avoid silly same-compound very-early pit
                scenarios.append(
                    StrategyScenario(
                        driver_number=driver_number,
                        current_lap=current_lap,
                        current_stint_laps=stint_laps,
                        starting_compound=current_compound,
                        pit_windows=[PitWindow(pit_lap=pit_lap, new_compound=next_compound)],
                        total_race_laps=total_laps,
                        circuit=circuit,
                    )
                )

        # ── Option C: Two-stop (only if laps_remaining > 25) ───────────
        if laps_remaining > 25:
            for first_pit in range(earliest_pit, current_lap + PIT_WINDOW_HALF_RANGE + 1, 3):
                for second_pit in range(first_pit + 10, latest_pit + 1, 3):
                    for c1 in [Compound.MEDIUM, Compound.HARD]:
                        for c2 in [Compound.SOFT, Compound.MEDIUM]:
                            scenarios.append(
                                StrategyScenario(
                                    driver_number=driver_number,
                                    current_lap=current_lap,
                                    current_stint_laps=stint_laps,
                                    starting_compound=current_compound,
                                    pit_windows=[
                                        PitWindow(pit_lap=first_pit, new_compound=c1),
                                        PitWindow(pit_lap=second_pit, new_compound=c2),
                                    ],
                                    total_race_laps=total_laps,
                                    circuit=circuit,
                                )
                            )

        logger.debug("Generated %d candidate scenarios.", len(scenarios))
        return scenarios
