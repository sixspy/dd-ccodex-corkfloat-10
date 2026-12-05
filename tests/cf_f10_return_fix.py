"""红面一：回滚失败却留下冲销半截 —— 冲销令与出库主账必须同一次提交。

选冲销派：冲销令与出库主账回滚同一次提交；提交失败则冲销令本身也不许残留半句。
"""
from __future__ import annotations

from tests.conftest import login


def _ledger(client, headers, order_id):
    r = client.get(f"/api/returns/ledger/{order_id}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _order(client, headers, order_id):
    r = client.get("/api/ship/orders", headers=headers)
    assert r.status_code == 200, r.text
    return next(o for o in r.json()["items"] if o["id"] == order_id)


def _stack(client, headers, stack_id=1):
    r = client.get("/api/stacks", headers=headers)
    assert r.status_code == 200, r.text
    return next(s for s in r.json()["items"] if s["id"] == stack_id)


def test_write_off_rolls_back_ship_account_and_stack(cf_client):
    h = login(cf_client)
    stack_before = _stack(cf_client, h)
    order_before = _order(cf_client, h, 1)

    r = cf_client.post(
        "/api/returns/write-off",
        headers=h,
        json={"fix_code": "RF-WO-001", "order_id": 1, "note": "整托冲销"},
    )
    assert r.status_code == 200, r.text
    item = r.json()["item"]
    assert item["status"] == "已冲销" and item["mode"] == "冲销"

    stack_after = _stack(cf_client, h)
    order_after = _order(cf_client, h, 1)
    # 出库主账回滚：垛余回补、出库单落冲销
    assert stack_after["grain_remain"] == stack_before["grain_remain"] + order_before["grains_out"]
    assert order_after["status"] == "已冲销"
    # 账实同源：冲销令记录的回补前垛余与出库前状态属实
    assert item["grain_remain_before"] == stack_before["grain_remain"]
    assert item["grains_back"] == order_before["grains_out"]


def test_write_off_failure_midway_leaves_no_half_fix(cf_client, monkeypatch):
    """事务中途失败：整笔回滚，冲销令不得残留半句，垛余与出库单原样。"""
    h = login(cf_client)
    r = cf_client.post(
        "/api/ship/orders",
        headers=h,
        json={"order_code": "SH-WO-FAIL", "stack_id": 1, "grains_out": 30, "customer": "冲销测"},
    )
    assert r.status_code == 200, r.text
    order_id = r.json()["item"]["id"]
    before = _order(cf_client, h, order_id)
    stack_before = _stack(cf_client, h)

    from backend import return_fix_svc

    def boom(*_a, **_k):
        raise RuntimeError("模拟主账回写中途失败")

    monkeypatch.setattr(return_fix_svc, "_audit_tx", boom)

    r = cf_client.post(
        "/api/returns/write-off",
        headers=h,
        json={"fix_code": "RF-WO-FAIL", "order_id": order_id, "note": "应整笔回滚"},
    )
    assert r.status_code == 400, r.text
    assert "回滚" in r.json()["error"]

    # 冲销令半句都不可残留
    ledger = _ledger(cf_client, h, order_id)
    assert ledger["fixes"] == []
    assert ledger["writeoff"] is None
    # 出库主账与垛余原样
    assert _order(cf_client, h, order_id)["status"] == before["status"]
    assert _stack(cf_client, h)["grain_remain"] == stack_before["grain_remain"]


def test_write_off_rejects_second_attempt(cf_client):
    h = login(cf_client)
    r = cf_client.post(
        "/api/ship/orders",
        headers=h,
        json={"order_code": "SH-WO-TWICE", "stack_id": 1, "grains_out": 20, "customer": "二次测"},
    )
    assert r.status_code == 200, r.text
    oid = r.json()["item"]["id"]
    first = cf_client.post(
        "/api/returns/write-off",
        headers=h,
        json={"fix_code": "RF-WO-TWICE-1", "order_id": oid},
    )
    assert first.status_code == 200, first.text
    second = cf_client.post(
        "/api/returns/write-off",
        headers=h,
        json={"fix_code": "RF-WO-TWICE-2", "order_id": oid},
    )
    assert second.status_code == 400
    assert "冲销" in second.json()["error"]
    # 第二次不得留下另一条冲销令
    assert len(_ledger(cf_client, h, oid)["fixes"]) == 1
