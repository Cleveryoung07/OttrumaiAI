"""SQLite-backed persistent telemetry and device registry."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from models.mqtt_message import MqttTelemetryMessage


class SQLiteTelemetryStore:
    def __init__(self, database_path=None, max_records=100000):
        self.database_path = database_path or os.getenv("OTTRUMAI_TELEMETRY_DB", "data/telemetry.db")
        if max_records < 1:
            raise ValueError("max_records must be at least 1")
        self.max_records = max_records
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS telemetry (
                system TEXT NOT NULL, device_id TEXT NOT NULL, message_id TEXT NOT NULL,
                sensor_type TEXT NOT NULL, received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                payload TEXT NOT NULL,
                PRIMARY KEY(system, device_id, message_id))""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_telemetry_device ON telemetry(system, device_id, received_at)")

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def add(self, message):
        with self._connect() as db:
            cur = db.execute("""INSERT OR IGNORE INTO telemetry
                (system, device_id, message_id, sensor_type, payload)
                VALUES (?, ?, ?, ?, ?)""",
                (message.system, message.device_id, message.message_id,
                 message.sensor_type, message.model_dump_json()))
            if cur.rowcount == 0:
                return False
            db.execute("""DELETE FROM telemetry WHERE rowid IN (
                SELECT rowid FROM telemetry ORDER BY received_at DESC, rowid DESC
                LIMIT -1 OFFSET ?)""", (self.max_records,))
            return True

    def snapshot(self, system=None, device_id=None, limit=1000):
        clauses, args = [], []
        if system is not None:
            clauses.append("system = ?"); args.append(system)
        if device_id is not None:
            clauses.append("device_id = ?"); args.append(device_id)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        args.append(limit)
        with self._connect() as db:
            rows = db.execute("SELECT payload FROM telemetry" + where +
                " ORDER BY received_at DESC, rowid DESC LIMIT ?", args).fetchall()
        return [MqttTelemetryMessage.model_validate_json(row["payload"]) for row in reversed(rows)]

    def devices(self, system=None):
        with self._connect() as db:
            if system is None:
                rows = db.execute("""SELECT system, device_id, COUNT(*) message_count,
                    MAX(received_at) last_seen FROM telemetry GROUP BY system, device_id""").fetchall()
            else:
                rows = db.execute("""SELECT system, device_id, COUNT(*) message_count,
                    MAX(received_at) last_seen FROM telemetry WHERE system = ?
                    GROUP BY system, device_id""", (system,)).fetchall()
        return [dict(row) for row in rows]

    def count(self, system=None):
        with self._connect() as db:
            row = db.execute("SELECT COUNT(*) n FROM telemetry" +
                (" WHERE system = ?" if system is not None else ""),
                (system,) if system is not None else ()).fetchone()
        return int(row["n"])
