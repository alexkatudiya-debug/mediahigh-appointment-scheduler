import os
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone

UTC = timezone.utc

class ValidationError(ValueError):
    pass

class BookingError(RuntimeError):
    pass

class AppointmentRepository:
    def __init__(self, database_path=None):
        self.database_path = database_path or os.getenv("MEDIAHIGH_DB", "instance/mediahigh.db")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self):
        db = sqlite3.connect(self.database_path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        return db

    def initialize(self):
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS appointments(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              customer_name TEXT NOT NULL,
              start_utc TEXT NOT NULL,
              end_utc TEXT NOT NULL,
              created_at TEXT NOT NULL,
              deleted_at TEXT,
              retention_until TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_appointment_times
              ON appointments(start_utc,end_utc,deleted_at);
            CREATE TABLE IF NOT EXISTS holidays(
              local_date TEXT PRIMARY KEY, name TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS working_hours(
              weekday INTEGER PRIMARY KEY, open_time TEXT NOT NULL,
              close_time TEXT NOT NULL, enabled INTEGER NOT NULL
            );
            """)

    def add_holiday(self, date_text, name="Holiday"):
        try:
            datetime.strptime(date_text, "%Y-%m-%d")
        except (TypeError, ValueError):
            raise ValueError("Holiday date must use YYYY-MM-DD")
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO holidays VALUES(?,?)", (date_text, name))

    def is_holiday(self, date_text):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM holidays WHERE local_date=?", (date_text,)).fetchone() is not None

    def get_working_hours(self, weekday, defaults):
        with self.connect() as db:
            row = db.execute("SELECT * FROM working_hours WHERE weekday=?", (weekday,)).fetchone()
        if row:
            return (row["open_time"], row["close_time"]) if row["enabled"] else None
        return defaults.get(weekday)

    def save_working_hours(self, weekday, opening, closing, enabled=True):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO working_hours VALUES(?,?,?,?)",
                       (weekday, opening, closing, int(enabled)))

    def has_conflict(self, start_utc, end_utc, buffer_minutes=0, exclude_id=None):
        start = (datetime.fromisoformat(start_utc) - timedelta(minutes=buffer_minutes)).isoformat()
        end = (datetime.fromisoformat(end_utc) + timedelta(minutes=buffer_minutes)).isoformat()
        sql = "SELECT 1 FROM appointments WHERE deleted_at IS NULL AND start_utc < ? AND end_utc > ?"
        args = [end, start]
        if exclude_id is not None:
            sql += " AND id != ?"
            args.append(exclude_id)
        with self.connect() as db:
            return db.execute(sql, args).fetchone() is not None

    def create_booking(self, customer_name, start_utc, end_utc, service):
        now = datetime.now(UTC)
        retention_until = now + timedelta(days=365 * 7 + 2)
        # Conflict check and insert are serialized in one write transaction.
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            buffered_start = (datetime.fromisoformat(start_utc) -
                              timedelta(minutes=service.config.buffer_minutes)).isoformat()
            buffered_end = (datetime.fromisoformat(end_utc) +
                            timedelta(minutes=service.config.buffer_minutes)).isoformat()
            conflict = db.execute("""
              SELECT 1 FROM appointments
              WHERE deleted_at IS NULL AND start_utc < ? AND end_utc > ?
            """, (buffered_end, buffered_start)).fetchone()
            if conflict:
                raise BookingError("This appointment overlaps an existing booking or its buffer time.")
            cur = db.execute("""
              INSERT INTO appointments(customer_name,start_utc,end_utc,created_at,retention_until)
              VALUES(?,?,?,?,?)
            """, (customer_name, start_utc, end_utc, now.isoformat(), retention_until.isoformat()))
            return cur.lastrowid

    def get_booking(self, booking_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM appointments WHERE id=?", (booking_id,)).fetchone()
            return dict(row) if row else None

    def soft_delete(self, booking_id):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute("UPDATE appointments SET deleted_at=? WHERE id=? AND deleted_at IS NULL",
                             (datetime.now(UTC).isoformat(), booking_id))
            return cur.rowcount == 1

    def restore(self, booking_id, service):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM appointments WHERE id=? AND deleted_at IS NOT NULL",
                             (booking_id,)).fetchone()
            if row is None:
                raise ValidationError("Deleted booking not found")
            start = (datetime.fromisoformat(row["start_utc"]) -
                     timedelta(minutes=service.config.buffer_minutes)).isoformat()
            end = (datetime.fromisoformat(row["end_utc"]) +
                   timedelta(minutes=service.config.buffer_minutes)).isoformat()
            conflict = db.execute("""
              SELECT 1 FROM appointments
              WHERE deleted_at IS NULL AND id != ? AND start_utc < ? AND end_utc > ?
            """, (booking_id, end, start)).fetchone()
            if conflict:
                raise BookingError("Cannot restore: this time now conflicts with another active booking.")
            db.execute("UPDATE appointments SET deleted_at=NULL WHERE id=?", (booking_id,))
