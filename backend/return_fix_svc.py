"""客退冲销服务：整托冲掉出库账。

冲销令与出库主账回滚（垛余回补、垛态复位、出库单落冲销）必须在同一次提交内；
提交失败则整笔回滚，冲销令不得残留半句。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from backend.return_fix_lock_svc import active_fix_for_order, correction_lock
from backend.rules import RuleError


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _audit_tx(conn: sqlite3.Connection, actor: str, action: str, ref: str, detail: str) -> None:
    """事务内审计：不单独 commit，随主账一起成败。"""
    conn.execute(
        "INSERT INTO policy_audit(actor, action, ref_key, detail, at) VALUES(?,?,?,?,?)",
        (actor, action, ref, detail, _now()),
    )


def issue_write_off(
    conn: sqlite3.Connection,
    *,
    fix_code: str,
    order_id: int,
    operator: str,
    note: str = "",
) -> dict:
    """对一张出库单开整托冲销令，并同事务回滚出库主账。"""
    order = conn.execute("SELECT * FROM ship_orders WHERE id=?", (int(order_id),)).fetchone()
    if not order:
        raise RuleError("出库单不存在")
    if order["status"] == "已冲销":
        raise RuleError("出库单已冲销，禁止重复冲销")

    with correction_lock(conn, order_id, operator):
        order = conn.execute("SELECT * FROM ship_orders WHERE id=?", (int(order_id),)).fetchone()
        if active_fix_for_order(conn, order_id):
            raise RuleError("该出库单已有生效中的客退纠偏，禁止冲销令与隔离圈双开")
        dup = conn.execute(
            "SELECT id FROM return_fix_orders WHERE fix_code=?", (fix_code,)
        ).fetchone()
        if dup:
            raise RuleError("冲销令号重复")

        stack_id = int(order["stack_id"])
        grains_back = int(order["grains_out"])
        stack = conn.execute("SELECT * FROM finish_stacks WHERE id=?", (stack_id,)).fetchone()
        if not stack:
            raise RuleError("垛位不存在")
        remain_before = int(stack["grain_remain"])
        new_remain = remain_before + grains_back
        total = int(stack["grain_total"])
        if new_remain > total:
            raise RuleError("回补后垛余超过入垛总粒，出库主账异常，禁止冲销")
        blank = conn.execute("SELECT * FROM cork_blanks WHERE id=?", (int(stack["blank_id"]),)).fetchone()

        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO return_fix_orders(fix_code, order_id, stack_id, mode, status,
                  grains_back, grain_remain_before, ship_status_before, created_at, operator, note)
                VALUES(?,?,?, '冲销', '已冲销', ?,?,?,?,?,?)
                """,
                (
                    fix_code,
                    int(order_id),
                    stack_id,
                    grains_back,
                    remain_before,
                    order["status"],
                    _now(),
                    operator,
                    note,
                ),
            )
            conn.execute(
                "UPDATE finish_stacks SET grain_remain=?, status=? WHERE id=?",
                (new_remain, "在垛" if new_remain > 0 else "已空", stack_id),
            )
            conn.execute("UPDATE ship_orders SET status='已冲销' WHERE id=?", (int(order_id),))
            if blank and blank["status"] == "已发运":
                conn.execute("UPDATE cork_blanks SET status='在垛' WHERE id=?", (int(blank["id"]),))
            _audit_tx(
                conn, operator, "return_write_off", fix_code,
                f"order={order['order_code']} +{grains_back}粒 回补垛{stack['stack_code']}",
            )
            conn.commit()
        except Exception as exc:  # 提交失败：整笔回滚，冲销令不残留
            conn.rollback()
            if isinstance(exc, RuleError):
                raise
            raise RuleError(f"冲销提交失败，已整笔回滚：{exc}") from exc

    return dict(conn.execute("SELECT * FROM return_fix_orders WHERE fix_code=?", (fix_code,)).fetchone())


def list_writeoffs(conn: sqlite3.Connection) -> list[dict]:
    return [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM return_fix_orders WHERE mode='冲销' ORDER BY id DESC"
        ).fetchall()
    ]
