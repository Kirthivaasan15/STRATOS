"""
Strategy Evaluator.

Scores a single StrategyScenario using simulation results and
produces a set of interpretable metrics.
"""
from __future__ import annotations

from dataclasses import dataclass

from stratos.simulation.race_simulator import SimulationResult


@dataclass
class StrategyScore:
    """Scored result for one strategy scenario."""
    scenario_label: str
    expected_position: float
    position_gain_prob: float        # P(finishing better than now)
    undercut_success_prob: float     # P(pitting before rival & emerging ahead)
    traffic_risk: str                # "Low" / "Medium" / "High"
    sc_probability: float            # P(≥1 SC in remaining laps)
    composite_score: float           # lower = better (used for ranking)
    result: SimulationResult


def evaluate(
    result: SimulationResult,
    current_position: int = 10,
    rival_pit_lap: int | None = None,
    planned_pit_lap: int | None = None,
) -> StrategyScore:
    """
    Compute interpretable metrics from a SimulationResult.

    Args:
        result: Output from RaceSimulator.run().
        current_position: Driver's position at simulation start.
        rival_pit_lap: When the immediate rival ahead plans to pit (for undercut calc).
        planned_pit_lap: The pit lap in this strategy (for undercut timing).

    Returns:
        StrategyScore with all metrics.
    """
    # Traffic risk bucketing
    if result.traffic_risk_score < 0.25:
        traffic_label = "Low"
    elif result.traffic_risk_score < 0.55:
        traffic_label = "Medium"
    else:
        traffic_label = "High"

    # Undercut success probability
    if rival_pit_lap is not None and planned_pit_lap is not None:
        lap_advantage = rival_pit_lap - planned_pit_lap
        # Simplified model: each lap of undercut advantage ~15% success boost
        base_undercut = 0.35 + min(0.45, max(0.0, lap_advantage * 0.12))
        undercut_prob = base_undercut * result.position_gain_probability
    else:
        undercut_prob = result.position_gain_probability * 0.5

    undercut_prob = min(0.95, max(0.0, undercut_prob))

    # Composite score: penalise high median position and low gain probability
    # Lower score = better strategy
    composite = (
        result.position_p50
        - result.position_gain_probability * 2.0  # reward gain probability
        + result.traffic_risk_score * 1.5          # penalise traffic
    )

    return StrategyScore(
        scenario_label=result.scenario_label,
        expected_position=result.position_mean,
        position_gain_prob=result.position_gain_probability,
        undercut_success_prob=undercut_prob,
        traffic_risk=traffic_label,
        sc_probability=result.sc_probability,
        composite_score=composite,
        result=result,
    )
