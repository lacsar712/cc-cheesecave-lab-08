# -*- coding: utf-8 -*-
"""争用：两会话抢同批双换槽，至多一路正式。

验收钉死：
- 同 press_no 并发两笔双端换槽，恰好一笔成功，另一笔抛错；
- 正式迁移只一路、边账只两条（旧出+新入），库存不被双扣；
- 旁路凭证并发升正同样至多一路。
"""
from __future__ import annotations

import threading

import pytest

from db import connect


def _seed_batch():
    from services import brines_svc, presses_svc, racks_svc

    presses_svc.create_item(
        {"press_no": "PRES-R", "curd_no": "CURD-R", "press_bar": 1.6, "status": "待压"},
        "tester",
    )
    for brine in ("BRIN-R1", "BRIN-R2", "BRIN-R3"):
        brines_svc.create_item(
            {"brine_no": brine, "press_no": "PRES-R", "salt_pct": 19.0, "status": "未满"},
            "tester",
        )
    racks_svc.create_item(
        {"rack_no": "RACK-R", "brine_no": "BRIN-R1", "shelf": "S-3", "status": "待上架"},
        "tester",
    )


def _payload(move_no: str, dst: str) -> dict:
    return {
        "move_no": move_no,
        "press_no": "PRES-R",
        "from_brine": "BRIN-R1",
        "to_brine": dst,
        "outbound": True,
        "inbound": True,
    }


def test_race_two_sessions_one_winner(db_env):
    _seed_batch()
    from services import brines_svc

    errors: list[Exception] = []
    winners: list[dict] = []
    barrier = threading.Barrier(2)

    def worker(move_no: str, dst: str):
        # 每线程独立连接（sqlite3 连接不可跨线程共享）
        barrier.wait()
        try:
            winners.append(brines_svc.move_brine(_payload(move_no, dst), "tester"))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=worker, args=("MOVE-R1", "BRIN-R2"))
    t2 = threading.Thread(target=worker, args=("MOVE-R2", "BRIN-R3"))
    t1.start(); t2.start()
    t1.join(timeout=30); t2.join(timeout=30)

    assert len(winners) == 1, winners
    assert len(errors) == 1
    with connect() as conn:
        formal = conn.execute(
            "SELECT COUNT(*) AS c FROM brine_move WHERE status='正式' AND press_no='PRES-R'"
        ).fetchone()["c"]
        legs = conn.execute(
            "SELECT COUNT(*) AS c FROM brine_move_leg l JOIN brine_move m ON m.id=l.move_id "
            "WHERE m.press_no='PRES-R'"
        ).fetchone()["c"]
    assert formal == 1
    assert legs == 2  # 旧槽出边 + 新槽入边，无双扣

    recon = brines_svc.reconcile()
    assert recon["ok"] is True, recon


def test_race_concurrent_promotion_one_winner(db_env):
    _seed_batch()
    from services import brines_svc

    ids = []
    for no in ("VOU-R1", "VOU-R2"):
        v = brines_svc.draft_move_intent({
            "voucher_no": no,
            "press_no": "PRES-R",
            "from_brine": "BRIN-R1",
            "to_brine": "BRIN-R2",
            "outbound": True,
            "inbound": True,
        }, "tester")
        ids.append(v["id"])

    errors: list[Exception] = []
    winners: list[dict] = []
    barrier = threading.Barrier(2)

    def worker(vid: int):
        barrier.wait()
        try:
            winners.append(brines_svc.promote_intent(vid, "tester"))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=worker, args=(ids[0],))
    t2 = threading.Thread(target=worker, args=(ids[1],))
    t1.start(); t2.start()
    t1.join(timeout=30); t2.join(timeout=30)

    assert len(winners) == 1
    assert len(errors) == 1
    with connect() as conn:
        formal = conn.execute(
            "SELECT COUNT(*) AS c FROM brine_move WHERE status='正式' AND press_no='PRES-R'"
        ).fetchone()["c"]
    assert formal == 1
