"""
Safety Car Model.

Models the probability and impact of safety car / virtual safety car
events during a Formula 1 race.

Method: Poisson process – each lap has an independent probability p
of triggering a SC event. Historically this is ~3–4% per lap
(roughly 1–2 SCs per race at ~60 laps).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Historic SC/VSC baseline probabilities per lap
SC_BASE_PROB: float = 0.035
VSC_BASE_PROB: float = 0.025
RED_FLAG_BASE_PROB: float = 0.005

# Circuit risk multipliers (calibrated to historics)
CIRCUIT_RISK_FACTORS: dict[str, float] = {
    "monaco": 2.2,
    "jeddah": 2.0,
    "singapore": 1.9,
    "baku": 1.7,
    "melbourne": 1.5,
    "hungaroring": 1.2,
    "spa": 1.3,
    "silverstone": 1.1,
    "monza": 1.0,
    "interlagos": 1.4,
    "suzuka": 1.1,
    "bahrain": 1.0,
    "zandvoort": 1.4,
}


SC_DURATION_LAPS_MEAN: float = 4.0   # average SC stays out 4 laps
SC_DURATION_LAPS_STD: float = 1.8
VSC_DURATION_MINS_MEAN: float = 3.0 # minutes
RED_FLAG_RESTART_DELAY_MINS: float = 25.0 # average red flag delay

# Time delta when SC is deployed – closes field by max 30 s over SC laps
SC_NEUTRALISATION_PER_LAP: float = 6.0   # s/lap gap reduction behind SC

# Pit opportunity under SC – pit loss is drastically reduced
SC_PIT_LOSS_FACTOR: float = 0.35          # effective pit cost = 35 % of normal


@dataclass
class SafetyCarEvent:
    """A simulated SC/VSC deployment."""
    start_lap: int
    duration_laps: int
    is_vsc: bool = False
    is_red_flag: bool = False

    @property
    def end_lap(self) -> int:
        return self.start_lap + self.duration_laps


def sample_sc_events(
    from_lap: int,
    to_lap: int,
    circuit: str = "",
    rng: np.random.Generator | None = None,
) -> list[SafetyCarEvent]:
    """
    Draw a list of safety car events over the given lap range, adjusted for circuit risk.

    Events cannot overlap.
    """
    if rng is None:
        rng = np.random.default_rng()

    risk = CIRCUIT_RISK_FACTORS.get(circuit.lower(), 1.0)
    sc_prob = SC_BASE_PROB * risk
    vsc_prob = VSC_BASE_PROB * risk
    rf_prob = RED_FLAG_BASE_PROB * risk

    events: list[SafetyCarEvent] = []
    lap = from_lap
    while lap <= to_lap:
        roll = rng.random()
        if roll < rf_prob:
            # Red flag – usually ends the stint strategy completely or resets field gaps
            # Here treated as a very long stop.
            duration = max(1, int(rng.normal(2, 1))) # SC laps until field reset
            events.append(SafetyCarEvent(start_lap=lap, duration_laps=duration, is_vsc=False, is_red_flag=True))
            lap += duration + 1
        elif roll < rf_prob + sc_prob:
            duration = max(1, int(rng.normal(SC_DURATION_LAPS_MEAN, SC_DURATION_LAPS_STD)))
            events.append(SafetyCarEvent(start_lap=lap, duration_laps=duration, is_vsc=False))
            lap += duration + 1
        elif roll < rf_prob + sc_prob + vsc_prob:
            duration = max(1, int(rng.normal(2.0, 0.8)))
            events.append(SafetyCarEvent(start_lap=lap, duration_laps=duration, is_vsc=True))
            lap += duration + 1
        else:
            lap += 1

    return events


def sc_probability_remaining(laps_remaining: int, circuit: str = "") -> float:
    """
    Refined probability of SC+VSC+RF event occurring.
    """
    risk = CIRCUIT_RISK_FACTORS.get(circuit.lower(), 1.0)
    p_total = (SC_BASE_PROB + VSC_BASE_PROB + RED_FLAG_BASE_PROB) * risk
    p_no_event = float((1.0 - p_total) ** laps_remaining)
    return float(round(1.0 - p_no_event, 4))


def effective_pit_loss_under_sc(normal_pit_loss: float, is_vsc: bool = False) -> float:
    """
    Return effective pit stop loss during SC or VSC period.

    Under full SC: pit loss is ~35 % of normal (field bunched up).
    Under VSC: pit loss is ~55 % of normal.
    """
    factor = SC_PIT_LOSS_FACTOR if not is_vsc else 0.55
    return round(normal_pit_loss * factor, 2)
