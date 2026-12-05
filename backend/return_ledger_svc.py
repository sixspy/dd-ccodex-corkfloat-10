"""客退台账：按出库单汇总冲销令 / 隔离圈口径，出库页与客退页共用。"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend.return_fix_lock_svc import active_fix_for_order, list_return_locks
from backend.rules import RuleError


def _blank_status(conn: sqlite3.Connection, stack_id: int) -> tuple[int | None, str]:
    stack = conn.execute("SELECT * FROM finish_stacks WHERE id=?", (int(stack_id),)).fetchone()
    if not stack:
        return None, ""
    blank = conn.execute(
        "SELECT status FROM cork_blanks WHERE id=?", (int(stack["blank_id"]),)
    ).fetchone()
    return int(stack["grain_remain"]), (blank["status"] if blank else "")


def fix_states_for_order(conn: sqlite3.Connection, order_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM return_fix_orders WHERE order_id=? ORDER BY id DESC", (int(order_id),)
    ).fetchall()
    return [dict(r) for r in rows]


def return_ledger_entry(conn: sqlite3.Connection, order_id: int) -> dict[str, Any]:
    """单张出库单的客退纠偏账实：三态互斥，短暂集一。"""
    order = conn.execute("SELECT * FROM ship_orders WHERE id=?", (int(order_id),)).fetchone()
    if not order:
        raise RuleError("出库单不存在")
    fixes = fix_states_for_order(conn, order_id)
    active = active_fix_for_order(conn, order_id)
    grain_remain, blank_status = _blank_status(conn, int(order["stack_id"]))

    writeoff = next((f for f in fixes if f["mode"] == "冲销" and f["status"] == "已冲销"), None)
    iso = next((f for f in fixes if f["mode"] == "隔离"), None)
    circle = None
    if iso:
        circle = conn.execute(
            "SELECT * FROM return_iso_circles WHERE fix_id=?", (int(iso["id"]),)
        ).fetchone()
        circle = dict(circle) if circle else None

    is_written = bool(writeoff)
    is_isolating = bool(circle and circle["state"] == "隔离中")
    is_finalized = bool(circle and circle["state"] == "已终结" and iso and iso["status"] == "已终结")
    can_reship = order["status"] == "已扣垛" and not is_isolating and not is_finalized

    mirage = {
        # 已冲销假象：出库单仍像“已扣垛”未落冲销，或台账主态与冲销令不符
        "written_off_mirage": is_written and order["status"] != "已冲销",
        # 隔离中假象：隔离未确认，主态却已被动过或粒数被回补
        "isolating_mirage": is_isolating and (
            order["status"] != "已扣垛"
            or (circle is not None and grain_remain != int(circle["grain_remain_before"]))
        ),
        # 可再出假象：有生效中的隔离/冲销纠偏，却仍判定可再出库
        "reship_mirage": (is_written or is_isolating or is_finalized) and can_reship,
        "dual_active_mirage": is_written and is_isolating,
    }
    return {
        "order": dict(order),
        "fixes": fixes,
        "active": active,
        "writeoff": writeoff,
        "circle": circle,
        "grain_remain": grain_remain,
        "blank_status": blank_status,
        "is_written_off": is_written,
        "is_isolating": is_isolating,
        "is_iso_finalized": is_finalized,
        "can_reship": bool(can_reship),
        "mirage": mirage,
    }


def return_ledger(conn: sqlite3.Connection) -> dict[str, Any]:
    orders = conn.execute("SELECT id FROM ship_orders ORDER BY id DESC").fetchall()
    entries = [return_ledger_entry(conn, int(r["id"])) for r in orders]
    fixes = [dict(r) for r in conn.execute("SELECT * FROM return_fix_orders ORDER BY id DESC").fetchall()]
    circles = [dict(r) for r in conn.execute("SELECT * FROM return_iso_circles ORDER BY id DESC").fetchall()]
    return {
        "entries": entries,
        "fixes": fixes,
        "circles": circles,
        "locks": list_return_locks(conn),
        "counts": {
            "orders": len(orders),
            "written_off": sum(1 for e in entries if e["is_written_off"]),
            "isolating": sum(1 for e in entries if e["is_isolating"]),
            "iso_finalized": sum(1 for e in entries if e["is_iso_finalized"]),
        },
    }
