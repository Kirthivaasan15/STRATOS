"""
Vehicle Performance Model.

Predicts lap times based on:
  - Base car pace (team + circuit characteristic)
  - Fuel mass effect (~0.03 s per kg of fuel at typical F1 pace)
  - Tyre degradation (from tyre_degradation module)
  - Traffic delay (from traffic_model module)
  - Optional Gaussian noise for Monte Carlo sampling
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from stratos.models.tyre_degradation import Compound, degradation_loss
from stratos.models.traffic_model import traffic_delay


# ─── Fuel effect constant ──────────────────────────────────────────────────────
# Each kg of fuel adds roughly 0.03 s to lap time (F1 consensus).
FUEL_LAP_TIME_COEFF: float = 0.03       # s/kg

# ─── Fuel load estimate ────────────────────────────────────────────────────────
# A modern F1 car starts with ~105 kg of fuel.
FUEL_LOAD_START: float = 105.0          # kg
FUEL_CONSUMPTION_PER_LAP: float = 1.75  # kg/lap (approximate)


@dataclass
class VehicleParams:
    """
    Per-driver + per-circuit performance parameters.

    ``base_pace`` is the theoretical fastest lap on fresh hard tyres
    with minimum fuel. This is typically within 0–1.5 s of the circuit's
    pole lap time.
    """
    driver_number: int
    base_pace: float                       # seconds (fastest possible lap)
    fuel_start: float = FUEL_LOAD_START    # kg
    fuel_per_lap: float = FUEL_CONSUMPTION_PER_LAP
    pace_noise_sigma: float = 0.10        # s – lap-to-lap variation


# ─── Default performance table (representative values) ────────────────────────
# Keyed by driver_number. Updated by the state manager when real lap times
# are available; these are conservative initial estimates.
DEFAULT_PARAMS: dict[int, VehicleParams] = {
    # Red Bull
    1:  VehicleParams(1,  base_pace=90.0),   # Verstappen
    11: VehicleParams(11, base_pace=90.5),   # Perez
    # Ferrari
    16: VehicleParams(16, base_pace=90.8),
    55: VehicleParams(55, base_pace=90.8),
    # Mercedes
    44: VehicleParams(44, base_pace=91.2),
    63: VehicleParams(63, base_pace=91.4),
    # McLaren
    4:  VehicleParams(4,  base_pace=91.0),
    81: VehicleParams(81, base_pace=91.2),
    # Aston Martin
    14: VehicleParams(14, base_pace=91.8),
    18: VehicleParams(18, base_pace=92.0),
}


def fuel_effect(lap_number: int, params: VehicleParams) -> float:
    """
    Return the lap time improvement due to fuel burn-off since race start.

    Args:
        lap_number: Current lap (1-indexed).
        params: Vehicle parameters.

    Returns:
        Positive seconds = faster than at start (fuel burned = lighter car).
    """
    fuel_burned = min(params.fuel_per_lap * (lap_number - 1), params.fuel_start)
    remaining_fuel = params.fuel_start - fuel_burned
    # Subtract baseline (fuel impact relative to full load)
    improvement = params.fuel_start * FUEL_LAP_TIME_COEFF - remaining_fuel * FUEL_LAP_TIME_COEFF
    return round(improvement, 4)


def predict_lap_time(
    driver_number: int,
    lap_number: int,
    stint_lap: int,
    compound: Compound | str = Compound.MEDIUM,
    gap_ahead: float = 5.0,
    drs_available: bool = False,
    track_temp: float = 40.0,
    noise: bool = False,
    rng: Optional[np.random.Generator] = None,
    params: Optional[VehicleParams] = None,
) -> float:
    """
    Predict lap time for a driver on a given lap.

    Args:
        driver_number: F1 driver number.
        lap_number: Absolute race lap.
        stint_lap: Laps completed on current tyre set.
        compound: Tyre compound.
        gap_ahead: Gap to car ahead in seconds.
        drs_available: Whether DRS is active.
        track_temp: Track temperature in °C.
        noise: If True, add Gaussian noise (for Monte Carlo).
        rng: NumPy random generator (for reproducibility).
        params: Override vehicle parameters (uses DEFAULT_PARAMS otherwise).

    Returns:
        Predicted lap time in seconds.
    """
    if params is None:
        params = DEFAULT_PARAMS.get(driver_number) or VehicleParams(driver_number, base_pace=92.0)

    lap_time = (
        params.base_pace
        - fuel_effect(lap_number, params)
        + degradation_loss(stint_lap, compound, track_temp)
        + traffic_delay(gap_ahead, drs_available=drs_available)
    )

    if noise:
        if rng is None:
            rng = np.random.default_rng()
        lap_time += rng.normal(0.0, params.pace_noise_sigma)

    return round(max(lap_time, params.base_pace * 0.95), 4)


def predict_lap_array(
    driver_number: int,
    from_lap: int,
    to_lap: int,
    stint_start_lap: int,
    compound: Compound | str = Compound.MEDIUM,
    gap_ahead: float = 5.0,
    track_temp: float = 40.0,
    noise: bool = True,
    rng: Optional[np.random.Generator] = None,
    params: Optional[VehicleParams] = None,
) -> np.ndarray:
    """
    Vectorised lap time prediction for laps *from_lap* to *to_lap* inclusive.

    Suitable for pre-computing full race stints in the simulation engine.
    """
    laps = np.arange(from_lap, to_lap + 1, dtype=int)
    stint_laps = laps - from_lap + stint_start_lap

    if params is None:
        params = DEFAULT_PARAMS.get(driver_number) or VehicleParams(driver_number, base_pace=92.0)

    if rng is None:
        rng = np.random.default_rng()

    # Vectorised fuel effect
    fuel_burned = np.minimum(params.fuel_per_lap * (laps - 1), params.fuel_start)
    remaining = params.fuel_start - fuel_burned
    fuel_imp = (params.fuel_start - remaining) * FUEL_LAP_TIME_COEFF

    # Vectorised degradation
    deg = np.array([degradation_loss(int(sl), compound, track_temp) for sl in stint_laps])

    # Traffic – simplified scalar for stint (traffic modelled per-lap in simulator)
    traffic = traffic_delay(gap_ahead, drs_available=False)

    base = params.base_pace - fuel_imp + deg + traffic
    if noise:
        base += rng.normal(0.0, params.pace_noise_sigma, size=len(laps))

    return np.maximum(base, params.base_pace * 0.95)
