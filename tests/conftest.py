# -*- coding: utf-8 -*-
"""换槽三测共用夹具：独立临时库 + 可写后端路径。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


@pytest.fixture()
def db_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CHEESECAVE_DATA", str(tmp_path))
    monkeypatch.setenv("LAB_FRONTEND", str(Path(__file__).resolve().parents[1] / "frontend"))
    import db  # noqa: E402

    # 测试收集期模块已导入（DATA 指向默认 /data），直接改模块属性，
    # 所有 `from db import connect` 持有的函数都读同一份 globals。
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "cheesecave.sqlite3")
    db.ensure_db()
    return tmp_path
