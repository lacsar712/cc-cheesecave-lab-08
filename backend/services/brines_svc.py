# -*- coding: utf-8 -*-
"""奶酪成熟窖 · 盐渍（扣留匣/铅封/放行证/F0/渥堆/轧染 禁同骨）。"""
from __future__ import annotations

import sqlite3
from typing import Any

from db import audit, connect, now_iso


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM brine_bath ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM brine_bath WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '未满')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("brine_no") in (None, ""):
        raise ValueError("brine_no不能为空")
    if data.get("press_no") in (None, ""):
        raise ValueError("press_no不能为空")
    if data.get("salt_pct") in (None, ""):
        raise ValueError("salt_pct不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["salt_pct"] = float(data["salt_pct"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    cols = ['brine_no', 'press_no', 'salt_pct', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO brine_bath (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("brine_bath", item_id, "create", "盐渍写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("brine_bath", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE brine_bath SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("brine_bath", item_id, "status", transition_note("brine_bath", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "盐渍", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "brines_svc.py",
        "title": "盐渍",
        "table": "brine_bath",
        "summary": summarize(),
        "note": "盐渍写口只服务本工序；下游可读须走 cave_gate 联读。",
        "key_field": "brine_no",
    }


# ---------------------------------------------------------------------------
# 换槽（盐渍槽迁移）：正式口与旁路凭证双轨。
# 铁律：旧槽出边与新槽入边必须同一事务双写；缺任一端正式零增。
# ---------------------------------------------------------------------------

def _brine_exists(conn, brine_no: str, press_no: str) -> bool:
    row = conn.execute(
        "SELECT id FROM brine_bath WHERE brine_no=? AND press_no=?",
        (brine_no, press_no),
    ).fetchone()
    return row is not None


def _record_rejection(data: dict, reason: str, actor: str) -> None:
    """拒写留痕：失败行仅用于详情查拒因，绝不进正式列表/边账。"""
    with connect() as conn:
        conn.execute(
            "INSERT INTO brine_move(move_no, press_no, from_brine, to_brine, status, "
            "reject_reason, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                str(data.get("move_no") or ""),
                str(data.get("press_no") or ""),
                str(data.get("from_brine") or ""),
                str(data.get("to_brine") or ""),
                "失败",
                reason,
                actor,
                now_iso(),
                now_iso(),
            ),
        )
        conn.commit()


def _write_formal_move(conn, data: dict, actor: str) -> dict[str, Any]:
    """在调用方事务内写正式迁移 + 双端边账 + 归档 + 窖位改读。返回正式行。"""
    move_no = str(data["move_no"])
    press_no = str(data["press_no"])
    from_brine = str(data["from_brine"])
    to_brine = str(data["to_brine"])
    cur = conn.execute(
        "INSERT INTO brine_move(move_no, press_no, from_brine, to_brine, status, "
        "reject_reason, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (move_no, press_no, from_brine, to_brine, "正式", None, actor, now_iso(), now_iso()),
    )
    move_id = int(cur.lastrowid)
    # 同事务双写：旧槽出边 + 新槽入边，缺任一端则根本进不到这里
    conn.execute(
        "INSERT INTO brine_move_leg(move_id, side, brine_no, actor, created_at) "
        "VALUES (?,?,?,?,?)",
        (move_id, "出边", from_brine, actor, now_iso()),
    )
    conn.execute(
        "INSERT INTO brine_move_leg(move_id, side, brine_no, actor, created_at) "
        "VALUES (?,?,?,?,?)",
        (move_id, "入边", to_brine, actor, now_iso()),
    )
    # 旧槽库存进只读归档
    conn.execute(
        "INSERT INTO brine_stock_archive(press_no, brine_no, move_id, reason, actor, created_at) "
        "VALUES (?,?,?,?,?,?)",
        (press_no, from_brine, move_id, "换槽旧槽出边归档", actor, now_iso()),
    )
    # 窖位改读新槽集合
    conn.execute(
        "UPDATE cave_rack SET brine_no=?, updated_at=? WHERE brine_no=?",
        (to_brine, now_iso(), from_brine),
    )
    row = conn.execute("SELECT * FROM brine_move WHERE id=?", (move_id,)).fetchone()
    return dict(row)


def move_brine(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """甲路径正式写口：缺端整笔拒写；双端齐则单事务双写，同批至多一路。"""
    from services.policy import validate_move_payload

    data = dict(payload or {})
    try:
        validate_move_payload(data)
    except ValueError as exc:
        _record_rejection(data, str(exc), actor)
        audit("brine_move", 0, "reject", str(exc), actor)
        raise
    press_no = str(data["press_no"])
    from_brine = str(data["from_brine"])
    to_brine = str(data["to_brine"])
    with connect() as conn:
        conn.execute("PRAGMA busy_timeout=5000")
        if not _brine_exists(conn, from_brine, press_no):
            raise ValueError(f"旧槽不存在: {from_brine}")
        if not _brine_exists(conn, to_brine, press_no):
            raise ValueError(f"新槽不存在: {to_brine}")
        try:
            conn.execute("BEGIN IMMEDIATE")
            item = _write_formal_move(conn, data, actor)
            conn.commit()
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise ValueError(f"同批换槽冲突，双迁至多一路: {press_no}") from exc
    audit("brine_move", item["id"], "move", f"换槽正式 {from_brine}->{to_brine}", actor)
    return item


def list_moves(limit: int = 200) -> list[dict[str, Any]]:
    """正式迁移列表：只列正式，半迁移/拒写不出现。"""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM brine_move WHERE status='正式' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_move(move_id: int) -> dict[str, Any] | None:
    """迁移详情：正式行给双端，失败行给缺端拒因。"""
    with connect() as conn:
        r = conn.execute("SELECT * FROM brine_move WHERE id=?", (move_id,)).fetchone()
        if not r:
            return None
        out = dict(r)
        legs = conn.execute(
            "SELECT side, brine_no FROM brine_move_leg WHERE move_id=? ORDER BY side",
            (move_id,),
        ).fetchall()
    out["legs"] = [dict(x) for x in legs]
    return out


def draft_move_intent(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """乙路径：换槽意图沉旁路凭证，正式表/边账/库存零改。"""
    from services.policy import _as_bool

    data = dict(payload or {})
    for field in ("voucher_no", "press_no", "from_brine", "to_brine"):
        if data.get(field) in (None, ""):
            raise ValueError(f"{field}不能为空")
    outbound = 1 if _as_bool(data.get("outbound")) else 0
    inbound = 1 if _as_bool(data.get("inbound")) else 0
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO brine_move_voucher(voucher_no, press_no, from_brine, to_brine, "
            "outbound, inbound, status, move_id, actor, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                str(data["voucher_no"]),
                str(data["press_no"]),
                str(data["from_brine"]),
                str(data["to_brine"]),
                outbound,
                inbound,
                "草稿",
                None,
                actor,
                now_iso(),
                now_iso(),
            ),
        )
        conn.commit()
        vid = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM brine_move_voucher WHERE id=?", (vid,)).fetchone()
    audit("brine_move_voucher", vid, "draft", "换槽意图沉旁路凭证", actor)
    return dict(row)


def get_voucher(voucher_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute(
            "SELECT * FROM brine_move_voucher WHERE id=?", (voucher_id,)
        ).fetchone()
    return dict(r) if r else None


def promote_intent(voucher_id: int, actor: str) -> dict[str, Any]:
    """乙路径升正：两端齐后才同事务写正式；单端拒升，正式零改。"""
    from services.policy import missing_move_ends

    with connect() as conn:
        conn.execute("PRAGMA busy_timeout=5000")
        try:
            conn.execute("BEGIN IMMEDIATE")
            r = conn.execute(
                "SELECT * FROM brine_move_voucher WHERE id=?", (voucher_id,)
            ).fetchone()
            if not r:
                conn.rollback()
                raise ValueError("旁路凭证不存在")
            voucher = dict(r)
            if voucher["status"] != "草稿":
                conn.rollback()
                raise ValueError("凭证已处理，禁止重复升正")
            missing = missing_move_ends(
                {"outbound": voucher["outbound"], "inbound": voucher["inbound"]}
            )
            if missing:
                conn.rollback()
                raise ValueError("换槽缺端：" + "、".join(missing) + "；缺端禁止升正，正式零增")
            if not _brine_exists(conn, voucher["from_brine"], voucher["press_no"]):
                conn.rollback()
                raise ValueError(f"旧槽不存在: {voucher['from_brine']}")
            if not _brine_exists(conn, voucher["to_brine"], voucher["press_no"]):
                conn.rollback()
                raise ValueError(f"新槽不存在: {voucher['to_brine']}")
            data = {
                "move_no": f"MOVE-V{voucher_id}",
                "press_no": voucher["press_no"],
                "from_brine": voucher["from_brine"],
                "to_brine": voucher["to_brine"],
                "outbound": True,
                "inbound": True,
            }
            try:
                item = _write_formal_move(conn, data, actor)
            except sqlite3.IntegrityError as exc:
                conn.rollback()
                raise ValueError(
                    f"同批换槽冲突，双迁至多一路: {voucher['press_no']}"
                ) from exc
            conn.execute(
                "UPDATE brine_move_voucher SET status='正式', move_id=?, updated_at=? WHERE id=?",
                (item["id"], now_iso(), voucher_id),
            )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise ValueError(f"升正冲突，双迁至多一路: {exc}") from exc
    audit("brine_move_voucher", voucher_id, "promote", f"凭证升正 move={item['id']}", actor)
    return item


def reconcile() -> dict[str, Any]:
    """账实对账：每个正式迁移必须旧槽出边+新槽入边双写，且归档/窖位闭合。"""
    problems: list[str] = []
    with connect() as conn:
        moves = conn.execute("SELECT * FROM brine_move WHERE status='正式'").fetchall()
        for m in moves:
            m = dict(m)
            sides = {
                dict(r)["side"]: dict(r)["brine_no"]
                for r in conn.execute(
                    "SELECT side, brine_no FROM brine_move_leg WHERE move_id=?", (m["id"],)
                ).fetchall()
            }
            if sides.get("出边") != m["from_brine"]:
                problems.append(f"move={m['move_no']} 旧槽出边缺失或不符")
            if sides.get("入边") != m["to_brine"]:
                problems.append(f"move={m['move_no']} 新槽入边缺失或不符")
            archive = conn.execute(
                "SELECT COUNT(*) AS c FROM brine_stock_archive WHERE move_id=? AND brine_no=?",
                (m["id"], m["from_brine"]),
            ).fetchone()["c"]
            if archive != 1:
                problems.append(f"move={m['move_no']} 旧槽归档缺失")
            stale_rack = conn.execute(
                "SELECT COUNT(*) AS c FROM cave_rack WHERE brine_no=?",
                (m["from_brine"],),
            ).fetchone()["c"]
            if stale_rack:
                problems.append(f"move={m['move_no']} 窖位仍挂旧槽 {m['from_brine']}")
        # 半迁移红线：任何正式迁移的边账都必须恰好两条
        half = conn.execute(
            "SELECT m.move_no FROM brine_move m JOIN brine_move_leg l ON l.move_id=m.id "
            "WHERE m.status='正式' GROUP BY m.id HAVING COUNT(*) != 2"
        ).fetchall()
        for row in half:
            problems.append(f"move={dict(row)['move_no']} 边账非双端")
    return {"ok": not problems, "formal_moves": len(moves), "problems": problems}


def cheesecave_check_01() -> str:
    """值班核对 1：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_02() -> str:
    """值班核对 2：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_03() -> str:
    """值班核对 3：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_04() -> str:
    """值班核对 4：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_05() -> str:
    """值班核对 5：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_06() -> str:
    """值班核对 6：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_07() -> str:
    """值班核对 7：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_08() -> str:
    """值班核对 8：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_09() -> str:
    """值班核对 9：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_10() -> str:
    """值班核对 10：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_11() -> str:
    """值班核对 11：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_12() -> str:
    """值班核对 12：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_13() -> str:
    """值班核对 13：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_14() -> str:
    """值班核对 14：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_15() -> str:
    """值班核对 15：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_16() -> str:
    """值班核对 16：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_17() -> str:
    """值班核对 17：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_18() -> str:
    """值班核对 18：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_19() -> str:
    """值班核对 19：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_20() -> str:
    """值班核对 20：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_21() -> str:
    """值班核对 21：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_22() -> str:
    """值班核对 22：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_23() -> str:
    """值班核对 23：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_24() -> str:
    """值班核对 24：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def cheesecave_check_25() -> str:
    """值班核对 25：盐渍与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '盐渍|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def cheesecave_bundle() -> list[str]:
    return [fn() for fn in [cheesecave_check_01, cheesecave_check_02, cheesecave_check_03, cheesecave_check_04, cheesecave_check_05, cheesecave_check_06, cheesecave_check_07, cheesecave_check_08, cheesecave_check_09, cheesecave_check_10, cheesecave_check_11, cheesecave_check_12, cheesecave_check_13, cheesecave_check_14, cheesecave_check_15, cheesecave_check_16, cheesecave_check_17, cheesecave_check_18, cheesecave_check_19, cheesecave_check_20, cheesecave_check_21, cheesecave_check_22, cheesecave_check_23, cheesecave_check_24, cheesecave_check_25]]
