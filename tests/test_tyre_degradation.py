"""Tests for the tyre degradation model."""
import pytest
from stratos.models.tyre_degradation import (
    Compound,
    degradation_loss,
    degradation_curve,
    per_lap_delta,
    sample_degradation_noise,
)
import numpy as np


class TestDegradationLoss:
    def test_zero_at_start(self):
        # First lap should have near-zero cumulative loss for dry compounds
        assert degradation_loss(1, Compound.SOFT) == pytest.approx(0.0, abs=0.05)
        assert degradation_loss(1, Compound.MEDIUM) == pytest.approx(0.0, abs=0.05)

    def test_increases_with_age(self):
        soft_5  = degradation_loss(5,  Compound.SOFT)
        soft_15 = degradation_loss(15, Compound.SOFT)
        soft_25 = degradation_loss(25, Compound.SOFT)
        assert soft_5 < soft_15 < soft_25

    def test_cliff_phase_steeper_than_linear(self):
        # Check accelerated degradation after cliff lap
        delta_linear = per_lap_delta(12, Compound.SOFT)
        delta_cliff  = per_lap_delta(20, Compound.SOFT)
        assert delta_cliff > delta_linear

    def test_hard_slower_to_degrade_than_soft(self):
        loss_soft = degradation_loss(20, Compound.SOFT)
        loss_hard = degradation_loss(20, Compound.HARD)
        assert loss_hard < loss_soft

    def test_temperature_increases_loss(self):
        cool = degradation_loss(15, Compound.SOFT, track_temp=35.0)
        hot  = degradation_loss(15, Compound.SOFT, track_temp=55.0)
        assert hot > cool

    def test_all_compounds_valid(self):
        for comp in Compound:
            result = degradation_loss(10, comp)
            assert isinstance(result, float)
            assert result >= 0.0

    def test_realistic_range(self):
        # After 20 laps on softs should be rough 1–3 s total loss
        loss = degradation_loss(20, Compound.SOFT)
        assert 0.5 < loss < 5.0

    def test_degradation_curve_length(self):
        laps, losses = degradation_curve(Compound.MEDIUM, max_laps=30)
        assert len(laps) == 30
        assert len(losses) == 30

    def test_sample_degradation_noise_shape(self):
        rng = np.random.default_rng(42)
        samples = sample_degradation_noise(10, Compound.MEDIUM, n_samples=100, rng=rng)
        assert samples.shape == (100,)
        # Mean should be close to deterministic value
        base = degradation_loss(10, Compound.MEDIUM)
        assert abs(np.mean(samples) - base) < 0.3
