# FixLoop 家电上门维修工单台（v1）

社区家电维修调度台：客服录入报修工单、分派维修师傅、登记工时与备件，系统给出费用预估。

## 技术栈

- 后端：Python 3.10+、FastAPI 0.115.14、Pydantic 2.11.7、SQLAlchemy 2.0.41、Alembic 1.16.5、SQLite。
- 前端：React 18.3.1、TypeScript 5.7.2、Vite 5.4.14、Vitest 2.1.9、Testing Library。
- 前后端同源：构建后的 `web/dist` 由 FastAPI 在 `/` 托管，接口在 `/api`。

## 启动

```text
# 后端
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
.venv\Scripts\python -m pytest backend\tests -q

# 前端
cd web
npm ci
npm test
npm run build

# 启动（在 workspace 根目录；构建后的前端由后端托管）
.venv\Scripts\python -m uvicorn fixloop.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000
```

访问 `http://127.0.0.1:8000/`。开发模式在 `web/` 下执行 `npm run dev`，Vite 把 `/api` 代理到 `http://127.0.0.1:8000`。

## 数据库与演示数据

- 默认数据库 `data/fixloop.db`，首次启动自动迁移并写入固定演示数据（全部虚构）。
- 环境变量：`FIXLOOP_DATABASE_URL`（SQLite URL 或文件路径）、`FIXLOOP_SEED=0`（不写演示数据）、`FIXLOOP_NOW`（带时区 ISO 8601，固定业务时钟）。
- 迁移：`alembic -c backend/alembic.ini upgrade head`（应用启动时也会自动升级）。当前唯一 revision 为 `0001_fixloop_v1`。

## 接口一览（v1）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查 |
| GET | `/api/customers` | 客户列表 |
| GET | `/api/technicians` | 维修师傅列表 |
| GET | `/api/parts` | 备件列表 |
| GET | `/api/orders` | 工单列表：`search`、`status`、`priority`、`page`、`page_size` |
| GET | `/api/orders/{id}` | 工单详情（含备件行） |
| GET | `/api/orders/{id}/quote` | 费用预估（v1 工时固定 50.00 元） |
| POST | `/api/orders` | 新建工单 |
| PATCH | `/api/orders/{id}` | 更新工单；必须带 `version` |
| POST | `/api/orders/{id}/parts` | 添加备件；v1 直接扣减库存 |

- 状态：`open`（待处理）→ `assigned`（已派单）→ `in_progress`（维修中）→ `completed`（已完成）；`open/assigned/in_progress` 可取消；`completed/cancelled` 为终态。
- 业务错误 JSON 形如 `{"detail":"错误码"}`；版本冲突为 `409 version_conflict` 并带 `current`。
- 固定种子：5 个客户、4 个维修师傅、8 种备件、16 条工单（open 4 / assigned 3 / in_progress 4 / completed 3 / cancelled 2）。

## 公开测试

- 后端：`backend/tests/test_public_api.py` 共 10 条（含 2 条 `old_rule` 用例）。
- 前端：`web/src/test/App.test.tsx` 共 6 条。

## 目录

```text
backend/
  alembic/                  迁移（0001_fixloop_v1）
  fixloop/                  应用代码
    main.py                 create_app 工厂
    models.py               ORM 模型
    schemas.py              请求模型
    services.py             序列化、状态机、v1 计价
    clock.py / timeutil.py  可注入时钟与 UTC 工具
    routers/                API 路由
    seed.py                 固定种子
  tests/                    公开后端测试
web/
  src/                      React 页面、组件、API 客户端、中文文案
  src/test/                 公开前端测试
data/                       默认 SQLite 位置（数据库文件不入库）
```
