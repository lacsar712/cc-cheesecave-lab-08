# -*- coding: utf-8 -*-
"""乙路径：换槽意图沉旁路凭证，双轨分流，正式零改。

验收钉死：
- 单端意图只落 brine_move_voucher（草稿），正式表/边账/库存零改；
- racks 库存视图不得把单端迁移刷成“齐套绿”，必须挂阻断（假绿红）；
- 两端齐后升正（promote）才改读新槽集合，旧槽库存进只读归档；
- 禁止单端直写正式口；压榨详情在升正前无迁移徽。
"""
from __future__ import annotations

import pytest

from db import connect


def _seed_batch():
    from services import brines_svc, presses_svc, racks_svc

    presses_svc.create_item(
        {"press_no": "PRES-B", "curd_no": "CURD-B", "press_bar": 1.4, "status": "待压"},
        "tester",
    )
    brines_svc.create_item(
        {"brine_no": "BRIN-B1", "press_no": "PRES-B", "salt_pct": 18.0, "status": "未满"},
        "tester",
    )
    brines_svc.create_item(
        {"brine_no": "BRIN-B2", "press_no": "PRES-B", "salt_pct": 21.0, "status": "未满"},
        "tester",
    )
    racks_svc.create_item(
        {"rack_no": "RACK-B", "brine_no": "BRIN-B1", "shelf": "S-2", "status": "待上架"},
        "tester",
    )


def _formal_state() -> tuple[int, int]:
    with connect() as conn:
        moves = conn.execute(
            "SELECT COUNT(*) AS c FROM brine_move WHERE status='正式'"
        ).fetchone()["c"]
        legs = conn.execute("SELECT COUNT(*) AS c FROM brine_move_leg").fetchone()["c"]
    return moves, legs


def test_beta_single_end_intent_stays_draft(db_env):
    _seed_batch()
    from services import brines_svc

    v = brines_svc.draft_move_intent({
        "voucher_no": "VOU-B1",
        "press_no": "PRES-B",
        "from_brine": "BRIN-B1",
        "to_brine": "BRIN-B2",
        "outbound": False,
        "inbound": True,  # 只到新槽入边
    }, "tester")
    assert v["status"] == "草稿"
    assert v["outbound"] in (0, False) and v["inbound"] in (1, True)

    # 正式零改
    moves, legs = _formal_state()
    assert moves == 0 and legs == 0
    # 窖位库存仍挂旧槽
    from services import racks_svc
    view = racks_svc.inventory_view("PRES-B")
    assert view["current_brine"] == "BRIN-B1"


def test_beta_racks_no_false_green_for_half_move(db_env):
    """假绿红：单端旁路凭证存在时，窖位齐套判定不得为绿。"""
    _seed_batch()
    from services import brines_svc, racks_svc

    brines_svc.draft_move_intent({
        "voucher_no": "VOU-B2",
        "press_no": "PRES-B",
        "from_brine": "BRIN-B1",
        "to_brine": "BRIN-B2",
        "outbound": True,
        "inbound": False,
    }, "tester")

    view = racks_svc.inventory_view("PRES-B")
    assert view["ready"] is False
    blockers = "|".join(view.get("blockers") or [])
    assert "缺端" in blockers
    # 齐套概览同样不得亮绿
    board = racks_svc.readiness_board()
    brine_check = next(c for c in board["checks"] if c["title"] == "brines")
    assert brine_check["ok"] is False


def test_beta_promote_only_after_both_ends(db_env):
    _seed_batch()
    from services import brines_svc, presses_svc, racks_svc

    v = brines_svc.draft_move_intent({
        "voucher_no": "VOU-B3",
        "press_no": "PRES-B",
        "from_brine": "BRIN-B1",
        "to_brine": "BRIN-B2",
        "outbound": True,
        "inbound": True,
    }, "tester")
    # 草稿阶段仍无迁移徽、库存未改
    assert presses_svc.migration_badge("PRES-B") is None
    assert racks_svc.inventory_view("PRES-B")["current_brine"] == "BRIN-B1"

    promoted = brines_svc.promote_intent(v["id"], "tester")
    assert promoted["status"] == "正式"
    # 升正后读新槽集合
    assert racks_svc.inventory_view("PRES-B")["current_brine"] == "BRIN-B2"
    # 旧槽库存进只读归档
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM brine_stock_archive WHERE press_no=? AND brine_no='BRIN-B1'",
            ("PRES-B",),
        ).fetchall()
    assert len(rows) == 1
    badge = presses_svc.migration_badge("PRES-B")
    assert badge and badge["to_brine"] == "BRIN-B2"
    recon = brines_svc.reconcile()
    assert recon["ok"] is True, recon


def test_beta_single_end_promotion_refused(db_env):
    """单端凭证禁止升正；禁止单端直写正式口。"""
    _seed_batch()
    from services import brines_svc

    v = brines_svc.draft_move_intent({
        "voucher_no": "VOU-B4",
        "press_no": "PRES-B",
        "from_brine": "BRIN-B1",
        "to_brine": "BRIN-B2",
        "outbound": False,
        "inbound": True,
    }, "tester")
    with pytest.raises(ValueError) as ei:
        brines_svc.promote_intent(v["id"], "tester")
    assert "缺端" in str(ei.value)
    moves, legs = _formal_state()
    assert moves == 0 and legs == 0

    # 单端直写正式口同样被拒
    with pytest.raises(ValueError):
        brines_svc.move_brine({
            "move_no": "MOVE-BX",
            "press_no": "PRES-B",
            "from_brine": "BRIN-B1",
            "to_brine": "BRIN-B2",
            "outbound": False,
            "inbound": True,
        }, "tester")
    moves, legs = _formal_state()
    assert moves == 0 and legs == 0
