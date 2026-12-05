"""客退双开纠偏测试夹具：每个测试模块一份独立 SQLite 库，复用母仓 app。"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def cf_client():
    import app as app_mod
    from backend import identity
    from backend.db import bootstrap

    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    os.environ["CORKFLOAT_DB"] = tmp.name
    app_mod._conn = bootstrap(Path(tmp.name))
    identity.clear_sessions_for_tests()
    client = TestClient(app_mod.app)
    try:
        yield client
    finally:
        app_mod._conn.close()
        app_mod._conn = None
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def login(client: TestClient, user: str = "corker", password: str = "float-demo") -> dict:
    r = client.post("/api/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}
