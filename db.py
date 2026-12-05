import sqlite3
from contextlib import closing
from pathlib import Path

DB_PATH = Path(__file__).parent / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    id             INTEGER PRIMARY KEY,
    threshold_low  REAL NOT NULL DEFAULT 100,
    threshold_high REAL NOT NULL DEFAULT 150
);
CREATE TABLE IF NOT EXISTS measurements (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    room        TEXT NOT NULL DEFAULT 'archive',
    distance    REAL NOT NULL,
    state       TEXT NOT NULL CHECK (state IN ('on','off'))
);
CREATE TABLE IF NOT EXISTS events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    measurements_id INTEGER NOT NULL,
    message         TEXT NOT NULL,
    FOREIGN KEY (measurements_id) REFERENCES measurements(id) ON DELETE CASCADE
);
INSERT OR IGNORE INTO settings (id, threshold_low, threshold_high) VALUES (1, 100, 150);
"""

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with closing(connect()) as conn:
        conn.executescript(SCHEMA)
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(measurements)")]
        if "light_level" in cols:
            raise SystemExit("Старая база. Удали app.db один раз и запусти снова.")
        conn.commit()

def get_settings():
    with closing(connect()) as conn:
        return dict(conn.execute("SELECT * FROM settings WHERE id = 1").fetchone())

def add_measurement(room, distance, state):
    with closing(connect()) as conn:
        cur = conn.execute(
            "INSERT INTO measurements (room, distance, state) VALUES (?, ?, ?)",
            (room, distance, state))
        conn.commit()
        return cur.lastrowid

def add_event(measurements_id, message):
    with closing(connect()) as conn:
        cur = conn.execute("INSERT INTO events (measurements_id, message) VALUES (?, ?)",
                           (measurements_id, message))
        conn.commit()
        return cur.lastrowid

def last_records(limit=50):
    with closing(connect()) as conn:
        rows = conn.execute("""
            SELECT m.id, m.created_at, m.room, m.distance, m.state,
                   COALESCE(e.message, '') AS message
            FROM measurements m
            LEFT JOIN events e ON e.measurements_id = m.id
            ORDER BY m.id DESC LIMIT ?
        """, (limit,))
        return [dict(r) for r in rows]