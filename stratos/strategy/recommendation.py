"""
Strategy Recommendation.

Serialises the best StrategyScore into a structured recommendation
object, ready for display on the dashboard or consumption by consumers.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional

from stratos.strategy.evaluator import StrategyScore


@dataclass
class StrategyRecommendation:
    """
    The output recommendation from the STRATOS strategy engine.

    Compatible with JSON serialisation via ``to_dict()``.
    """
    action: str                          # "PIT" | "STAY OUT"
    scenario_label: str
    optimal_pit_lap: Optional[int]       # None if action = STAY OUT
    expected_position: float
    expected_position_gain: float        # positive = improvement
    position_gain_probability: float     # 0–1
    undercut_success_probability: float  # 0–1
    traffic_risk: str                    # "Low" | "Medium" | "High"
    safety_car_probability: float        # 0–1
    composite_score: float
    alternatives: list[str]              # labels of next-best strategies

    def to_dict(self) -> dict:
        return asdict(self)

    def pretty(self) -> str:
        """Human-readable summary for logging / CLI output."""
        pit_line = (
            f"Optimal Pit Lap:            {self.optimal_pit_lap}"
            if self.optimal_pit_lap
            else "Action:                     STAY OUT"
        )
        return (
            f"\n{'='*52}\n"
            f"  STRATOS STRATEGY RECOMMENDATION\n"
            f"{'='*52}\n"
            f"  Recommended Action:         {self.action}\n"
            f"  {pit_line}\n"
            f"  Expected Position:          P{self.expected_position:.1f}\n"
            f"  Expected Position Gain:     {self.expected_position_gain:+.1f}\n"
            f"  Position Gain Probability:  {self.position_gain_probability*100:.0f}%\n"
            f"  Undercut Success Prob:      {self.undercut_success_probability*100:.0f}%\n"
            f"  Traffic Risk:               {self.traffic_risk}\n"
            f"  Safety Car Probability:     {self.safety_car_probability*100:.0f}%\n"
            f"{'─'*52}\n"
            f"  Scenario:                   {self.scenario_label}\n"
            f"{'='*52}\n"
        )


def build_recommendation(
    scores: list[StrategyScore],
    current_position: int = 10,
) -> StrategyRecommendation:
    """
    Build a StrategyRecommendation from a ranked list of StrategyScores.

    Args:
        scores: Ordered list of StrategyScore (best first).
        current_position: Driver's current race position.

    Returns:
        StrategyRecommendation for the best strategy.
    """
    if not scores:
        return StrategyRecommendation(
            action="STAY OUT",
            scenario_label="No strategies evaluated",
            optimal_pit_lap=None,
            expected_position=float(current_position),
            expected_position_gain=0.0,
            position_gain_probability=0.0,
            undercut_success_probability=0.0,
            traffic_risk="Unknown",
            safety_car_probability=0.0,
            composite_score=999.0,
            alternatives=[],
        )

    best = scores[0]
    alt_labels = [s.scenario_label for s in scores[1:4]]  # next 3 alternatives

    # Determine recommended action and optimal pit lap
    pit_windows = best.result.scenario_label  # label encodes pit laps
    # Extract pit lap from the best scenario
    optimal_pit_lap: Optional[int] = None
    if "Lap" in best.scenario_label:
        try:
            # Format: "Lap20(M) → ..."
            tok = best.scenario_label.split("Lap")[1].split("(")[0]
            optimal_pit_lap = int(tok)
        except (IndexError, ValueError):
            pass

    action = "PIT" if optimal_pit_lap is not None else "STAY OUT"
    position_gain = current_position - best.expected_position

    return StrategyRecommendation(
        action=action,
        scenario_label=best.scenario_label,
        optimal_pit_lap=optimal_pit_lap,
        expected_position=best.expected_position,
        expected_position_gain=position_gain,
        position_gain_probability=best.position_gain_prob,
        undercut_success_probability=best.undercut_success_prob,
        traffic_risk=best.traffic_risk,
        safety_car_probability=best.sc_probability,
        composite_score=best.composite_score,
        alternatives=alt_labels,
    )
