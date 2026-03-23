"""
Strategy scenario definition.

A StrategyScenario defines the planned pit laps and tyre sequence
for a single driver, forming the input to the race simulator.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from stratos.models.tyre_degradation import Compound


@dataclass
class PitWindow:
    """A single planned pit stop within a strategy."""
    pit_lap: int                            # lap on which to pit
    new_compound: Compound = Compound.MEDIUM  # compound to fit after stop


@dataclass
class StrategyScenario:
    """
    Complete strategy specification for one driver.

    Attributes:
        driver_number:  F1 driver number.
        current_lap:    The current race lap (simulation start point).
        current_stint_laps: Laps already completed on current set.
        starting_compound:  Compound currently fitted.
        pit_windows:    Ordered list of planned pit stops.
        total_race_laps: Total laps in the race.
        circuit:        Circuit short name (for pit loss table).
        label:          Human-readable name for this scenario.
    """
    driver_number: int
    current_lap: int
    current_stint_laps: int
    starting_compound: Compound = Compound.MEDIUM
    pit_windows: list[PitWindow] = field(default_factory=list)
    total_race_laps: int = 58
    circuit: str = ""
    label: str = ""

    def __post_init__(self) -> None:
        if not self.label:
            if self.pit_windows:
                pit_strs = [f"Lap{pw.pit_lap}({pw.new_compound.value[0]})" for pw in self.pit_windows]
                self.label = " → ".join(pit_strs)
            else:
                self.label = f"Stay out ({self.starting_compound.value})"

    @property
    def next_pit(self) -> Optional[PitWindow]:
        """Return the next upcoming pit window."""
        return self.pit_windows[0] if self.pit_windows else None

    def remaining_laps(self, current_lap: int) -> int:
        return max(0, self.total_race_laps - current_lap)
