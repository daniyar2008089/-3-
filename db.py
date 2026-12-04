import sqlite3
from contextlib import closing
from pathlib import Path

DB_PATH = Path(__file__).parent / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    id             INTEGER PRIMARY KEY,
    threshold_low  REAL NOT NULL DEFAULT 200,
    threshold_high REAL NOT NULL DEFAULT 800
);
CREATE TABLE IF NOT EXISTS measurements (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    light_level REAL NOT NULL,
    angle       REAL NOT NULL,
    state       TEXT NOT NULL CHECK (state IN ('low','normal','high'))
);
CREATE TABLE IF NOT EXISTS events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    measurements_id INTEGER NOT NULL,
    message         TEXT NOT NULL,
    FOREIGN KEY (measurements_id) REFERENCES measurements(id) ON DELETE CASCADE
);
INSERT OR IGNORE INTO settings (id, threshold_low, threshold_high) VALUES (1, 200, 800);
"""

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    """Файл есть -> ничего не трогает, данные копятся. Файла нет -> создаёт app.db."""
    with closing(connect()) as conn:
        conn.executescript(SCHEMA)
        conn.commit()

def get_settings():
    with closing(connect()) as conn:
        return dict(conn.execute("SELECT * FROM settings WHERE id = 1").fetchone())

def add_measurement(light_level, angle, state):
    with closing(connect()) as conn:
        cur = conn.execute(
            "INSERT INTO measurements (light_level, angle, state) VALUES (?, ?, ?)",
            (light_level, angle, state))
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
            SELECT m.id, m.created_at, m.light_level, m.angle, m.state,
                   COALESCE(e.message, '') AS message
            FROM measurements m
            LEFT JOIN events e ON e.measurements_id = m.id
            ORDER BY m.id DESC LIMIT ?
        """, (limit,))
        return [dict(r) for r in rows]