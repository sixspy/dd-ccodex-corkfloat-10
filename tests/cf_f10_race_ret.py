"""红面三：两派同时点确认都成功 —— 客退纠偏锁专管争用。

并发点：同一出库单上冲销令与隔离圈不得双开；
同一隔离圈并发确认只许一家成功；锁被他人占用时另一派必须被拒。
测试直接驱动服务层，以真实线程争用纠偏锁，绕过 TestClient 的串行 portal。
"""
from __future__ import annotations

import threading

import pytest

import app as app_mod
from backend import return_fix_lock_svc, return_fix_svc, return_iso_svc
from backend.rules import RuleError
from tests.conftest import login


def _ensure_order(client, headers, code, grains=60):
    stacks = client.get("/api/stacks", headers=headers).json()["items"]
    sid = stacks[0]["id"]
    r = client.post(
        "/api/ship/orders",
        headers=headers,
        json={"order_code": code, "stack_id": sid, "grains_out": grains, "customer": "竞态测"},
    )
    assert r.status_code == 200, r.text
    return r.json()["item"]["id"]


def _entry(client, headers, order_id):
    r = client.get(f"/api/returns/ledger/{order_id}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_race_writeoff_vs_isolate_only_one_wins(cf_client):
    """两派同时点确认：同一出库单双开，只许一方成功。"""
    h = login(cf_client)
    oid = _ensure_order(cf_client, h, "SH-RACE-DUAL")
    conn = app_mod.conn()

    results: dict[str, str] = {}

    def writeoff():
        try:
            return_fix_svc.issue_write_off(conn, fix_code="RF-RACE-WO", order_id=oid, operator="甲")
            results["wo"] = "ok"
        except RuleError as e:
            results["wo"] = str(e)

    def isolate():
        try:
            return_iso_svc.open_isolation_circle(
                conn, fix_code="RF-RACE-ISO", circle_code="RC-RACE-ISO", order_id=oid, operator="乙"
            )
            results["iso"] = "ok"
        except RuleError as e:
            results["iso"] = str(e)

    threads = [threading.Thread(target=writeoff), threading.Thread(target=isolate)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results.values()) == ["ok", "该出库单已有生效中的客退纠偏，禁止冲销令与隔离圈双开"], results
    entry = _entry(cf_client, h, oid)
    assert entry["mirage"]["dual_active_mirage"] is False
    assert len(entry["fixes"]) == 1, entry["fixes"]


def test_race_isolate_confirm_only_once(cf_client):
    """两派同时点隔离确认：只许一次收口，另一家报错。"""
    h = login(cf_client)
    oid = _ensure_order(cf_client, h, "SH-RACE-CONFIRM", grains=15)
    conn = app_mod.conn()
    r = cf_client.post(
        "/api/returns/isolate",
        headers=h,
        json={"fix_code": "RF-RACE-ISO-C", "circle_code": "RC-RACE-C", "order_id": oid},
    )
    assert r.status_code == 200, r.text

    results: dict[str, str] = {}

    def confirm(name):
        try:
            return_iso_svc.confirm_isolation(conn, "RC-RACE-C", name)
            results[name] = "ok"
        except RuleError as e:
            results[name] = str(e)

    threads = [threading.Thread(target=confirm, args=(f"工{i}",)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sum(1 for v in results.values() if v == "ok") == 1, results
    entry = _entry(cf_client, h, oid)
    assert entry["circle"]["state"] == "已终结"
    assert len(entry["fixes"]) == 1


def test_correction_lock_blocks_parallel_fix(cf_client):
    """纠偏锁被他人占用时，另一派进入纠偏写路径必须被拒。"""
    h = login(cf_client)
    oid = _ensure_order(cf_client, h, "SH-RACE-LOCK", grains=12)
    conn = app_mod.conn()

    with return_fix_lock_svc.correction_lock(conn, oid, "另一位浮选工"):
        with pytest.raises(RuleError) as exc:
            return_fix_svc.issue_write_off(
                conn, fix_code="RF-RACE-LOCK-WO", order_id=oid, operator="corker"
            )
    assert "锁" in str(exc.value)

    entry = _entry(cf_client, h, oid)
    assert entry["fixes"] == []
