"""客退影子隔离服务：托盘先入隔离圈，主态围而不改。

出库主态（出库单状态、垛余）在圈内确认前维持原出库结果，确认后才整态改成隔离终结。
隔离不回补粒数，故不得借隔离制造可再出假象。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from backend.return_fix_lock_svc import active_fix_for_order, correction_lock
from backend.rules import RuleError


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _audit_tx(conn: sqlite3.Connection, actor: str, action: str, ref: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO policy_audit(actor, action, ref_key, detail, at) VALUES(?,?,?,?,?)",
        (actor, action, ref, detail, _now()),
    )


def open_isolation_circle(
    conn: sqlite3.Connection,
    *,
    fix_code: str,
    circle_code: str,
    order_id: int,
    operator: str,
    note: str = "",
) -> dict:
    """把客退托盘推进隔离圈；主账维持原出库结果不动。"""
    order = conn.execute("SELECT * FROM ship_orders WHERE id=?", (int(order_id),)).fetchone()
    if not order:
        raise RuleError("出库单不存在")
    if order["status"] == "已冲销":
        raise RuleError("出库单已冲销，禁止改走隔离圈")

    with correction_lock(conn, order_id, operator):
        order = conn.execute("SELECT * FROM ship_orders WHERE id=?", (int(order_id),)).fetchone()
        if active_fix_for_order(conn, order_id):
            raise RuleError("该出库单已有生效中的客退纠偏，禁止冲销令与隔离圈双开")
        for table, col in (("return_fix_orders", "fix_code"), ("return_iso_circles", "circle_code")):
            dup = conn.execute(f"SELECT id FROM {table} WHERE {col}=?", (fix_code if col == "fix_code" else circle_code,)).fetchone()
            if dup:
                raise RuleError("纠偏令号或隔离圈号重复")

        stack = conn.execute("SELECT * FROM finish_stacks WHERE id=?", (int(order["stack_id"]),)).fetchone()
        if not stack:
            raise RuleError("垛位不存在")
        blank = conn.execute("SELECT * FROM cork_blanks WHERE id=?", (int(stack["blank_id"]),)).fetchone()
        blank_status_before = blank["status"] if blank else ""

        try:
            conn.execute("BEGIN IMMEDIATE")
            fix = conn.execute(
                """
                INSERT INTO return_fix_orders(fix_code, order_id, stack_id, mode, status,
                  grains_back, grain_remain_before, ship_status_before, created_at, operator, note)
                VALUES(?,?,?, '隔离', '待确认', ?,?,?,?,?,?)
                """,
                (
                    fix_code,
                    int(order_id),
                    int(order["stack_id"]),
                    int(order["grains_out"]),
                    int(stack["grain_remain"]),
                    order["status"],
                    _now(),
                    operator,
                    note,
                ),
            )
            fix_id = int(fix.lastrowid)
            conn.execute(
                """
                INSERT INTO return_iso_circles(circle_code, fix_id, order_id, stack_id,
                  grains_held, state, grain_remain_before, blank_status_before, created_at, operator, note)
                VALUES(?,?,?,?,?, '隔离中', ?,?,?,?,?)
                """,
                (
                    circle_code,
                    fix_id,
                    int(order_id),
                    int(order["stack_id"]),
                    int(order["grains_out"]),
                    int(stack["grain_remain"]),
                    blank_status_before,
                    _now(),
                    operator,
                    note,
                ),
            )
            _audit_tx(
                conn, operator, "return_iso_open", circle_code,
                f"order={order['order_code']} held={order['grains_out']}粒 主态暂不动",
            )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            if isinstance(exc, RuleError):
                raise
            raise RuleError(f"隔离圈开启失败，已整笔回滚：{exc}") from exc

    return dict(conn.execute("SELECT * FROM return_iso_circles WHERE circle_code=?", (circle_code,)).fetchone())


def confirm_isolation(conn: sqlite3.Connection, circle_code: str, operator: str) -> dict:
    """圈内确认：整态改成隔离终结（不回补粒数，杜绝可再出假象）。"""
    circle = conn.execute("SELECT * FROM return_iso_circles WHERE circle_code=?", (circle_code,)).fetchone()
    if not circle:
        raise RuleError("隔离圈不存在")

    with correction_lock(conn, int(circle["order_id"]), operator):
        circle = conn.execute("SELECT * FROM return_iso_circles WHERE circle_code=?", (circle_code,)).fetchone()
        if circle["state"] != "隔离中":
            raise RuleError("隔离圈已确认，禁止重复确认")
        fix = conn.execute("SELECT * FROM return_fix_orders WHERE id=?", (int(circle["fix_id"]),)).fetchone()
        if not fix or fix["status"] != "待确认":
            raise RuleError("隔离纠偏令不存在或状态不符")
        order = conn.execute("SELECT * FROM ship_orders WHERE id=?", (int(circle["order_id"]),)).fetchone()
        if not order:
            raise RuleError("出库单不存在")
        if order["status"] not in ("已扣垛",):
            raise RuleError("出库主态已变更，禁止隔离确认")

        stack = conn.execute("SELECT * FROM finish_stacks WHERE id=?", (int(circle["stack_id"]),)).fetchone()
        if not stack:
            raise RuleError("垛位不存在")

        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "UPDATE return_iso_circles SET state='已终结', confirmed_at=? WHERE id=?",
                (_now(), int(circle["id"])),
            )
            conn.execute(
                "UPDATE return_fix_orders SET status='已终结' WHERE id=?", (int(fix["id"]),)
            )
            conn.execute(
                "UPDATE ship_orders SET status='隔离终结' WHERE id=?", (int(order["id"]),)
            )
            conn.execute(
                "UPDATE finish_stacks SET status='隔离' WHERE id=?", (int(stack["id"]),)
            )
            conn.execute(
                "UPDATE cork_blanks SET status='已隔离' WHERE id=?", (int(stack["blank_id"]),)
            )
            _audit_tx(
                conn, operator, "return_iso_confirm", circle_code,
                f"order={order['order_code']} 整态隔离终结 粒数不回补",
            )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            if isinstance(exc, RuleError):
                raise
            raise RuleError(f"隔离确认失败，已整笔回滚：{exc}") from exc

    return dict(conn.execute("SELECT * FROM return_iso_circles WHERE circle_code=?", (circle_code,)).fetchone())


def list_circles(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM return_iso_circles ORDER BY id DESC").fetchall()]
