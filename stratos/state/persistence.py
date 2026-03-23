"""
Persistence layer for STRATOS.
Saves and loads RaceState and Lap history using SQLite.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import os
from datetime import datetime
from typing import Dict, List, Optional

from stratos.state.race_state import RaceState

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = os.path.join(os.getcwd(), "stratos.db")

class StratosDB:
    """
    SQLite backend for STRATOS persistence.
    """
    def __init__(self, db_path: str = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        """Create tables if they don't exist."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS session_state (
                        session_key TEXT PRIMARY KEY,
                        state_json TEXT,
                        updated_at TIMESTAMP
                    )
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS lap_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_key TEXT,
                        driver_number INTEGER,
                        lap_number INTEGER,
                        lap_time REAL,
                        UNIQUE(session_key, driver_number, lap_number)
                    )
                """)
                # Ensure updated_at column exists in session_state (migration helper)
                try:
                    conn.execute("ALTER TABLE session_state ADD COLUMN updated_at TIMESTAMP")
                except sqlite3.OperationalError:
                    pass
        except Exception as exc:
            logger.error("Failed to initialize StratosDB at %s: %s", self.db_path, exc)

    def save_state(self, state: RaceState) -> None:
        """Serialize and save the full race state."""
        if not state.session_key:
            return
            
        try:
            state_json = json.dumps(state.to_dict())
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO session_state (session_key, state_json, updated_at)
                    VALUES (?, ?, ?)
                """, (str(state.session_key), state_json, datetime.now().isoformat()))
        except Exception as exc:
            logger.error("Failed to save state for session %s: %s", state.session_key, exc)

    def load_state(self, session_key: str | int) -> Optional[RaceState]:
        """Load and deserialize the race state for a given session."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                row = conn.execute(
                    "SELECT state_json FROM session_state WHERE session_key = ?", 
                    (str(session_key),)
                ).fetchone()
                
                if row:
                    data = json.loads(row[0])
                    return RaceState.from_dict(data)
        except Exception as exc:
            logger.error("Failed to load state for session %s: %s", session_key, exc)
        return None

    def save_lap(self, session_key: str | int, driver_number: int, lap_number: int, lap_time: float) -> None:
        """Persist a single lap record."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT OR IGNORE INTO lap_history (session_key, driver_number, lap_number, lap_time)
                    VALUES (?, ?, ?, ?)
                """, (str(session_key), driver_number, lap_number, lap_time))
        except Exception as exc:
            logger.error("Failed to save lap for session %s: %s", session_key, exc)

    def load_lap_history(self, session_key: str | int) -> Dict[int, List[float]]:
        """Retrieve all lap times for a session, grouped by driver."""
        history: Dict[int, List[float]] = {}
        try:
            with sqlite3.connect(self.db_path) as conn:
                rows = conn.execute("""
                    SELECT driver_number, lap_time FROM lap_history 
                    WHERE session_key = ? ORDER BY driver_number, lap_number ASC
                """, (str(session_key),)).fetchall()
                
                for row in rows:
                    d_num = int(row[0])
                    l_time = float(row[1])
                    if d_num not in history:
                        history[d_num] = []
                    history[d_num].append(l_time)
        except Exception as exc:
            logger.error("Failed to load lap history for session %s: %s", session_key, exc)
        return history

    def clear_session(self, session_key: str | int) -> None:
        """Wipe all data for a specific session."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("DELETE FROM session_state WHERE session_key = ?", (str(session_key),))
                conn.execute("DELETE FROM lap_history WHERE session_key = ?", (str(session_key),))
        except Exception as exc:
            logger.error("Failed to clear session %s: %s", session_key, exc)
