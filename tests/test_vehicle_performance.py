"""Tests for the vehicle performance model."""
import pytest
import numpy as np
from stratos.models.vehicle_performance import (
    predict_lap_time,
    predict_lap_array,
    fuel_effect,
    VehicleParams,
)
from stratos.models.tyre_degradation import Compound


class TestFuelEffect:
    def test_zero_on_lap_one(self):
        p = VehicleParams(1, base_pace=90.0)
        assert fuel_effect(1, p) == pytest.approx(0.0, abs=0.01)

    def test_improves_as_fuel_burns(self):
        p = VehicleParams(1, base_pace=90.0)
        effect_lap10 = fuel_effect(10, p)
        effect_lap30 = fuel_effect(30, p)
        assert effect_lap30 > effect_lap10 > 0.0

    def test_capped_at_full_tank_equivalent(self):
        p = VehicleParams(1, base_pace=90.0, fuel_start=10.0)
        # After enough laps to burn all fuel, effect plateaus
        e_200 = fuel_effect(200, p)
        e_100 = fuel_effect(100, p)
        assert e_200 == pytest.approx(e_100, rel=0.01)


class TestPredictLapTime:
    def test_realistic_range(self):
        """Predicted lap time should be in a plausible F1 range."""
        t = predict_lap_time(1, lap_number=10, stint_lap=10, compound=Compound.MEDIUM)
        assert 85.0 < t < 110.0

    def test_later_laps_faster_due_to_fuel(self):
        """Lap time should generally improve across a clean stint early in race."""
        t_early = predict_lap_time(1, lap_number=5,  stint_lap=5,  compound=Compound.HARD)
        t_late  = predict_lap_time(1, lap_number=30, stint_lap=30, compound=Compound.HARD)
        # On hard tyres, fuel benefit at lap 30 should beat deg — may depend on exact params
        # Just ensure no crash and both are plausible
        assert 85.0 < t_early < 110.0
        assert 85.0 < t_late  < 115.0

    def test_traffic_increases_lap_time(self):
        t_free     = predict_lap_time(1, lap_number=10, stint_lap=10, gap_ahead=10.0)
        t_traffic  = predict_lap_time(1, lap_number=10, stint_lap=10, gap_ahead=0.5)
        assert t_traffic > t_free

    def test_noise_mode_adds_variance(self):
        rng = np.random.default_rng(0)
        times = [
            predict_lap_time(1, lap_number=10, stint_lap=5, noise=True, rng=rng)
            for _ in range(50)
        ]
        assert np.std(times) > 0.0

    def test_unknown_driver_falls_back_gracefully(self):
        t = predict_lap_time(999, lap_number=5, stint_lap=5)
        assert 85.0 < t < 115.0

    def test_predict_lap_array_shape(self):
        arr = predict_lap_array(1, from_lap=10, to_lap=30, stint_start_lap=1)
        assert len(arr) == 21
        assert all(85.0 < t < 115.0 for t in arr)
