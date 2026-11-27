"""ACID SQLite persistence implementing ConfigRepository and SaveRepository."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from nexus_brawler.domain.entities import (
    DEFAULT_KEY_BINDINGS,
    AppConfig,
    AudioSettings,
    SaveSlot,
    SectorProgress,
    SessionAuditRecord,
    VideoSettings,
    create_initial_sectors,
    default_app_config,
)
from nexus_brawler.domain.ports import ConfigRepository, SaveRepository
from nexus_brawler.domain.states import SectorStatus


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class SqliteRepository(ConfigRepository, SaveRepository):
    """SQLite adapter enforcing SPEC.md Section 4.1 schema and ACID transactions."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def initialize_schema(self) -> None:
        """Create required tables and ensure the 3 campaign slots exist."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS app_config (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    master_volume INTEGER NOT NULL DEFAULT 80,
                    music_volume INTEGER NOT NULL DEFAULT 70,
                    sfx_volume INTEGER NOT NULL DEFAULT 90,
                    resolution_width INTEGER NOT NULL DEFAULT 1280,
                    resolution_height INTEGER NOT NULL DEFAULT 720,
                    fullscreen INTEGER NOT NULL DEFAULT 0,
                    pause_on_focus_loss INTEGER NOT NULL DEFAULT 1,
                    key_bindings_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS save_slots (
                    slot_id INTEGER PRIMARY KEY CHECK (slot_id BETWEEN 1 AND 3),
                    is_occupied INTEGER NOT NULL DEFAULT 0,
                    archetype_id TEXT,
                    level INTEGER NOT NULL DEFAULT 1,
                    score INTEGER NOT NULL DEFAULT 0,
                    credits INTEGER NOT NULL DEFAULT 0,
                    playtime_seconds INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sector_progress (
                    slot_id INTEGER NOT NULL,
                    sector_id TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('LOCKED', 'UNLOCKED', 'CLEARED')),
                    best_score INTEGER NOT NULL DEFAULT 0,
                    best_time_ms INTEGER,
                    PRIMARY KEY (slot_id, sector_id),
                    FOREIGN KEY (slot_id) REFERENCES save_slots(slot_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS session_audit (
                    session_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    exit_code INTEGER,
                    notes TEXT
                );
                """
            )
            now = _now_iso()
            for slot_id in (1, 2, 3):
                existing = conn.execute(
                    "SELECT slot_id FROM save_slots WHERE slot_id = ?",
                    (slot_id,),
                ).fetchone()
                if existing is None:
                    conn.execute(
                        """
                        INSERT INTO save_slots (
                            slot_id, is_occupied, archetype_id, level, score, credits, playtime_seconds, updated_at
                        ) VALUES (?, 0, NULL, 1, 0, 0, 0, ?)
                        """,
                        (slot_id, now),
                    )
                    for sec in create_initial_sectors(slot_id):
                        conn.execute(
                            """
                            INSERT INTO sector_progress (slot_id, sector_id, status, best_score, best_time_ms)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (sec.slot_id, sec.sector_id, sec.status.value, sec.best_score, sec.best_time_ms),
                        )

    def has_existing_config(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT 1 FROM app_config WHERE id = 1").fetchone()
            return row is not None

    def load_config(self) -> AppConfig:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM app_config WHERE id = 1").fetchone()
            if row is None:
                return default_app_config(_now_iso())

            try:
                loaded_bindings = json.loads(row["key_bindings_json"])
                bindings = {**DEFAULT_KEY_BINDINGS, **{str(k): str(v) for k, v in loaded_bindings.items()}}
            except (TypeError, json.JSONDecodeError):
                bindings = dict(DEFAULT_KEY_BINDINGS)

            return AppConfig(
                audio=AudioSettings(
                    master_volume=int(row["master_volume"]),
                    music_volume=int(row["music_volume"]),
                    sfx_volume=int(row["sfx_volume"]),
                ),
                video=VideoSettings(
                    width=int(row["resolution_width"]),
                    height=int(row["resolution_height"]),
                    fullscreen=bool(row["fullscreen"]),
                    pause_on_focus_loss=bool(row["pause_on_focus_loss"]),
                ),
                key_bindings=bindings,
                updated_at=str(row["updated_at"]),
            )

    def save_config(self, config: AppConfig) -> None:
        updated_at = config.updated_at or _now_iso()
        bindings_json = json.dumps(config.key_bindings, ensure_ascii=False, sort_keys=True)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_config (
                    id, master_volume, music_volume, sfx_volume,
                    resolution_width, resolution_height, fullscreen,
                    pause_on_focus_loss, key_bindings_json, updated_at
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    master_volume = excluded.master_volume,
                    music_volume = excluded.music_volume,
                    sfx_volume = excluded.sfx_volume,
                    resolution_width = excluded.resolution_width,
                    resolution_height = excluded.resolution_height,
                    fullscreen = excluded.fullscreen,
                    pause_on_focus_loss = excluded.pause_on_focus_loss,
                    key_bindings_json = excluded.key_bindings_json,
                    updated_at = excluded.updated_at
                """,
                (
                    config.audio.master_volume,
                    config.audio.music_volume,
                    config.audio.sfx_volume,
                    config.video.width,
                    config.video.height,
                    int(config.video.fullscreen),
                    int(config.video.pause_on_focus_loss),
                    bindings_json,
                    updated_at,
                ),
            )

    def record_session_start(self, record: SessionAuditRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO session_audit (session_id, started_at, ended_at, exit_code, notes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (record.session_id, record.started_at, record.ended_at, record.exit_code, record.notes),
            )

    def record_session_end(self, session_id: str, ended_at: str, exit_code: int, notes: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE session_audit
                SET ended_at = ?, exit_code = ?, notes = ?
                WHERE session_id = ?
                """,
                (ended_at, exit_code, notes, session_id),
            )

    def _row_to_slot(self, row: sqlite3.Row) -> SaveSlot:
        return SaveSlot(
            slot_id=int(row["slot_id"]),
            is_occupied=bool(row["is_occupied"]),
            archetype_id=row["archetype_id"],
            level=int(row["level"]),
            score=int(row["score"]),
            credits=int(row["credits"]),
            playtime_seconds=int(row["playtime_seconds"]),
            updated_at=str(row["updated_at"]),
        )

    def list_slots(self) -> list[SaveSlot]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM save_slots ORDER BY slot_id ASC").fetchall()
            return [self._row_to_slot(r) for r in rows]

    def get_slot(self, slot_id: int) -> SaveSlot:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM save_slots WHERE slot_id = ?", (slot_id,)).fetchone()
            if row is None:
                return SaveSlot(slot_id=slot_id, updated_at=_now_iso())
            return self._row_to_slot(row)

    def upsert_slot(self, slot: SaveSlot) -> None:
        updated_at = slot.updated_at or _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO save_slots (
                    slot_id, is_occupied, archetype_id, level, score, credits, playtime_seconds, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slot_id) DO UPDATE SET
                    is_occupied = excluded.is_occupied,
                    archetype_id = excluded.archetype_id,
                    level = excluded.level,
                    score = excluded.score,
                    credits = excluded.credits,
                    playtime_seconds = excluded.playtime_seconds,
                    updated_at = excluded.updated_at
                """,
                (
                    slot.slot_id,
                    int(slot.is_occupied),
                    slot.archetype_id,
                    slot.level,
                    slot.score,
                    slot.credits,
                    slot.playtime_seconds,
                    updated_at,
                ),
            )

    def reset_slot(self, slot_id: int, updated_at: str) -> SaveSlot:
        fresh = SaveSlot(slot_id=slot_id, updated_at=updated_at or _now_iso())
        sectors = create_initial_sectors(slot_id)
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE save_slots
                SET is_occupied = 0, archetype_id = NULL, level = 1,
                    score = 0, credits = 0, playtime_seconds = 0, updated_at = ?
                WHERE slot_id = ?
                """,
                (fresh.updated_at, slot_id),
            )
            conn.execute("DELETE FROM sector_progress WHERE slot_id = ?", (slot_id,))
            for sec in sectors:
                conn.execute(
                    """
                    INSERT INTO sector_progress (slot_id, sector_id, status, best_score, best_time_ms)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (sec.slot_id, sec.sector_id, sec.status.value, sec.best_score, sec.best_time_ms),
                )
        return fresh

    def get_sectors(self, slot_id: int) -> list[SectorProgress]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sector_progress WHERE slot_id = ? ORDER BY sector_id ASC",
                (slot_id,),
            ).fetchall()
            return [
                SectorProgress(
                    slot_id=int(r["slot_id"]),
                    sector_id=str(r["sector_id"]),
                    status=SectorStatus(str(r["status"])),
                    best_score=int(r["best_score"]),
                    best_time_ms=int(r["best_time_ms"]) if r["best_time_ms"] is not None else None,
                )
                for r in rows
            ]

    def save_sectors(self, slot_id: int, sectors: list[SectorProgress]) -> None:
        with self._connect() as conn:
            for sec in sectors:
                conn.execute(
                    """
                    INSERT INTO sector_progress (slot_id, sector_id, status, best_score, best_time_ms)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(slot_id, sector_id) DO UPDATE SET
                        status = excluded.status,
                        best_score = excluded.best_score,
                        best_time_ms = excluded.best_time_ms
                    """,
                    (slot_id, sec.sector_id, sec.status.value, sec.best_score, sec.best_time_ms),
                )
