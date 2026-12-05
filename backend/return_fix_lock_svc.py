"""客退纠偏锁：专管冲销派 / 隔离派的争用。

全仓只认这一把纠偏锁，冲销服务与隔离圈服务都经由它串行化，
同一出库单的纠偏令与隔离圈不得分别抢跑。
"""
from __future__ import annotations

import contextlib
import sqlite3
import threading
from datetime import datetime, timezone

from backend.rules import RuleError

# 应用内共享连接，跨线程写入须由进程内锁串行；按出库单再加细粒度键。
_GLOBAL = threading.RLock()
_PER_KEY: dict[str, threading.RLock] = {}
_PER_KEY_GUARD = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def lock_key_for_order(order_id: int) -> str:
    return f"return:order:{int(order_id)}"


def _key_lock(key: str) -> threading.RLock:
    with _PER_KEY_GUARD:
        lk = _PER_KEY.get(key)
        if lk is None:
            lk = threading.RLock()
            _PER_KEY[key] = lk
        return lk


@contextlib.contextmanager
def correction_lock(conn: sqlite3.Connection, order_id: int, holder: str):
    """取得某出库单的纠偏锁；持锁期间禁止另一派进入纠偏写路径。"""
    key = lock_key_for_order(order_id)
    with _GLOBAL, _key_lock(key):
        row = conn.execute("SELECT * FROM return_locks WHERE lock_key=?", (key,)).fetchone()
        if row and row["holder"] != holder:
            raise RuleError(f"客退纠偏锁已被 {row['holder']} 占用，禁止并行纠偏")
        conn.execute(
            """
            INSERT INTO return_locks(lock_key, holder, note, since)
            VALUES(?,?,?,?)
            ON CONFLICT(lock_key) DO UPDATE SET holder=excluded.holder, note=excluded.note, since=excluded.since
            """,
            (key, holder, "", _now()),
        )
        conn.commit()
        try:
            yield
        finally:
            conn.execute("DELETE FROM return_locks WHERE lock_key=?", (key,))
            conn.commit()


def list_return_locks(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM return_locks ORDER BY lock_key")]


def active_fix_for_order(conn: sqlite3.Connection, order_id: int) -> dict | None:
    """同一出库单当前生效中的纠偏令（冲销令 / 隔离圈各至多一条）。"""
    row = conn.execute(
        """
        SELECT * FROM return_fix_orders
        WHERE order_id=? AND status IN ('待确认','已冲销','已终结')
        ORDER BY id DESC LIMIT 1
        """,
        (int(order_id),),
    ).fetchone()
    return dict(row) if row else None
