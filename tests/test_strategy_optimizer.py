"""Tests for the strategy optimizer and recommendation builder."""
import pytest
from stratos.state.race_state import (
    RaceState, DriverState, DriverStint, TyreCompound
)
from stratos.simulation.race_simulator import RaceSimulator
from stratos.strategy.optimizer import StrategyOptimizer
from stratos.strategy.recommendation import build_recommendation


def _make_state(current_lap: int = 20) -> RaceState:
    state = RaceState(current_lap=current_lap, total_laps=57, circuit="bahrain")
    for i in range(1, 6):
        state.drivers[i] = DriverState(
            driver_number=i,
            position=i,
            gap_ahead=1.5 if i > 1 else 0.0,
            last_lap_time=95.0 + i * 0.1,
            stint=DriverStint(compound=TyreCompound.MEDIUM, stint_laps=10),
        )
    state.position_order = [1, 2, 3, 4, 5]
    return state


class TestStrategyOptimizer:
    def test_returns_nonempty_scores(self):
        state = _make_state()
        sim = RaceSimulator(state, seed=0)
        opt = StrategyOptimizer(sim, state)
        scores = opt.optimise(driver_number=1, n_trials=100)
        assert len(scores) > 0

    def test_scores_sorted_ascending(self):
        state = _make_state()
        sim = RaceSimulator(state, seed=0)
        opt = StrategyOptimizer(sim, state)
        scores = opt.optimise(driver_number=1, n_trials=100)
        for a, b in zip(scores, scores[1:]):
            assert a.composite_score <= b.composite_score

    def test_position_gain_prob_in_range(self):
        state = _make_state()
        sim = RaceSimulator(state, seed=1)
        opt = StrategyOptimizer(sim, state)
        scores = opt.optimise(driver_number=1, n_trials=100)
        for s in scores:
            assert 0.0 <= s.position_gain_prob <= 1.0
            assert 0.0 <= s.undercut_success_prob <= 1.0

    def test_traffic_risk_valid_label(self):
        state = _make_state()
        sim = RaceSimulator(state, seed=2)
        opt = StrategyOptimizer(sim, state)
        scores = opt.optimise(driver_number=1, n_trials=100)
        for s in scores:
            assert s.traffic_risk in {"Low", "Medium", "High"}

    def test_unknown_driver_returns_empty(self):
        state = _make_state()
        sim = RaceSimulator(state, seed=0)
        opt = StrategyOptimizer(sim, state)
        scores = opt.optimise(driver_number=99, n_trials=100)
        assert scores == []


class TestBuildRecommendation:
    def test_no_scores_returns_stay_out(self):
        rec = build_recommendation([], current_position=5)
        assert rec.action == "STAY OUT"

    def test_recommendation_fields_present(self):
        state = _make_state()
        sim = RaceSimulator(state, seed=0)
        opt = StrategyOptimizer(sim, state)
        scores = opt.optimise(driver_number=1, n_trials=200)
        rec = build_recommendation(scores, current_position=1)
        assert rec.action in {"PIT", "STAY OUT"}
        assert isinstance(rec.expected_position, float)
        assert isinstance(rec.position_gain_probability, float)
        assert isinstance(rec.alternatives, list)

    def test_to_dict_serializable(self):
        import json
        state = _make_state()
        sim = RaceSimulator(state, seed=0)
        opt = StrategyOptimizer(sim, state)
        scores = opt.optimise(driver_number=1, n_trials=200)
        rec = build_recommendation(scores, current_position=1)
        d = rec.to_dict()
        # Should be JSON serializable
        json.dumps(d)
