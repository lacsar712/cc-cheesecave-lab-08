# -*- coding: utf-8 -*-
from __future__ import annotations

ALLOWED = {
    'milk_tank': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'curd_cut': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'press_form': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'brine_bath': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'cave_rack': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'flip_patrol': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'ripen_judge': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
    'crate_seal': ['失败', '已完成', '已封', '已签发', '待上架', '待入', '待压', '待开', '待成', '待捻', '待校', '待测', '待记', '待走', '未判', '未检', '未测', '未清', '未满', '未稳', '未记', '未评', '未齐', '正式', '草稿', '试凝', '试拆', '试焙', '试煮', '试配', '进行中', '降温中'],
}


def validate_status(table: str, status: str) -> None:
    allowed = ALLOWED.get(table)
    if allowed is None:
        return
    if status not in allowed:
        raise ValueError(f"状态不允许: {status}")


def transition_note(table: str, old: str, new: str) -> str:
    return f"{table} {old} -> {new}"


def _as_bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on", "是", "真"}
    return bool(value)


def missing_move_ends(payload: dict) -> list[str]:
    """换槽缺端判定：旧槽出边 / 新槽入边缺任一即返回缺端名。"""
    missing: list[str] = []
    if not _as_bool((payload or {}).get("outbound")):
        missing.append("旧槽出边")
    if not _as_bool((payload or {}).get("inbound")):
        missing.append("新槽入边")
    return missing


def validate_move_payload(payload: dict) -> None:
    """正式换槽写口门闩：字段齐 + 双端齐，缺端整笔拒写。"""
    data = payload or {}
    for field, label in (
        ("press_no", "press_no"),
        ("from_brine", "from_brine"),
        ("to_brine", "brine_no"),
    ):
        if data.get(field) in (None, ""):
            raise ValueError(f"{label}不能为空")
    missing = missing_move_ends(data)
    if missing:
        raise ValueError("换槽缺端：" + "、".join(missing) + "；缺端整笔拒写，正式零增")


def rack_inventory_blockers(has_draft_half: bool, has_formal: bool) -> list[str]:
    """窖位库存齐套门闩：存在未升正的单端凭证时不得亮绿。"""
    out: list[str] = []
    if has_draft_half:
        out.append("换槽缺端：旁路凭证未双端齐，库存挂旧槽，禁止刷齐套绿")
    return out


def policy_bundle() -> dict:
    return {
        "product": 'cc-cheesecave-lab',
        "title": '奶酪成熟窖',
        "chain": '鲜奶收罐 → 凝乳切割 → 压榨成型 → 盐渍 → 上架入窖 → 翻转巡检 → 成熟终点 → 出窖封箱',
        "forbid": '扣留匣/铅封/放行证/F0/渥堆/轧染',
        "tables": list(ALLOWED.keys()),
    }
