"""
Integration smoke test for STRATOS.

Runs the full pipeline with demo data (no network required):
  StateManager → VehiclePerformanceModel → RaceSimulator → StrategyOptimizer → Recommendation

Usage::

    python -m stratos.integration_test
"""
from __future__ import annotations

import sys
import time

from stratos.models.tyre_degradation import Compound, degradation_loss
from stratos.models.vehicle_performance import predict_lap_time
from stratos.simulation.race_simulator import RaceSimulator
from stratos.simulation.scenario import PitWindow, StrategyScenario
from stratos.state.race_state import (
    DriverState, DriverStint, RaceState, TyreCompound,
)
from stratos.strategy.optimizer import StrategyOptimizer
from stratos.strategy.recommendation import build_recommendation


def build_test_state() -> RaceState:
    """Create a representative mid-race state (lap 20 of 57, Bahrain GP)."""
    state = RaceState(current_lap=20, total_laps=57, circuit="bahrain", track_temp=46.0)
    lineup = [
        (1,  "VER", 1,  TyreCompound.MEDIUM, 12, 0.0),
        (16, "LEC", 2,  TyreCompound.MEDIUM, 10, 0.8),
        (44, "HAM", 3,  TyreCompound.HARD,   14, 1.2),
        (4,  "NOR", 4,  TyreCompound.SOFT,    8, 2.5),
        (55, "SAI", 5,  TyreCompound.MEDIUM, 11, 1.8),
        (11, "PER", 6,  TyreCompound.HARD,   13, 0.5),
        (63, "RUS", 7,  TyreCompound.MEDIUM, 10, 3.1),
        (81, "PIA", 8,  TyreCompound.SOFT,    7, 0.9),
        (14, "ALO", 9,  TyreCompound.HARD,   14, 2.2),
        (18, "STR", 10, TyreCompound.MEDIUM, 10, 1.4),
    ]
    for num, acr, pos, compound, stint, gap in lineup:
        state.drivers[num] = DriverState(
            driver_number=num,
            name_acronym=acr,
            position=pos,
            gap_ahead=gap,
            gap_to_leader=pos * 2.5,
            last_lap_time=93.5 + pos * 0.12,
            stint=DriverStint(compound=compound, stint_laps=stint),
        )
    state.position_order = [num for num, *_ in lineup]
    return state


def main() -> int:
    print("\n" + "="*60)
    print("  STRATOS – Integration Smoke Test")
    print("="*60)

    # 1. Build state
    print("\n[1/5] Building race state (Bahrain GP, Lap 20/57)…")
    state = build_test_state()
    print(f"      {len(state.drivers)} drivers loaded.")

    # 2. Verify tyre model
    print("\n[2/5] Tyre degradation model check…")
    for comp in [Compound.SOFT, Compound.MEDIUM, Compound.HARD]:
        loss = degradation_loss(15, comp, track_temp=state.track_temp)
        print(f"      {comp.value:10s} after 15 laps: +{loss:.3f} s")

    # 3. Verify lap time model
    print("\n[3/5] Vehicle performance model check…")
    for num, acr, pos, compound, stint, _ in [
        (1, "VER", 1, TyreCompound.MEDIUM, 12, 0.0),
        (16,"LEC", 2, TyreCompound.MEDIUM, 10, 0.8),
    ]:
        t = predict_lap_time(num, lap_number=20, stint_lap=stint,
                              compound=Compound(compound.value))
        print(f"      {acr} lap time estimate: {t:.3f} s")

    # 4. Monte Carlo simulation
    print("\n[4/5] Running Monte Carlo optimisation for VER (driver 1)…")
    t0 = time.perf_counter()
    sim = RaceSimulator(state, seed=42)
    opt = StrategyOptimizer(sim, state)
    scores = opt.optimise(driver_number=1, n_trials=2000)
    elapsed = time.perf_counter() - t0
    print(f"      {len(scores)} strategies evaluated in {elapsed:.2f} s")

    # 5. Recommendation
    print("\n[5/5] Strategy recommendation…")
    rec = build_recommendation(scores, current_position=1)
    print(rec.pretty())

    print("  ✅ Integration test PASSED\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
