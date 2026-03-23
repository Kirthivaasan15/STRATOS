"""
OpenF1 async REST API client.

Wraps the public OpenF1 API (https://openf1.org) with typed
response parsing via Pydantic schemas.
"""
from __future__ import annotations

import logging
import os
from typing import Any, TypeVar

import httpx
from dotenv import load_dotenv

from stratos.ingestion.schemas import (
    CarTelemetry,
    DriverInfo,
    LapData,
    LocationSnapshot,
    PitEvent,
    PositionSnapshot,
    SessionInfo,
    TrackStatus,
    WeatherSnapshot,
)

load_dotenv()

logger = logging.getLogger(__name__)

T = TypeVar("T")

BASE_URL = os.getenv("OPENF1_BASE_URL", "https://api.openf1.org/v1")
TIMEOUT = 10.0  # seconds
_GLOBAL_CACHE: dict[str, Any] = {}


class OpenF1Client:
    """
    Async HTTP client for the OpenF1 REST API.

    Usage::

        async with OpenF1Client() as client:
            laps = await client.get_laps(session_key=9158, driver_number=1)
    """

    def __init__(self, base_url: str = BASE_URL) -> None:
        self._base_url = base_url.rstrip("/")
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "OpenF1Client":
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=TIMEOUT,
            headers={"Accept": "application/json"},
        )
        return self

    async def __aexit__(self, *exc) -> None:
        if self._client:
            await self._client.aclose()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> list[dict]:
        """Low-level GET returning a list of raw dicts with robust exponential backoff."""
        import asyncio
        assert self._client is not None, "Use OpenF1Client as an async context manager."
        
        max_retries = 5
        backoff = 1.0
        
        for attempt in range(max_retries):
            try:
                resp = await self._client.get(path, params=params or {})
                if resp.status_code in [429, 502, 503, 504]:
                    logger.warning("OpenF1 Rate Limit / Server Error (%d) on %s. Retry %d/%d in %.1fs", 
                                   resp.status_code, path, attempt + 1, max_retries, backoff)
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 16.0)
                    continue
                
                resp.raise_for_status()
                data = resp.json()
                return data if isinstance(data, list) else []
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    # Don't retry 404s, standard empty return
                    logger.debug("OpenF1 API endpoint missing (404): %s", path)
                else:
                    logger.warning("OpenF1 HTTP error %s: %s", exc.response.status_code, path)
                return []
            except (httpx.RequestError, asyncio.TimeoutError) as exc:
                logger.warning("OpenF1 Network Error on %s: %r. Retry %d/%d in %.1fs", 
                               path, exc, attempt + 1, max_retries, backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 16.0)
                continue
            except Exception as exc:  # noqa: BLE001
                logger.error("OpenF1 unexpected parsing error: %s", exc)
                return []
                
        logger.error("OpenF1 request completely failed after %d retries: %s", max_retries, path)
        return []

    # ------------------------------------------------------------------
    # Session helpers
    # ------------------------------------------------------------------

    async def get_latest_session(self) -> SessionInfo | None:
        """Return the most recent session (live or completed)."""
        data = await self._get("/sessions", {"session_key": "latest"})
        if not data:
            return None
        try:
            return SessionInfo.model_validate(data[0])
        except Exception as exc:
            logger.error("Failed to parse SessionInfo: %s", exc)
            return None

    async def get_sessions(self, meeting_key: int | None = None, year: int | None = None) -> list[SessionInfo]:
        cache_key = f"sessions_{meeting_key}_{year}"
        if cache_key in _GLOBAL_CACHE: return _GLOBAL_CACHE[cache_key]

        params = {}
        if meeting_key: params["meeting_key"] = meeting_key
        if year: params["year"] = year
        data = await self._get("/sessions", params)
        sessions = []
        for row in data:
            try:
                sessions.append(SessionInfo.model_validate(row))
            except Exception: pass
        
        if sessions: _GLOBAL_CACHE[cache_key] = sessions
        return sessions

    async def get_meetings(self, year: int | None = None) -> list[dict]:
        cache_key = f"meetings_{year}"
        if cache_key in _GLOBAL_CACHE: return _GLOBAL_CACHE[cache_key]

        params = {}
        if year: params["year"] = year
        data = await self._get("/meetings", params)
        if data: _GLOBAL_CACHE[cache_key] = data
        return data

    async def get_drivers(self, session_key: int | str = "latest") -> list[DriverInfo]:
        cache_key = f"drivers_{session_key}"
        if cache_key in _GLOBAL_CACHE: return _GLOBAL_CACHE[cache_key]

        data = await self._get("/drivers", {"session_key": session_key})
        drivers = []
        for row in data:
            try:
                drivers.append(DriverInfo.model_validate(row))
            except Exception:
                pass
        if drivers: _GLOBAL_CACHE[cache_key] = drivers
        return drivers

    # ------------------------------------------------------------------
    # Lap data
    # ------------------------------------------------------------------

    async def get_laps(
        self,
        session_key: int | str = "latest",
        driver_number: int | None = None,
        lap_number: int | None = None,
    ) -> list[LapData]:
        """Fetch lap records, optionally filtered by driver/lap."""
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        if lap_number is not None:
            params["lap_number"] = lap_number

        data = await self._get("/laps", params)
        laps = []
        for r in data:
            if not _safe(r): continue
            try:
                laps.append(LapData.model_validate(r))
            except Exception as exc:
                logger.debug("LapData validation failed: %s", exc)
        return laps

    async def get_positions(
        self,
        session_key: int | str = "latest",
        driver_number: int | None = None,
    ) -> list[PositionSnapshot]:
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        data = await self._get("/position", params)
        items = []
        for r in data:
            if not _safe(r): continue
            try:
                items.append(PositionSnapshot.model_validate(r))
            except Exception: pass
        return items

    async def get_pit_stops(
        self,
        session_key: int | str = "latest",
        driver_number: int | None = None,
    ) -> list[PitEvent]:
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        data = await self._get("/pit", params)
        items = []
        for r in data:
            if not _safe(r): continue
            try:
                items.append(PitEvent.model_validate(r))
            except Exception: pass
        return items

    async def get_car_data(
        self,
        session_key: int | str = "latest",
        driver_number: int | None = None,
    ) -> list[CarTelemetry]:
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        data = await self._get("/car_data", params)
        items = []
        for r in data:
            if not _safe(r): continue
            try:
                items.append(CarTelemetry.model_validate(r))
            except Exception: pass
        return items

    async def get_weather(
        self,
        session_key: int | str = "latest",
    ) -> list[WeatherSnapshot]:
        data = await self._get("/weather", {"session_key": session_key})
        items = []
        for r in data:
            if not _safe(r): continue
            try:
                items.append(WeatherSnapshot.model_validate(r))
            except Exception: pass
        return items

    async def get_track_status(
        self,
        session_key: int | str = "latest",
    ) -> list[TrackStatus]:
        data = await self._get("/track_status", {"session_key": session_key})
        items = []
        for r in data:
            if not _safe(r): continue
            try:
                items.append(TrackStatus.model_validate(r))
            except Exception: pass
        return items

    async def get_locations(
        self,
        session_key: int | str = "latest",
        driver_number: int | None = None,
    ) -> list[LocationSnapshot]:
        params: dict[str, Any] = {"session_key": session_key}
        if driver_number is not None:
            params["driver_number"] = driver_number
        data = await self._get("/location", params)
        items = []
        for r in data:
            if not _safe(r): continue
            try:
                items.append(LocationSnapshot.model_validate(r))
            except Exception: pass
        return items


def _safe(row: Any) -> bool:
    """Return True if row is a non-empty dict (guards against parse errors)."""
    return isinstance(row, dict) and bool(row)
