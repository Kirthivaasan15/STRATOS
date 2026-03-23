"""
RaceState – the single source of truth for the current race snapshot.

This dataclass is immutable once created; the StateManager produces
a new RaceState on each update cycle.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class TyreCompound(str, Enum):
    SOFT = "SOFT"
    MEDIUM = "MEDIUM"
    HARD = "HARD"
    INTERMEDIATE = "INTERMEDIATE"
    WET = "WET"
    UNKNOWN = "UNKNOWN"


class TrackFlag(str, Enum):
    CLEAR = "1"
    YELLOW = "2"
    SAFETY_CAR = "3"       # legacy
    SC_STANDBY = "4"
    RED = "5"
    VSC = "6"
    VSC_ENDING = "7"
    UNKNOWN = "0"


@dataclass
class DriverStint:
    """Current tyre stint for one driver."""
    compound: TyreCompound = TyreCompound.UNKNOWN
    stint_laps: int = 0              # laps completed on current set

    def to_dict(self) -> dict:
        return {"compound": self.compound.value, "stint_laps": self.stint_laps}

    @classmethod
    def from_dict(cls, d: dict) -> DriverStint:
        return cls(compound=TyreCompound(d.get("compound", "UNKNOWN")), stint_laps=d.get("stint_laps", 0))


@dataclass
class DriverState:
    """All per-driver state fields."""
    driver_number: int
    name_acronym: str = ""
    full_name: str = ""
    team_name: str = ""
    team_colour: str = "#FFFFFF"
    position: int = 0
    gap_to_leader: float = 0.0       # seconds
    gap_ahead: float = 0.0           # seconds to car directly ahead
    last_lap_time: Optional[float] = None   # seconds
    best_lap_time: Optional[float] = None
    current_lap: int = 0
    sector_1: Optional[float] = None
    sector_2: Optional[float] = None
    sector_3: Optional[float] = None
    stint: DriverStint = field(default_factory=DriverStint)
    pit_count: int = 0
    pit_stop_laps: list[int] = field(default_factory=list)
    last_pit_lap: int = 0            # lap number of most recent pit exit
    is_in_pit: bool = False
    drs_available: bool = False
    speed_kmh: Optional[float] = None
    throttle: Optional[float] = None
    brake: Optional[float] = None
    n_gear: Optional[int] = None
    rpm: Optional[float] = None
    drs: Optional[int] = None
    x: Optional[int] = None
    y: Optional[int] = None

    def to_dict(self) -> dict:
        res = {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
        res["stint"] = self.stint.to_dict()
        return res

    @classmethod
    def from_dict(cls, d: dict) -> DriverState:
        data = d.copy()
        if "stint" in data:
            data["stint"] = DriverStint.from_dict(data["stint"])
        return cls(**data)



@dataclass
class RaceState:
    """
    Full snapshot of the race at one point in time.

    Produced by StateManager and consumed by models, simulator,
    strategy optimizer, and dashboard.
    """
    # ── Session metadata ──────────────────────────────────────────────
    session_key: int = 0
    session_name: str = ""
    circuit: str = ""
    total_laps: int = 58             # default; updated from session info
    year: int = 2024
    timestamp: datetime = field(default_factory=datetime.utcnow)

    # ── Race progress ─────────────────────────────────────────────────
    current_lap: int = 0
    laps_remaining: int = 0

    # ── Per-driver state ──────────────────────────────────────────────
    drivers: dict[int, DriverState] = field(default_factory=dict)
    # Sorted list of driver numbers by current position (1st → last)
    position_order: list[int] = field(default_factory=list)

    # ── Conditions ───────────────────────────────────────────────────
    track_flag: TrackFlag = TrackFlag.CLEAR
    track_temp: float = 40.0         # °C
    air_temp: float = 25.0           # °C
    rainfall: bool = False

    # ── Safety car ───────────────────────────────────────────────────
    safety_car_active: bool = False
    vsc_active: bool = False
    # List of (x, y) coordinates defining the circuit layout
    track_map_coords: list[tuple[int, int]] = field(default_factory=list)

    def to_dict(self) -> dict:
        res = {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
        res["drivers"] = {str(k): v.to_dict() for k, v in self.drivers.items()}
        res["timestamp"] = self.timestamp.isoformat()
        res["track_flag"] = self.track_flag.value
        return res

    @classmethod
    def from_dict(cls, d: dict) -> RaceState:
        data = d.copy()
        data["drivers"] = {int(k): DriverState.from_dict(v) for k, v in d.get("drivers", {}).items()}
        data["timestamp"] = datetime.fromisoformat(d.get("timestamp", datetime.utcnow().isoformat()))
        data["track_flag"] = TrackFlag(d.get("track_flag", "1"))
        return cls(**data)


    # ── Derived helpers ───────────────────────────────────────────────
    def driver_by_position(self, pos: int) -> Optional[DriverState]:
        """Return driver in a given race position (1-indexed)."""
        idx = pos - 1
        if 0 <= idx < len(self.position_order):
            num = self.position_order[idx]
            return self.drivers.get(num)
        return None

    def drivers_sorted(self) -> list[DriverState]:
        """Return all drivers sorted by current position."""
        return [
            self.drivers[n]
            for n in self.position_order
            if n in self.drivers
        ]

    @property
    def sc_or_vsc(self) -> bool:
        return self.safety_car_active or self.vsc_active
