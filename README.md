# 31-corkfloat · 软木塞浮选分选台

**所属领域**：其它垂类  
**子方向**：软木·密度浮选封存与成品垛发出

## 主链路

冲坯批次登记 → 密度浮选封存 → 孔径/外观检选 → 蒸煮消毒结批 → 成品垛位 → 出库扣垛粒数

## 技术栈

- FastAPI + Vue 3（CDN）+ SQLite
- 环境变量 `CORKFLOAT_DB`（默认 `data/corkfloat.db`，容器内 `/data/corkfloat.db`）
- 本机端口 **13540**

## 账号

| 账号 | 口令 | 角色 |
| --- | --- | --- |
| corker | float-demo | 可写 |
| viewer | float-demo | 只读 |

## 一键起栈（交付）

```bash
cd projects/31-corkfloat
docker compose up -d --build
```

浏览器访问：http://127.0.0.1:13520/

## 开发 / 冒烟

```bash
pip install -r requirements.txt
set CORKFLOAT_DB=data/corkfloat.db
pytest
uvicorn app:app --host 127.0.0.1 --port 13540
```

## 骨架一句话（出题用）

浮选密度封存与孔径检选升正、消毒结批与出库扣垛之间的不变量，可迫模型在「整批事务封存」与「分段影子封存」等写路径上择一。

## 空桩

- `backend/density_stub.py` — 外置密度计
- `backend/optic_stub.py` — 孔径光学仪

## 客退回灌纠偏（corkfloat-10）

闸口钉死：「客退回灌须整托冲销或影子隔离择一」，同一客退单禁止冲销令与隔离圈同时生效。

- **冲销派**（出库页）：`POST /api/returns/write-off`。冲销令与出库主账回滚（垛余回补、出库单落冲销）必须在同一次提交；提交失败整笔回滚，冲销令不留半句。
- **隔离派**（隔离页）：`POST /api/returns/isolate` → `POST /api/returns/isolate/{circle}/confirm`。托盘先入隔离圈表，出库主态在圈内确认前维持原出库结果，确认后才整态改成隔离终结；隔离不回补粒数。
- **客退台账**（客退页）：`GET /api/returns/ledger`，汇总已冲销 / 隔离中 / 隔离终结三态，并派生出「已冲销假象 / 隔离中假象 / 可再出假象」红灯。
- **纠偏锁**：`backend/return_fix_lock_svc.py` 专管两派争用，跨线程串行化，`GET /api/returns/locks` 可查。
- 出库页投影 `GET /api/ship/panel?mode=冲销|隔离`：同一行冲销键与隔离键至多点亮一个。
- 测试：`tests/cf_f10_return_fix.py`（红面一：回滚失败留冲销半截）、`tests/cf_f10_mirage_iso.py`（红面二：出库页双亮 + 三假象）、`tests/cf_f10_race_ret.py`（两派并发只许单赢）。