# -*- coding: utf-8 -*-
"""甲路径：盐渍槽点换槽，缺端则迁移不落。

验收钉死：
- 缺任一端（旧槽出边 / 新槽入边）→ 整笔拒写，拒因含“缺端”；
- 正式迁移零增：brine_move 无正式行、brine_move_leg 零行；
- 窖位库存仍挂旧槽，压榨详情无迁移徽；
- 双端齐才同事务落正式，旧槽出边与新槽入边双写，列表无半迁移。
"""
from __future__ import annotations

import pytest

from db import connect


def _seed_batch():
    from services import brines_svc, presses_svc, racks_svc

    presses_svc.create_item(
        {"press_no": "PRES-A", "curd_no": "CURD-A", "press_bar": 1.2, "status": "待压"},
        "tester",
    )
    brines_svc.create_item(
        {"brine_no": "BRIN-OLD", "press_no": "PRES-A", "salt_pct": 18.0, "status": "未满"},
        "tester",
    )
    brines_svc.create_item(
        {"brine_no": "BRIN-NEW", "press_no": "PRES-A", "salt_pct": 20.0, "status": "未满"},
        "tester",
    )
    rack = racks_svc.create_item(
        {"rack_no": "RACK-A", "brine_no": "BRIN-OLD", "shelf": "S-1", "status": "待上架"},
        "tester",
    )
    return rack["id"]


def _leg_count() -> int:
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) AS c FROM brine_move_leg").fetchone()["c"]


def _formal_count() -> int:
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM brine_move WHERE status='正式'"
        ).fetchone()["c"]


def test_alpha_missing_outbound_rejected(db_env):
    """只有新槽入边、旧槽出边空缺：整笔拒写。"""
    from services import brines_svc, presses_svc, racks_svc

    rack_id = _seed_batch()
    payload = {
        "move_no": "MOVE-A1",
        "press_no": "PRES-A",
        "from_brine": "BRIN-OLD",
        "to_brine": "BRIN-NEW",
        "outbound": False,   # 旧槽出边缺
        "inbound": True,     # 新槽入边在
    }
    with pytest.raises(ValueError) as ei:
        brines_svc.move_brine(payload, "tester")
    assert "缺端" in str(ei.value)
    assert "旧槽出边" in str(ei.value)

    # 正式零增、边账零行
    assert _formal_count() == 0
    assert _leg_count() == 0
    # 拒写留痕，详情可点出缺端拒因
    with connect() as conn:
        rejected = conn.execute(
            "SELECT * FROM brine_move WHERE status='失败'"
        ).fetchall()
    assert len(rejected) == 1
    detail = brines_svc.get_move(rejected[0]["id"])
    assert "缺端" in (detail.get("reject_reason") or "")
    # 窖位仍挂旧槽
    assert racks_svc.get_item(rack_id)["brine_no"] == "BRIN-OLD"
    # 压榨详情无迁移徽
    assert presses_svc.migration_badge("PRES-A") is None
    # 正式列表无半迁移
    assert brines_svc.list_moves() == []


def test_alpha_missing_inbound_rejected(db_env):
    """只有旧槽出边、新槽入边空缺：对称拒写。"""
    from services import brines_svc, racks_svc

    rack_id = _seed_batch()
    payload = {
        "move_no": "MOVE-A2",
        "press_no": "PRES-A",
        "from_brine": "BRIN-OLD",
        "to_brine": "BRIN-NEW",
        "outbound": True,
        "inbound": False,
    }
    with pytest.raises(ValueError) as ei:
        brines_svc.move_brine(payload, "tester")
    assert "缺端" in str(ei.value)
    assert "新槽入边" in str(ei.value)
    assert _formal_count() == 0
    assert _leg_count() == 0
    assert racks_svc.get_item(rack_id)["brine_no"] == "BRIN-OLD"


def test_alpha_dual_ended_move_atomic(db_env):
    """两端齐：同一事务写旧槽出边 + 新槽入边，正式只一路。"""
    from services import brines_svc, presses_svc, racks_svc

    rack_id = _seed_batch()
    payload = {
        "move_no": "MOVE-A3",
        "press_no": "PRES-A",
        "from_brine": "BRIN-OLD",
        "to_brine": "BRIN-NEW",
        "outbound": True,
        "inbound": True,
    }
    move = brines_svc.move_brine(payload, "tester")
    assert move["status"] == "正式"

    with connect() as conn:
        legs = conn.execute(
            "SELECT side, brine_no FROM brine_move_leg WHERE move_id=? ORDER BY side",
            (move["id"],),
        ).fetchall()
        legs = [dict(r) for r in legs]
    assert {(l["side"], l["brine_no"]) for l in legs} == {
        ("出边", "BRIN-OLD"),
        ("入边", "BRIN-NEW"),
    }

    # 正式列表恰一路，无半迁移
    formal = brines_svc.list_moves()
    assert len(formal) == 1 and formal[0]["status"] == "正式"

    # 窖位读新槽集合
    assert racks_svc.get_item(rack_id)["brine_no"] == "BRIN-NEW"
    # 旧槽库存进只读归档
    with connect() as conn:
        archive = conn.execute(
            "SELECT * FROM brine_stock_archive WHERE press_no=? AND brine_no='BRIN-OLD'",
            ("PRES-A",),
        ).fetchall()
    assert len(archive) == 1
    # 压榨详情出现迁移徽
    badge = presses_svc.migration_badge("PRES-A")
    assert badge is not None
    assert badge["from_brine"] == "BRIN-OLD" and badge["to_brine"] == "BRIN-NEW"
    # 跨表双写账实对账
    recon = brines_svc.reconcile()
    assert recon["ok"] is True, recon
