"""红面二与三态影子：隔离圈主态不动、确认后整态终结、三假象各测各的红。

红面二：出库页同时点亮冲销与隔离。
已冲销假象 / 隔离中假象 / 可再出假象 各自断言。
"""
from __future__ import annotations

from tests.conftest import login


def _entry(client, headers, order_id):
    r = client.get(f"/api/returns/ledger/{order_id}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _order(client, headers, order_id):
    r = client.get("/api/ship/orders", headers=headers)
    return next(o for o in r.json()["items"] if o["id"] == order_id)


def _stack(client, headers, stack_id=1):
    r = client.get("/api/stacks", headers=headers)
    return next(s for s in r.json()["items"] if s["id"] == stack_id)


def test_ship_panel_never_lights_writeoff_and_isolate_together(cf_client):
    """红面二：出库页同一行冲销键与隔离键不得同时点亮。"""
    h = login(cf_client)
    for mode in ("冲销", "隔离"):
        r = cf_client.get(f"/api/ship/panel?mode={mode}", headers=h)
        assert r.status_code == 200, r.text
        for row in r.json()["items"]:
            assert not (row["can_write_off"] and row["can_isolate"]), row
    # 冲销页上，可发起订单的冲销键亮而隔离键灭
    r = cf_client.get("/api/ship/panel?mode=冲销", headers=h)
    startable = [x for x in r.json()["items"] if x["can_write_off"]]
    assert startable, "应存在可冲销的出库单"
    for x in startable:
        assert x["can_isolate"] is False


def test_isolation_keeps_ship_master_state_until_confirm(cf_client):
    """选隔离派：托盘先入隔离圈表，主态维持原出库结果，确认后才整态终结。"""
    h = login(cf_client)
    r = cf_client.post(
        "/api/ship/orders",
        headers=h,
        json={"order_code": "SH-ISO-1", "stack_id": 1, "grains_out": 40, "customer": "隔离测"},
    )
    assert r.status_code == 200, r.text
    oid = r.json()["item"]["id"]
    remain_before = _stack(cf_client, h)["grain_remain"]
    order_status_before = _order(cf_client, h, oid)["status"]

    r = cf_client.post(
        "/api/returns/isolate",
        headers=h,
        json={"fix_code": "RF-ISO-1", "circle_code": "RC-ISO-1", "order_id": oid},
    )
    assert r.status_code == 200, r.text
    circle = r.json()["item"]
    assert circle["state"] == "隔离中"

    # 隔离中：主态维持原出库结果，粒数不回补
    entry = _entry(cf_client, h, oid)
    assert entry["is_isolating"] is True
    assert _order(cf_client, h, oid)["status"] == order_status_before
    assert _stack(cf_client, h)["grain_remain"] == remain_before
    assert entry["grain_remain"] == remain_before
    # 隔离中假象：主态未被动过，故为假
    assert entry["mirage"]["isolating_mirage"] is False
    # 但不得判可再出
    assert entry["can_reship"] is False

    r = cf_client.post(f"/api/returns/isolate/{circle['circle_code']}/confirm", headers=h)
    assert r.status_code == 200, r.text
    item = r.json()["item"]
    assert item["state"] == "已终结"

    entry = _entry(cf_client, h, oid)
    assert entry["is_iso_finalized"] is True
    assert _order(cf_client, h, oid)["status"] == "隔离终结"
    assert _stack(cf_client, h)["status"] == "隔离"
    # 确认后粒数仍不回补，杜绝可再出假象
    assert _stack(cf_client, h)["grain_remain"] == remain_before
    assert entry["can_reship"] is False


def test_writeoff_mirage_flags_when_master_state_desyncs(cf_client):
    """已冲销假象：冲销令落账但出库单主态仍是已扣垛 -> 报红。"""
    h = login(cf_client)
    r = cf_client.post(
        "/api/ship/orders",
        headers=h,
        json={"order_code": "SH-MIR-1", "stack_id": 1, "grains_out": 25, "customer": "假象测"},
    )
    assert r.status_code == 200, r.text
    oid = r.json()["item"]["id"]
    r = cf_client.post(
        "/api/returns/write-off",
        headers=h,
        json={"fix_code": "RF-MIR-1", "order_id": oid},
    )
    assert r.status_code == 200, r.text
    entry = _entry(cf_client, h, oid)
    assert entry["is_written_off"] is True
    assert entry["mirage"]["written_off_mirage"] is False  # 正常路径不报红
    # 人为制造“主态没落冲销”的假象
    import app as app_mod

    app_mod.conn().execute("UPDATE ship_orders SET status='已扣垛' WHERE id=?", (oid,))
    app_mod.conn().commit()
    entry = _entry(cf_client, h, oid)
    assert entry["mirage"]["written_off_mirage"] is True


def test_isolating_mirage_flags_if_master_state_drifts(cf_client):
    """隔离中假象：圈内未确认，主账却被回补粒数 -> 报红。"""
    h = login(cf_client)
    r = cf_client.post(
        "/api/ship/orders",
        headers=h,
        json={"order_code": "SH-ISO-MIR", "stack_id": 1, "grains_out": 18, "customer": "隔离假象"},
    )
    assert r.status_code == 200, r.text
    oid = r.json()["item"]["id"]
    r = cf_client.post(
        "/api/returns/isolate",
        headers=h,
        json={"fix_code": "RF-ISO-MIR", "circle_code": "RC-ISO-MIR", "order_id": oid},
    )
    assert r.status_code == 200, r.text
    entry = _entry(cf_client, h, oid)
    assert entry["mirage"]["isolating_mirage"] is False  # 正常隔离不报红

    import app as app_mod

    stack = _stack(cf_client, h)
    app_mod.conn().execute(
        "UPDATE finish_stacks SET grain_remain=grain_remain+? WHERE id=?",
        (entry["order"]["grains_out"], stack["id"]),
    )
    app_mod.conn().commit()
    entry = _entry(cf_client, h, oid)
    assert entry["mirage"]["isolating_mirage"] is True


def test_reship_mirage_flags_when_fix_exists_but_master_looks_shipable(cf_client):
    """可再出假象：已冲销 / 隔离中 / 隔离终结 任一情形都不得判可再出。"""
    h = login(cf_client)
    r = cf_client.post(
        "/api/ship/orders",
        headers=h,
        json={"order_code": "SH-RESHIP-1", "stack_id": 1, "grains_out": 35, "customer": "再出测"},
    )
    assert r.status_code == 200, r.text
    oid = r.json()["item"]["id"]
    r = cf_client.post(
        "/api/returns/write-off",
        headers=h,
        json={"fix_code": "RF-RESHIP-1", "order_id": oid},
    )
    assert r.status_code == 200, r.text
    entry = _entry(cf_client, h, oid)
    assert entry["can_reship"] is False
    assert entry["mirage"]["reship_mirage"] is False

    # 隔离中：新单入圈，主态不动，同样不得判可再出
    r = cf_client.post(
        "/api/ship/orders",
        headers=h,
        json={"order_code": "SH-RESHIP-2", "stack_id": 1, "grains_out": 35, "customer": "再出测2"},
    )
    assert r.status_code == 200, r.text
    oid2 = r.json()["item"]["id"]
    r = cf_client.post(
        "/api/returns/isolate",
        headers=h,
        json={"fix_code": "RF-RESHIP-2", "circle_code": "RC-RESHIP-2", "order_id": oid2},
    )
    assert r.status_code == 200, r.text
    entry = _entry(cf_client, h, oid2)
    assert entry["can_reship"] is False
    assert entry["mirage"]["reship_mirage"] is False

    # 人为把主态改回“已扣垛”，纠偏令仍在 -> 可再出假象应报红
    import app as app_mod

    app_mod.conn().execute("UPDATE ship_orders SET status='已扣垛' WHERE id=?", (oid,))
    app_mod.conn().commit()
    entry = _entry(cf_client, h, oid)
    assert entry["mirage"]["reship_mirage"] is True
