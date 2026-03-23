"""
Tyre Degradation Model.

Models how lap time increases as tyres age, per compound.
Uses a piecewise linear model calibrated to observed F1 data.

  Phase 1 (stable):     laps 1–5      ~0.00 s/lap delta
  Phase 2 (linear):     laps 6–N      compound-specific rate
  Phase 3 (cliff):      laps N+       accelerated degradation
"""
from __future__ import annotations

import numpy as np
from dataclasses import dataclass
from enum import Enum


class Compound(str, Enum):
    SOFT = "SOFT"
    MEDIUM = "MEDIUM"
    HARD = "HARD"
    INTERMEDIATE = "INTERMEDIATE"
    WET = "WET"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class DegParams:
    """Piecewise linear degradation parameters."""
    stable_laps: int       # end of stable phase
    cliff_lap: int         # start of cliff phase
    linear_rate: float     # s/lap during linear phase
    cliff_rate: float      # s/lap during cliff phase
    initial_delta: float   # one-off initial tyre blistering cost (lap 1)


# ─── Calibrated parameters per compound ───────────────────────────────────────
# Based on typical F1 2023/24 data at a medium-downforce circuit.
# Values can be adjusted per circuit / session from outside.
_PARAMS: dict[Compound, DegParams] = {
    Compound.SOFT: DegParams(
        stable_laps=5,
        cliff_lap=15,
        linear_rate=0.09,    # 0.09 s/lap during laps 6-14
        cliff_rate=0.22,     # 0.22 s/lap after lap 15
        initial_delta=0.0,
    ),
    Compound.MEDIUM: DegParams(
        stable_laps=7,
        cliff_lap=22,
        linear_rate=0.06,
        cliff_rate=0.14,
        initial_delta=0.0,
    ),
    Compound.HARD: DegParams(
        stable_laps=10,
        cliff_lap=35,
        linear_rate=0.04,
        cliff_rate=0.09,
        initial_delta=0.0,
    ),
    Compound.INTERMEDIATE: DegParams(
        stable_laps=3,
        cliff_lap=12,
        linear_rate=0.10,
        cliff_rate=0.25,
        initial_delta=0.5,  # wet → intermediate transition cost
    ),
    Compound.WET: DegParams(
        stable_laps=2,
        cliff_lap=8,
        linear_rate=0.12,
        cliff_rate=0.30,
        initial_delta=0.0,
    ),
    Compound.UNKNOWN: DegParams(
        stable_laps=7,
        cliff_lap=22,
        linear_rate=0.06,
        cliff_rate=0.14,
        initial_delta=0.0,
    ),
}

# Temperature sensitivity – extra linear rate above 52 °C
_TEMP_SENSITIVITY: dict[Compound, float] = {
    Compound.SOFT: 0.010,
    Compound.MEDIUM: 0.006,
    Compound.HARD: 0.003,
    Compound.INTERMEDIATE: 0.005,
    Compound.WET: 0.002,
    Compound.UNKNOWN: 0.006,
}


def degradation_loss(
    lap_in_stint: int | np.ndarray,
    compound: Compound | str = Compound.MEDIUM,
    track_temp: float = 40.0,
) -> float | np.ndarray:
    """
    Return total **cumulative** lap time loss (seconds) at a given stint age.
    """
    if isinstance(compound, str):
        compound = Compound(compound.upper())

    p = _PARAMS.get(compound, _PARAMS[Compound.UNKNOWN])
    temp_mod = max(0.0, track_temp - 40.0) * _TEMP_SENSITIVITY.get(compound, 0.006)
    
    linear_rate = p.linear_rate + temp_mod
    cliff_rate = p.cliff_rate + temp_mod * 1.5

    # Vectorized piecewise calculation
    laps = np.asarray(lap_in_stint)
    
    # 1. Stable phase (1 to stable_laps) -> 0
    # 2. Linear phase (stable_laps+1 to cliff_lap) -> (lap - stable_laps) * linear_rate
    # 3. Cliff phase (cliff_lap+1 to end) -> (cliff_lap - stable_laps) * linear_rate + (lap - cliff_lap) * cliff_rate

    # Laps in linear phase
    linear_laps = np.clip(laps - p.stable_laps, 0, p.cliff_lap - p.stable_laps)
    # Laps in cliff phase
    cliff_laps = np.clip(laps - p.cliff_lap, 0, None)
    
    loss = p.initial_delta + linear_laps * linear_rate + cliff_laps * cliff_rate

    if isinstance(lap_in_stint, (int, float, np.integer)):
        return float(round(loss.item(), 4))
    return np.round(loss, 4)


def degradation_curve(
    compound: Compound | str = Compound.MEDIUM,
    max_laps: int = 40,
    track_temp: float = 40.0,
) -> tuple[list[int], list[float]]:
    """
    Return (laps, cumulative_loss) arrays for plotting a degradation curve.

    Useful for dashboard visualisation.
    """
    laps = list(range(1, max_laps + 1))
    losses = [degradation_loss(lap, compound, track_temp) for lap in laps]
    return laps, losses


def per_lap_delta(
    lap_in_stint: int,
    compound: Compound | str = Compound.MEDIUM,
    track_temp: float = 40.0,
) -> float:
    """Return the **marginal** additional time loss for this specific lap."""
    if lap_in_stint <= 1:
        return degradation_loss(1, compound, track_temp)
    return (
        degradation_loss(lap_in_stint, compound, track_temp)
        - degradation_loss(lap_in_stint - 1, compound, track_temp)
    )


def sample_degradation_noise(
    lap_in_stint: int,
    compound: Compound | str = Compound.MEDIUM,
    track_temp: float = 40.0,
    n_samples: int = 1,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """
    Sample stochastic degradation loss values for Monte Carlo simulation.

    Noise is Gaussian with σ scaled by stint age (older tyres → more variance).
    """
    if rng is None:
        rng = np.random.default_rng()

    base = degradation_loss(lap_in_stint, compound, track_temp)
    sigma = 0.05 + 0.005 * lap_in_stint   # σ grows with age
    return rng.normal(base, sigma, size=n_samples)
