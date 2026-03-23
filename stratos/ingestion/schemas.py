"""
Pydantic schemas for all OpenF1 telemetry data types.

Each schema maps to a specific OpenF1 API endpoint response.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Lap data  –  /v1/laps
# ---------------------------------------------------------------------------
class LapData(BaseModel):
    """Single lap record for one driver."""

    session_key: int
    meeting_key: int
    driver_number: int
    lap_number: int
    lap_duration: Optional[float] = None          # seconds
    duration_sector_1: Optional[float] = None
    duration_sector_2: Optional[float] = None
    duration_sector_3: Optional[float] = None
    i1_speed: Optional[float] = None              # km/h
    i2_speed: Optional[float] = None
    st_speed: Optional[float] = None              # speed-trap km/h
    is_pit_out_lap: bool = False
    date_start: Optional[datetime] = None
    segments_sector_1: Optional[list[Optional[int]]] = None
    segments_sector_2: Optional[list[Optional[int]]] = None
    segments_sector_3: Optional[list[Optional[int]]] = None


# ---------------------------------------------------------------------------
# Position snapshot  –  /v1/position
# ---------------------------------------------------------------------------
class PositionSnapshot(BaseModel):
    """Track position for one driver at a point in time."""

    session_key: int
    meeting_key: int
    driver_number: int
    date: datetime
    position: int


# ---------------------------------------------------------------------------
# Location snapshot  –  /v1/location
# ---------------------------------------------------------------------------
class LocationSnapshot(BaseModel):
    """X/Y/Z coordinates for a driver at a point in time."""

    session_key: int
    meeting_key: int
    driver_number: int
    date: datetime
    x: int
    y: int
    z: int


# ---------------------------------------------------------------------------
# Pit stop event  –  /v1/pit
# ---------------------------------------------------------------------------
class PitEvent(BaseModel):
    """A single pit-stop record."""

    session_key: int
    meeting_key: int
    driver_number: int
    lap_number: int
    pit_duration: Optional[float] = None          # seconds (stationary)
    date: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Car telemetry  –  /v1/car_data
# ---------------------------------------------------------------------------
class CarTelemetry(BaseModel):
    """High-frequency car sensor data."""

    session_key: int
    meeting_key: int
    driver_number: int
    date: datetime
    speed: Optional[float] = None                 # km/h
    throttle: Optional[float] = None              # 0–100 %
    brake: Optional[float] = None                 # 0–100 %
    drs: Optional[int] = None                     # 0/1/8/10/12/14
    n_gear: Optional[int] = None
    rpm: Optional[float] = None


# ---------------------------------------------------------------------------
# Weather  –  /v1/weather
# ---------------------------------------------------------------------------
class WeatherSnapshot(BaseModel):
    """Track and air weather conditions."""

    session_key: int
    meeting_key: int
    date: datetime
    air_temperature: Optional[float] = None       # °C
    track_temperature: Optional[float] = None     # °C
    humidity: Optional[float] = None              # %
    pressure: Optional[float] = None              # mbar
    wind_speed: Optional[float] = None            # m/s
    wind_direction: Optional[float] = None        # degrees
    rainfall: bool = False


# ---------------------------------------------------------------------------
# Track status  –  /v1/track_status
# ---------------------------------------------------------------------------
class TrackStatus(BaseModel):
    """
    Track status codes (same as F1 timing data):
      1 = Track clear
      2 = Yellow flag
      3 = SC deployed (not used in 2024+, split to 6/7)
      4 = SC on standby
      5 = Red flag
      6 = VSC deployed
      7 = VSC ending
    """

    session_key: int
    meeting_key: int
    date: datetime
    status: str             # string code e.g. "1", "6"
    message: Optional[str] = None


# ---------------------------------------------------------------------------
# Driver info  –  /v1/drivers
# ---------------------------------------------------------------------------
class DriverInfo(BaseModel):
    """Static driver metadata for a session."""

    session_key: int
    meeting_key: int
    driver_number: int
    broadcast_name: Optional[str] = None
    full_name: Optional[str] = None
    name_acronym: Optional[str] = None
    team_name: Optional[str] = None
    team_colour: Optional[str] = None
    country_code: Optional[str] = None


# ---------------------------------------------------------------------------
# Session info  –  /v1/sessions
# ---------------------------------------------------------------------------
class SessionInfo(BaseModel):
    """Metadata about the current OpenF1 session."""

    session_key: int
    meeting_key: int
    session_name: str
    session_type: str           # "Race", "Qualifying", etc.
    date_start: Optional[datetime] = None
    date_end: Optional[datetime] = None
    circuit_short_name: Optional[str] = None
    country_name: Optional[str] = None
    gmt_offset: Optional[str] = None
    year: Optional[int] = None
