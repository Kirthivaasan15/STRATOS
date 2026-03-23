"""
Monte Carlo Race Simulator.

Runs N independent race simulations for a given strategy scenario and
returns a distribution of finishing positions and timing outcomes.

Algorithm per trial:
  1. Sample safety car events for remaining laps.
  2. Lap-by-lap: compute lap time using vehicle + tyre + traffic models.
  3. Apply pit stops at planned windows (with SC-adjusted pit loss).
  4. Track cumulative race time → derive finishing position vs all cars.

Performance: 10 000 trials for a 20-car field typically runs in <2 s
using NumPy vectorisation over trials.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from stratos.models.pit_stop_model import sample_pit_loss
from stratos.models.tyre_degradation import Compound, degradation_loss
from stratos.models.traffic_model import traffic_delay
from stratos.models.vehicle_performance import (
    DEFAULT_PARAMS,
    FUEL_LAP_TIME_COEFF,
    VehicleParams,
    fuel_effect,
)
from stratos.simulation.safety_car import (
    effective_pit_loss_under_sc,
    sample_sc_events,
    SafetyCarEvent,
)
from stratos.simulation.scenario import StrategyScenario

logger = logging.getLogger(__name__)


@dataclass
class SimulationResult:
    """
    Aggregated results from N Monte Carlo trials for one strategy.
    """
    scenario_label: str
    n_trials: int

    # Finishing position distribution
    position_mean: float = 0.0
    position_p10: float = 0.0        # best-case (10th percentile)
    position_p50: float = 0.0        # median
    position_p90: float = 0.0        # worst-case (90th percentile)
    position_std: float = 0.0

    # Race time distribution (seconds from race start)
    total_time_mean: float = 0.0
    total_time_std: float = 0.0

    # Strategy metrics
    position_gain_probability: float = 0.0   # P(better than baseline)
    undercut_success_probability: float = 0.0
    traffic_risk_score: float = 0.0          # 0 (low) – 1 (high)
    sc_probability: float = 0.0

    # Raw trial data (for histogram visualisation)
    position_samples: list[float] = field(default_factory=list)
    time_samples: list[float] = field(default_factory=list)


class RaceSimulator:
    """
    Monte Carlo race simulation engine.

    Usage::

        sim = RaceSimulator(state, vehicle_params_override={})
        results = sim.run(scenario, n_trials=10_000)
    """

    def __init__(
        self,
        race_state,
        vehicle_params: Optional[dict[int, VehicleParams]] = None,
        seed: Optional[int] = None,
    ) -> None:
        """
        Args:
            race_state: Current RaceState snapshot.
            vehicle_params: Optional per-driver parameter overrides.
            seed: Optional random seed for reproducibility.
        """
        self._state = race_state
        self._vparams = vehicle_params or DEFAULT_PARAMS
        self._rng = np.random.default_rng(seed)

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def run(
        self,
        scenario: StrategyScenario,
        n_trials: int = 10_000,
        baseline_position: Optional[int] = None,
    ) -> SimulationResult:
        """
        Run N Monte Carlo trials and return a SimulationResult.
        Fully vectorised over n_trials.
        """
        from stratos.simulation.safety_car import sc_probability_remaining, SC_NEUTRALISATION_PER_LAP

        params = self._vparams.get(scenario.driver_number) or VehicleParams(
            scenario.driver_number, base_pace=92.0
        )

        remaining_laps = scenario.total_race_laps - scenario.current_lap
        sc_prob = sc_probability_remaining(remaining_laps)

        # 1. Pre-calculate base lap times for each lap in race (assuming no SC)
        laps = np.arange(scenario.current_lap + 1, scenario.total_race_laps + 1)
        
        # Determine stint age for each lap
        # current_lap + 1 is 'stint_lap = current_stint_laps + 1'
        # unless a pit stop happens.
        pit_laps = [pw.pit_lap for pw in scenario.pit_windows]
        stint_ages = np.zeros(len(laps), dtype=int)
        
        curr_age = scenario.current_stint_laps
        curr_compound = scenario.starting_compound
        
        # We assume for base calculation that compounds are as planned
        # This is a bit complex if compounds change, but scenarios have fixed plans.
        # Simplify: assume current compound until first pit, then new until next, etc.
        pit_compounds = {pw.pit_lap: pw.new_compound for pw in scenario.pit_windows}
        
        lap_compounds = []
        c = curr_compound
        age = curr_age
        for l in laps:
            if l in pit_compounds:
                c = pit_compounds[l]
                age = 0
            age += 1
            lap_compounds.append((c, age))
            
        # Group by compound to use vectorized degradation_loss
        base_lap_times = np.zeros(len(laps))
        # Ensure lap_compounds items are treated as proper Compound members
        for comp in Compound:
            # We must be careful about lc being TyreCompound vs Compound
            indices = [i for i, (lc, _) in enumerate(lap_compounds) 
                       if (isinstance(lc, str) and lc.upper() == comp.value) or lc == comp]
            if not indices: continue
            ages = np.array([lap_compounds[i][1] for i in indices])
            # Marginal degradation for each lap
            total_degs = degradation_loss(ages, comp)
            
            idx_arr = np.array(indices)
            actual_laps = laps[idx_arr]
            
            fuel_imps = np.array([fuel_effect(al, params) for al in actual_laps])
            base_lap_times[idx_arr] = params.base_pace - fuel_imps + total_degs

        # Apply initial 'Dirty Air' penalty to target driver until they pit
        driver = self._state.drivers.get(scenario.driver_number)
        gap_ahead = driver.gap_ahead if driver else 2.0
        dirty_air = traffic_delay(gap_ahead)
        if dirty_air > 0.0:
            first_pit_idx = len(laps)
            if scenario.pit_windows:
                first_pit_idx = max(0, scenario.pit_windows[0].pit_lap - (scenario.current_lap + 1))
            first_pit_idx = min(first_pit_idx, len(laps))
            base_lap_times[:first_pit_idx] += dirty_air


        # 2. Batch sample noise and SC events
        # shape: (n_trials, n_remaining_laps)
        noise = self._rng.normal(0, params.pace_noise_sigma, size=(n_trials, len(laps)))
        
        # SC Mask: (n_trials, n_remaining_laps)
        from stratos.simulation.safety_car import (
            SC_BASE_PROB, VSC_BASE_PROB, RED_FLAG_BASE_PROB,
            CIRCUIT_RISK_FACTORS
        )
        
        risk = CIRCUIT_RISK_FACTORS.get(scenario.circuit.lower(), 1.0)
        sc_prob = SC_BASE_PROB * risk
        vsc_prob = VSC_BASE_PROB * risk
        rf_prob = RED_FLAG_BASE_PROB * risk
        
        # Combined per-lap probability of an EVENT STARTING
        p_event = sc_prob + vsc_prob + rf_prob
        sc_rolls = self._rng.random(size=(n_trials, len(laps)))
        event_starts = sc_rolls < p_event
        
        # To simulate duration, we'll smear the hits. 
        # Mean duration is ~4 laps for SC, ~2 for VSC. Weighted avg ~3.
        sc_mask = event_starts.copy()
        for d in range(1, 4):
            sc_mask[:, d:] |= event_starts[:, :-d]
        
        # Red Flag specific logic (simplified: if ANY lap has an RF roll in its window, 
        # it might bunch the field early. We'll just affect the final position calculation).
        # For simplicity, we'll just treat RF as an SC that lasts longer.
        # (A more advanced model would reset rival_start_gaps to 0)
        
        # 3. Compute lap times for all trials
        # Normal laps: base + noise
        # SC laps: base_pace + 35.0 (neutralised)
        trial_lap_times = base_lap_times + noise
        sc_pace = params.base_pace + 35.0
        trial_lap_times = np.where(sc_mask, sc_pace, trial_lap_times)
        
        # 4. Pit stops
        total_time = np.sum(trial_lap_times, axis=1)
        for pw in scenario.pit_windows:
            pit_idx = pw.pit_lap - (scenario.current_lap + 1)
            if 0 <= pit_idx < len(laps):
                base_pit_loss = sample_pit_loss(scenario.circuit, n_samples=n_trials, rng=self._rng)
                # Reduced loss if SC active during pit lap
                # (VSC vs SC distinction simplified here)
                sc_at_pit = sc_mask[:, pit_idx]
                effective_loss = np.where(sc_at_pit, base_pit_loss * 0.45, base_pit_loss)
                total_time += effective_loss

        # 5. Dynamic Opponent Modeling
        opponents = [num for num in self._state.drivers if num != scenario.driver_number]
        rival_times = np.zeros((len(opponents), n_trials))
        
        for idx, r_num in enumerate(opponents):
            r_drv = self._state.drivers[r_num]
            r_params = self._vparams.get(r_num) or VehicleParams(r_num, base_pace=92.0)
            
            comp_str = r_drv.stint.compound.value if hasattr(r_drv.stint.compound, "value") else str(r_drv.stint.compound)
            try:
                r_comp = Compound(comp_str)
            except ValueError:
                r_comp = Compound.MEDIUM
                
            r_age = r_drv.stint.stint_laps
            max_age = {Compound.SOFT: 22, Compound.MEDIUM: 35, Compound.HARD: 55}.get(r_comp, 35)
            
            r_ages = np.arange(r_age + 1, r_age + 1 + len(laps))
            will_pit = r_age + len(laps) > max_age
            pit_idx = max(0, max_age - r_age) if will_pit else len(laps)
            
            # Using a list for Compounds to avoid NumPy fixed-length string truncation issues
            lap_comps = [r_comp] * len(laps)
            if will_pit and pit_idx < len(laps):
                r_ages[pit_idx:] = np.arange(1, len(laps) - pit_idx + 1)
                new_comp = (Compound.HARD if r_comp in [Compound.SOFT, Compound.MEDIUM] else Compound.MEDIUM)
                for p_idx in range(pit_idx, len(laps)):
                    lap_comps[p_idx] = new_comp
                
            r_base = np.zeros(len(laps))
            for comp in set(lap_comps):
                c_mask = np.array([lc == comp for lc in lap_comps])
                if not np.any(c_mask): continue
                c_deg = degradation_loss(r_ages[c_mask], comp)
                c_fuel = np.array([fuel_effect(l, r_params) for l in laps[c_mask]])
                r_base[c_mask] = r_params.base_pace - c_fuel + c_deg
                
            if r_drv.gap_ahead < 2.0:
                r_base[:pit_idx] += traffic_delay(r_drv.gap_ahead)
                
            r_noise = self._rng.normal(0, r_params.pace_noise_sigma, size=(n_trials, len(laps)))
            r_trial_laps = r_base + r_noise
            r_sc_pace = r_params.base_pace + 35.0
            r_trial_laps = np.where(sc_mask, r_sc_pace, r_trial_laps)
            
            r_total = np.sum(r_trial_laps, axis=1)
            
            if will_pit and pit_idx < len(laps):
                r_pit_loss = sample_pit_loss(scenario.circuit, n_samples=n_trials, rng=self._rng)
                r_sc_at_pit = sc_mask[:, pit_idx]
                r_effective_loss = np.where(r_sc_at_pit, r_pit_loss * 0.45, r_pit_loss)
                r_total += r_effective_loss
                
            rival_times[idx] = r_total

        # 6. Position from time (Vectorized)
        pos_samples = self._position_from_time_vectorized(scenario.driver_number, total_time, rival_times)
        
        # 7. Aggregation
        n_cars = max(len(self._state.drivers), 20)
        traffic_risk = float(np.mean(pos_samples > n_cars * 0.5))

        result = SimulationResult(
            scenario_label=scenario.label,
            n_trials=n_trials,
            position_mean=float(np.mean(pos_samples)),
            position_p10=float(np.percentile(pos_samples, 10)),
            position_p50=float(np.percentile(pos_samples, 50)),
            position_p90=float(np.percentile(pos_samples, 90)),
            position_std=float(np.std(pos_samples)),
            total_time_mean=float(np.mean(total_time)),
            total_time_std=float(np.std(total_time)),
            traffic_risk_score=traffic_risk,
            sc_probability=float(sc_prob + vsc_prob),
            position_samples=pos_samples.tolist(),
            time_samples=total_time.tolist(),
        )

        if baseline_position is not None:
            result.position_gain_probability = float(np.mean(pos_samples < baseline_position))

        return result

    def compare(
        self,
        scenarios: list[StrategyScenario],
        n_trials: int = 10_000,
        baseline_position: Optional[int] = None,
    ) -> list[SimulationResult]:
        """Run and compare multiple strategy scenarios."""
        return [
            self.run(s, n_trials=n_trials, baseline_position=baseline_position)
            for s in scenarios
        ]

    def _position_from_time_vectorized(
        self,
        driver_number: int,
        trial_times: np.ndarray,
        rival_times: np.ndarray,
    ) -> np.ndarray:
        """
        Estimate finishing position for all trials in a vectorized way using dynamic rival times.
        """
        drivers = self._state.drivers
        opponents = [num for num in drivers if num != driver_number]
        if not opponents:
            return np.ones_like(trial_times, dtype=int)

        target_driver = drivers.get(driver_number)
        target_gap = target_driver.gap_to_leader if target_driver else 0.0
        
        rival_start_gaps = []
        for num in opponents:
            gap = (drivers[num].gap_to_leader or 0.0) - target_gap
            rival_start_gaps.append(gap)
            
        rival_start_gaps = np.array(rival_start_gaps)[:, np.newaxis]
        
        effective_rival_times = rival_times + rival_start_gaps
        faster_mask = effective_rival_times < trial_times
        positions = 1 + np.sum(faster_mask, axis=0)
        return np.clip(positions, 1, len(drivers)).astype(int)
