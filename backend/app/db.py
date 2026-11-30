"""SQLite 数据层。表结构与 PRD §7.2 一致，单用户 MVP（user_id 固定为 1）。"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(os.environ.get("PACEFIT_DATA_DIR", Path(__file__).resolve().parents[2] / "data"))
DB_PATH = DATA_DIR / "pacefit.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS user (
    id INTEGER PRIMARY KEY,
    email TEXT UNIQUE,
    oauth_provider TEXT,
    oauth_id TEXT,
    default_calendar_id TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS plan (
    id INTEGER PRIMARY KEY,
    user_id INTEGER REFERENCES user(id),
    title TEXT,
    category TEXT,            -- 'reading' | 'skill' | 'fitness' | 'exam' | 'other'
    goal_desc TEXT,
    source_raw TEXT,
    source_llm TEXT,          -- 'claude' | 'chatgpt' | 'doubao' | 'gemini' | 'unknown'
    start_date DATE,
    end_date DATE,
    feasibility_score REAL,
    status TEXT DEFAULT 'active',  -- 'drafting' | 'active' | 'paused' | 'done'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS task (
    id INTEGER PRIMARY KEY,
    plan_id INTEGER REFERENCES plan(id),
    parent_task_id INTEGER REFERENCES task(id),
    title TEXT,
    description TEXT,
    estimated_min INTEGER,
    priority TEXT DEFAULT 'P1',        -- 'P0' | 'P1' | 'P2'
    preferred_time TEXT DEFAULT 'any', -- 'morning' | 'afternoon' | 'evening' | 'any'
    tags TEXT,
    sort_order INTEGER DEFAULT 0,
    status TEXT DEFAULT 'pending',     -- 'pending' | 'scheduled' | 'doing' | 'done' | 'cancelled'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS task_instance (
    id INTEGER PRIMARY KEY,
    task_id INTEGER REFERENCES task(id),
    scheduled_start TIMESTAMP,
    scheduled_end TIMESTAMP,
    actual_start TIMESTAMP,
    actual_end TIMESTAMP,
    calendar_event_id TEXT,
    completion_pct REAL DEFAULT 0,
    status TEXT DEFAULT 'scheduled'    -- 'scheduled' | 'doing' | 'done' | 'skipped' | 'rescheduled'
);

CREATE TABLE IF NOT EXISTS resource (
    id INTEGER PRIMARY KEY,
    title TEXT,
    url TEXT,
    type TEXT,            -- 'video' | 'doc' | 'exercise' | 'book' | 'course'
    duration_min INTEGER,
    difficulty TEXT,      -- 'beginner' | 'intermediate' | 'advanced'
    category TEXT,        -- 'reading' | 'skill' | 'fitness' | 'exam' | 'general'
    tags TEXT,
    quality_score REAL DEFAULT 4.0,
    embedding_id TEXT,
    submitted_by INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS task_resource (
    task_id INTEGER REFERENCES task(id),
    resource_id INTEGER REFERENCES resource(id),
    adopted BOOLEAN DEFAULT 1,
    PRIMARY KEY (task_id, resource_id)
);

CREATE TABLE IF NOT EXISTS completion_log (
    id INTEGER PRIMARY KEY,
    user_id INTEGER,
    task_instance_id INTEGER,
    planned_min INTEGER,
    actual_min INTEGER,
    feedback TEXT,
    logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS load_profile (
    user_id INTEGER PRIMARY KEY,
    completion_rate REAL DEFAULT 0.7,
    avg_daily_capacity_min INTEGER DEFAULT 120,
    energy_pattern_json TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS settings (
    user_id INTEGER PRIMARY KEY,
    weekday_windows TEXT DEFAULT '[["19:30","22:00"]]',
    weekend_windows TEXT DEFAULT '[["09:30","12:00"],["14:00","17:30"]]'
);

CREATE TABLE IF NOT EXISTS calendar_snapshot (
    id INTEGER PRIMARY KEY CHECK (id=1),
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    timezone TEXT NOT NULL,
    imported_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS calendar_busy (
    start_at TIMESTAMP NOT NULL,
    end_at TIMESTAMP NOT NULL,
    PRIMARY KEY (start_at, end_at)
);
"""


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.executescript(SCHEMA)
        # 单用户 MVP：保证默认用户与画像存在
        conn.execute("INSERT OR IGNORE INTO user (id, email) VALUES (1, 'local@pacefit')")
        conn.execute("INSERT OR IGNORE INTO load_profile (user_id) VALUES (1)")
        conn.execute("INSERT OR IGNORE INTO settings (user_id) VALUES (1)")


def rows_to_dicts(rows):
    return [dict(r) for r in rows]
