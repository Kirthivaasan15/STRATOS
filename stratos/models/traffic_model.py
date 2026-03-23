"""
Traffic Model.

Estimates lap time loss when following a slower car.

Based on known aerodynamic principles:
- Following within 1s in the DRS zone enables overtaking without delay.
- Following 1–2 s behind causes dirty air turbulence penalty.
- Following >2 s apart has no meaningful impact.
"""
from __future__ import annotations

# Gap thresholds (seconds)
DRS_THRESHOLD = 1.0        # DRS activation window
DIRTY_AIR_THRESHOLD = 2.0  # max distance for aero penalty


def traffic_delay(
    gap_ahead: float,
    relative_pace: float = 0.0,
    drs_available: bool = False,
    overtaking_difficulty: float = 0.5,
) -> float:
    """
    Estimate lap time loss (seconds) due to following a car ahead.

    Args:
        gap_ahead: Gap to the car immediately ahead in seconds.
        relative_pace: Pace advantage of trailing car vs leader (+ = faster).
            Positive = trailing car is faster → more likely to be held up.
        drs_available: Whether DRS is usable on this circuit/lap.
        overtaking_difficulty: 0 = easy (Monza), 1 = very hard (Monaco).

    Returns:
        Time penalty in seconds for this lap.
    """
    if gap_ahead >= DIRTY_AIR_THRESHOLD:
        return 0.0

    if gap_ahead <= DRS_THRESHOLD and drs_available:
        # DRS negates the dirty air penalty within 1 s
        # but we still apply a small delay for less-clean air
        dirty_air_loss = 0.1
    elif gap_ahead <= DRS_THRESHOLD:
        # Close but no DRS – strong dirty air effect
        dirty_air_loss = 0.35 + 0.20 * overtaking_difficulty
    else:
        # 1–2 s gap – mild turbulence penalty
        factor = (DIRTY_AIR_THRESHOLD - gap_ahead) / (DIRTY_AIR_THRESHOLD - DRS_THRESHOLD)
        dirty_air_loss = 0.15 * factor

    # Pace differential modifier: if trailing car is much faster it can
    # close the gap quickly so the delay is less persistent
    pace_modifier = max(0.5, 1.0 - relative_pace * 0.3)
    return round(dirty_air_loss * pace_modifier, 4)
