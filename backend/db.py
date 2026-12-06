# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("CHEESECAVE_DATA") or "/data")
DB_PATH = DATA / "cheesecave.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS milk_tank(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tank_no TEXT NOT NULL,
  farm TEXT NOT NULL,
  liters REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS curd_cut(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  curd_no TEXT NOT NULL,
  tank_no TEXT NOT NULL,
  cut_min REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS press_form(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  press_no TEXT NOT NULL,
  curd_no TEXT NOT NULL,
  press_bar REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS brine_bath(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  brine_no TEXT NOT NULL,
  press_no TEXT NOT NULL,
  salt_pct REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS cave_rack(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rack_no TEXT NOT NULL,
  brine_no TEXT NOT NULL,
  shelf TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS flip_patrol(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  flip_no TEXT NOT NULL,
  rack_no TEXT NOT NULL,
  flip_n REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS ripen_judge(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ripen_no TEXT NOT NULL,
  rack_no TEXT NOT NULL,
  days REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS crate_seal(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  crate_no TEXT NOT NULL,
  ripen_no TEXT NOT NULL,
  box_code TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT, row_id INTEGER, action TEXT, detail TEXT, actor TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS brine_move(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  move_no TEXT NOT NULL,
  press_no TEXT NOT NULL,
  from_brine TEXT NOT NULL,
  to_brine TEXT NOT NULL,
  status TEXT NOT NULL,
  reject_reason TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS brine_move_leg(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  move_id INTEGER NOT NULL,
  side TEXT NOT NULL,
  brine_no TEXT NOT NULL,
  actor TEXT,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS brine_move_voucher(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  voucher_no TEXT NOT NULL,
  press_no TEXT NOT NULL,
  from_brine TEXT NOT NULL,
  to_brine TEXT NOT NULL,
  outbound INTEGER NOT NULL,
  inbound INTEGER NOT NULL,
  status TEXT NOT NULL,
  move_id INTEGER,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS brine_stock_archive(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  press_no TEXT NOT NULL,
  brine_no TEXT NOT NULL,
  move_id INTEGER,
  reason TEXT,
  actor TEXT,
  created_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_brine_move_one_formal
  ON brine_move(press_no) WHERE status='正式';
"""


def _data_dir() -> Path:
    return Path(os.environ.get("CHEESECAVE_DATA") or DATA)


def _db_path() -> Path:
    return _data_dir() / DB_PATH.name


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    data = _data_dir()
    data.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def ensure_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def audit(table: str, row_id: int, action: str, detail: str, actor: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) VALUES (?,?,?,?,?,?)",
            (table, row_id, action, detail, actor, now_iso()),
        )
        conn.commit()
