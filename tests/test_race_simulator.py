"""Tests for the Monte Carlo race simulator."""
import pytest
import numpy as np
from stratos.simulation.race_simulator import RaceSimulator, SimulationResult
from stratos.simulation.scenario import StrategyScenario, PitWindow
from stratos.models.tyre_degradation import Compound
from stratos.state.race_state import (
    RaceState, DriverState, DriverStint, TyreCompound
)


def _make_state(n_drivers: int = 5, current_lap: int = 20, total_laps: int = 57) -> RaceState:
    """Build a minimal RaceState for testing."""
    state = RaceState(
        current_lap=current_lap,
        total_laps=total_laps,
        circuit="bahrain",
    )
    for i in range(1, n_drivers + 1):
        state.drivers[i] = DriverState(
            driver_number=i,
            position=i,
            gap_ahead=1.5 if i > 1 else 0.0,
            gap_to_leader=i * 3.0,
            last_lap_time=95.0 + i * 0.1,
            stint=DriverStint(compound=TyreCompound.MEDIUM, stint_laps=10),
        )
    state.position_order = list(range(1, n_drivers + 1))
    return state


class TestRaceSimulator:
    def setup_method(self):
        self.state = _make_state()

    def test_returns_simulation_result(self):
        sim = RaceSimulator(self.state, seed=42)
        scenario = StrategyScenario(
            driver_number=1,
            current_lap=20,
            current_stint_laps=10,
            starting_compound=Compound.MEDIUM,
            pit_windows=[PitWindow(pit_lap=30, new_compound=Compound.HARD)],
            total_race_laps=57,
            circuit="bahrain",
        )
        result = sim.run(scenario, n_trials=500)
        assert isinstance(result, SimulationResult)

    def test_position_within_valid_range(self):
        sim = RaceSimulator(self.state, seed=42)
        scenario = StrategyScenario(
            driver_number=1, current_lap=20, current_stint_laps=10,
            starting_compound=Compound.MEDIUM, pit_windows=[], total_race_laps=57,
        )
        result = sim.run(scenario, n_trials=500)
        assert 1.0 <= result.position_mean <= 20.0
        assert result.position_p10 <= result.position_p50 <= result.position_p90

    def test_has_n_samples(self):
        sim = RaceSimulator(self.state, seed=1)
        scenario = StrategyScenario(
            driver_number=1, current_lap=20, current_stint_laps=10,
            starting_compound=Compound.MEDIUM, pit_windows=[], total_race_laps=57,
        )
        result = sim.run(scenario, n_trials=200)
        assert len(result.position_samples) == 200
        assert len(result.time_samples) == 200

    def test_total_time_positive(self):
        sim = RaceSimulator(self.state, seed=7)
        scenario = StrategyScenario(
            driver_number=1, current_lap=20, current_stint_laps=10,
            starting_compound=Compound.SOFT, pit_windows=[], total_race_laps=57,
        )
        result = sim.run(scenario, n_trials=100)
        assert result.total_time_mean > 0.0

    def test_position_gain_probability_in_range(self):
        sim = RaceSimulator(self.state, seed=3)
        scenario = StrategyScenario(
            driver_number=1, current_lap=20, current_stint_laps=10,
            starting_compound=Compound.MEDIUM,
            pit_windows=[PitWindow(pit_lap=25, new_compound=Compound.SOFT)],
            total_race_laps=57,
        )
        result = sim.run(scenario, n_trials=300, baseline_position=5)
        assert 0.0 <= result.position_gain_probability <= 1.0

    def test_compare_returns_multiple_results(self):
        sim = RaceSimulator(self.state, seed=5)
        scenarios = [
            StrategyScenario(1, 20, 10, Compound.MEDIUM,
                             [PitWindow(pit_lap=25, new_compound=Compound.HARD)], 57, "bahrain"),
            StrategyScenario(1, 20, 10, Compound.MEDIUM,
                             [PitWindow(pit_lap=30, new_compound=Compound.HARD)], 57, "bahrain"),
        ]
        results = sim.compare(scenarios, n_trials=200)
        assert len(results) == 2
