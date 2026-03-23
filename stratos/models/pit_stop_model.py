"""
Pit Stop Model.

Estimates total time lost during a pit stop (entry + stationary + exit)
per circuit. These values are calibrated from historical F1 data.
"""
from __future__ import annotations

import os
import numpy as np
from dotenv import load_dotenv

load_dotenv()

# ─── Circuit pit loss table (seconds) ─────────────────────────────────────────
# Sourced from historical OpenF1 / broadcast timing data (2023–2024 season).
# Format: circuit_short_name (lowercase) → total pit loss in seconds
CIRCUIT_PIT_LOSS: dict[str, float] = {
    "bahrain":       23.8,
    "jeddah":        24.1,
    "melbourne":     24.5,
    "suzuka":        23.0,
    "shanghai":      22.5,
    "miami":         23.3,
    "imola":         23.9,
    "monaco":        27.0,   # slow pit lane
    "barcelona":     23.4,
    "montreal":      22.8,
    "spielberg":     22.5,
    "silverstone":   23.6,
    "budapest":      24.2,
    "spa":           22.4,
    "zandvoort":     25.1,   # slow pit lane
    "monza":         23.0,
    "baku":          24.8,
    "singapore":     28.0,   # slow city circuit pit lane
    "austin":        22.7,
    "mexico city":   22.6,
    "sao paulo":     23.5,
    "las vegas":     23.1,
    "lusail":        21.9,
    "abu dhabi":     22.3,
    # Aliases
    "yas marina":    22.3,
    "cota":          22.7,
    "interlagos":    23.5,
}

DEFAULT_PIT_LOSS: float = float(os.getenv("DEFAULT_PIT_LOSS_SECONDS", "23.0"))


def pit_loss(
    circuit: str = "",
    *,
    noise_sigma: float = 0.8,
    rng=None,
) -> float:
    """
    Return the deterministic pit time loss for a given circuit.

    Args:
        circuit: Short circuit name (case-insensitive). Falls back to default if unknown.
        noise_sigma: Unused in deterministic mode; used by ``sample_pit_loss``.

    Returns:
        Total pit loss in seconds.
    """
    key = circuit.lower().strip()
    return CIRCUIT_PIT_LOSS.get(key, DEFAULT_PIT_LOSS)


def sample_pit_loss(
    circuit: str = "",
    n_samples: int = 1,
    rng=None,
) -> "np.ndarray":
    """
    Draw stochastic pit stop durations for Monte Carlo simulation.

    Gaussian noise (σ = 0.8 s) around the circuit baseline reflects
    variability in wheel gun performance and traffic in pit lane.
    """
    import numpy as np

    if rng is None:
        rng = np.random.default_rng()

    base = pit_loss(circuit)
    return rng.normal(base, 0.8, size=n_samples)
