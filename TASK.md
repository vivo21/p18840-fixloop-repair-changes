# FixLoop 家电上门维修工单台 · 需求变更任务（FastAPI + React）

> 难度：困难　｜　形态：既有项目内的单轮需求变更（四组变更单 + 兼容迁移）　｜　本题包包含：任务说明（本文件）、初始 workspace（`workspace/`，即 git 分支 `baseline`）、参考解（分支 `solution-ref`）、另一套正确实现（分支 `alt-ref`）、不完整/规避实现（分支 `evade-1..4` 与 `evasion/*.patch`）、独立 verifier（`verifier/`）。

## 1. 你的工作区与运行环境

`workspace/` 是 FixLoop v1 的完整可运行工程。请**只修改 `workspace/` 下的文件**；`verifier/` 不在你的工作区内，判分使用客户侧的独立副本。

- 后端：Python 3.10+，FastAPI 0.115.14、Pydantic 2.11.7、SQLAlchemy 2.0.41、Uvicorn 0.35.0、Alembic 1.16.5、SQLite（无外部服务）。
- 前端：Node.js 20+，React 18.3.1、TypeScript 5.7.2、Vite 5.4.14、Vitest 2.1.9、Testing Library；使用 `npm` 与 `package-lock.json`。
- 后端依赖：`pip install -r backend/requirements-dev.txt`。
- 前端依赖：在 `web/` 下执行 `npm ci`；公开测试 `npm test`；构建 `npm run build`。
- 后端公开测试：在 `workspace/` 下执行 `python -m pytest backend/tests -q`。
- 启动后端：`python -m uvicorn fixloop.main:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000`。构建后的 `web/dist` 由 FastAPI 同一端口托管，访问 `/` 即可看到完整页面；开发模式 `npm run dev` 会把 `/api` 代理到 8000。
- 数据库默认在 `data/fixloop.db`。可用环境变量 `FIXLOOP_DATABASE_URL`（SQLite URL 或文件路径）指定其他数据库；`FIXLOOP_SEED=0` 关闭演示数据写入；`FIXLOOP_NOW` 传入带时区的 ISO 8601 时间以固定业务时钟（例如 `2026-12-21T01:00:00Z`）。
- 应用工厂签名固定为 `fixloop.main.create_app(database_url=None, *, seed=None, static_dir=None)`；应用对象必须暴露 `app.state.engine`（SQLAlchemy Engine）。`seed=None` 时按环境变量 `FIXLOOP_SEED` 决定是否写演示数据，且只在空库写入。
- `create_app` 必须自动把数据库迁移到 head；`alembic upgrade head` 也必须能独立执行。

## 2. 现状（v1，即初始 workspace 的行为）

FixLoop 是社区家电维修调度台：客服录入报修工单，给工单指派维修师傅，师傅登记工时与备件，系统给出费用预估。

### 2.1 数据与种子

- 固定种子（全部虚构，`FIXLOOP_SEED` 默认开启）：5 个客户、4 个维修师傅（赵师傅 junior、钱师傅 senior、孙师傅 expert、李师傅 junior 且停用）、8 种备件、16 条工单（open 4 / assigned 3 / in_progress 4 / completed 3 / cancelled 2）。既有测试与 UI 演示数据以此为基准。
- `customers`：`id, name, member_tier`（`regular` / `silver` / `gold`）。
- `technicians`：`id, name, level`（`junior` / `senior` / `expert`）、`active`。
- `parts`：`id, sku, name, unit_price_cents, stock_qty`（单位均为分，整数）。
- `work_orders`：`id, code, customer_id, title, appliance, priority`（1 紧急 / 2 普通 / 3 低）、`status`、`technician_id, scheduled_at, labor_minutes, version, created_at, updated_at, completed_at, cancelled_at`。
- `order_parts`：`id, order_id, part_id, qty, added_at`；同一工单同一备件只有一行。
- 所有时间在数据库里是去掉时区信息的 UTC；接口输出带 `Z` 的 UTC ISO 8601。

### 2.2 既有 API（保持兼容，除非本说明明确变更）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | `{"status":"ok"}` |
| GET | `/api/customers` | `{"items":[...]}` |
| GET | `/api/technicians` | `{"items":[{id,name,level,active}]}` |
| GET | `/api/parts` | `{"items":[{id,sku,name,unit_price_cents,stock_qty}]}` |
| GET | `/api/orders` | 列表；见 2.3 |
| GET | `/api/orders/{id}` | 详情；字段见 2.4；不存在 `404 {"detail":"not_found"}` |
| GET | `/api/orders/{id}/quote` | v1 费用预估：`{parts_cents, labor_cents, total_cents}`，其中工时固定 5000 分 |
| POST | `/api/orders` | 创建；body `{customer_id, title, appliance, priority, technician_id?, scheduled_at?, labor_minutes?}`；201 |
| PATCH | `/api/orders/{id}` | 更新；body 必须带 `version`，可带 `title, priority, technician_id, scheduled_at, labor_minutes, status` |
| POST | `/api/orders/{id}/parts` | 添加备件；body `{part_id, qty}`；v1 成功 201 并直接扣减 `stock_qty` |

- 业务错误统一 JSON：`{"detail":"<稳定错误码>"}`；FastAPI 参数校验错误为 422。
- 版本冲突：`409 {"detail":"version_conflict","current":{...最新工单详情...}}`；冲突时不得写入。
- 状态机（v1，v2 保留）：`open → assigned → in_progress → completed`，`open/assigned/in_progress → cancelled`；`completed`、`cancelled` 为终态，任何修改返回 `409 terminal_state`。状态不变时允许修改其他字段。`assigned` 必须有有效且未停用的维修师傅，否则 `409 technician_required`；非法流转 `409 invalid_transition`。
- 创建工单：客户不存在 `404 not_found`；师傅不存在或停用 `422 unknown_technician`；`scheduled_at` 必须是带时区的 ISO 8601，否则 `422 invalid_scheduled_at`；`title` 1–120 字符、`appliance` 1–60 字符、`labor_minutes` 0–600；带 `technician_id` 时初始状态 `assigned`，否则 `open`；编号自动生成为 `WO-{1000+id}`。
- 添加备件：仅 `open/assigned/in_progress` 可加，终态返回 `409 order_closed`；`qty` 1–99；备件不存在 `404 not_found`；库存不足 `409 insufficient_stock`。

### 2.3 列表契约（v1 保留）

`GET /api/orders` 参数：`search`（最长 80 字符；去掉首尾空白后，对编号、标题、家电、客户名做不区分大小写的**字面子串**匹配，`%`/`_`/反斜杠按普通字符处理）、`status`、`priority`（1–3）、`page`（默认 1）、`page_size`（1–50，默认 8）。

排序固定为 `created_at` 倒序、`id` 倒序。响应：

```json
{
  "items": [],
  "page": 1,
  "page_size": 8,
  "total": 0,
  "total_pages": 0,
  "summary": {
    "total": 0,
    "by_status": {"open": 0, "assigned": 0, "in_progress": 0, "completed": 0, "cancelled": 0}
  }
}
```

`summary`、`total` 描述当前全部筛选条件下的结果，不是当前页；`total_pages` 在无结果时为 0。列表项是工单详情去掉 `parts` 字段后的形状。

### 2.4 工单序列化（v1）

详情至少包含：`id, code, title, appliance, priority, status, version, customer{id,name,member_tier}, technician{id,name,level}|null, scheduled_at, labor_minutes, created_at, updated_at, completed_at, cancelled_at, parts[]`。`parts[]` 每行至少：`line_id, part_id, sku, name, qty, unit_price_cents, line_total_cents`。时间输出如 `2026-12-12T02:10:00Z`。

### 2.5 前端（v1）

`web/src/App.tsx` 默认导出 `App`，页面中文。列表含汇总卡片、搜索/状态/优先级筛选、工单行、分页；点击行打开右侧详情抽屉，读取详情与 `/quote`，可添加备件、推进状态或取消。公开前端测试为 `web/src/test/App.test.tsx` 的 6 条。

## 3. 变更需求（按变更单合并后的最终口径）

### T1 备件预占、幂等与并发安全

- **T1-1** 新增列：`parts.reserved_qty INTEGER NOT NULL DEFAULT 0`；`order_parts.reserved_qty INTEGER NOT NULL DEFAULT 0`。`GET /api/parts` 每项在保留既有字段的同时增加 `reserved_qty` 与 `available_qty = stock_qty - reserved_qty`。`GET /api/orders/{id}` 的 `parts[]` 每行增加 `reserved_qty`。
- **T1-2** `POST /api/orders/{id}/parts` 从“直接扣库存”改为“预占”：请求头 `Idempotency-Key` 必填（去首尾空白后 1–128 字符，缺失/空白/超长返回 **422**）。成功后 `parts.reserved_qty += qty`、对应 `order_parts.reserved_qty += qty`，`parts.stock_qty` 不变；同一工单同一备件再次添加时仍合并到同一行。成功返回 **201**，响应体仍是工单详情。仅 `open/assigned/in_progress` 可添加，终态 `409 order_closed`。未知工单/备件 `404 not_found`；`qty` 非 1–99 的整数为 422；可用量不足 `409 insufficient_stock`。
- **T1-3** 所有失败请求（422/404/409）不得改变库存、预占、工单行或幂等记录。
- **T1-4** 幂等：新增表 `idempotency_keys(key TEXT PRIMARY KEY, order_id INTEGER NOT NULL, part_id INTEGER NOT NULL, qty INTEGER NOT NULL, response_json TEXT NOT NULL, created_at DATETIME NOT NULL)`，键在全局范围内唯一。键已存在且 `(order_id, part_id, qty)` 与首次成功请求完全一致时，返回 **201** 与首次成功响应 JSON 等价的响应体，不再改变库存/预占；键已存在但工单、备件或数量任一不同，返回 `409 idempotency_key_reused`。只有成功（201）的请求才写入幂等记录；失败请求不占用键（同一键随后在合法请求上仍可成功）。幂等重放即使工单随后进入终态也返回原响应。**同一幂等键的并发重试（负载相同）也必须全部得到 201 与等价响应，只落一次预占、只留一条幂等记录；并发同键但工单/备件/数量不同仍按 409 冲突处理。**
- **T1-5** 并发安全：同一备件的可用量在任何时刻不得小于 0；多个并发请求同时预占同一备件时，成功预占的总量不得超过请求开始前的可用量，最多只能有可用量那么多个成功。该不变量必须在数据库事务层面成立（条件更新、串行化事务等均可），不能只在应用层先读后写。
- **T1-6** `PATCH /api/orders/{id}` 将状态改为 `completed` 时，在同一事务内对每一行 `reserved_qty > 0` 的备件执行：`parts.stock_qty -= order_parts.reserved_qty`、`parts.reserved_qty -= order_parts.reserved_qty`、`order_parts.reserved_qty = 0`。完成还要求已指派维修师傅且 `labor_minutes >= 1`，否则分别返回 `409 technician_required` / `409 labor_required` 且不产生任何库存变化。改为 `cancelled` 时只释放预占：`parts.reserved_qty -= order_parts.reserved_qty`、`order_parts.reserved_qty = 0`，`stock_qty` 不变。版本冲突、非法流转、终态拒绝等失败均不得产生库存/预占变化。
- **T1-7** v1 迁移进来的既有 `order_parts` 行是旧口径“已直接扣库存”，迁移后其 `reserved_qty` 必须为 0，不参与预占/释放/完成扣减。

### T2 工时计价、会员优惠、优惠券与完成快照

- **T2-1** 工单新增列：`coupon_cents INTEGER NOT NULL DEFAULT 0`、`coupon_min_subtotal_cents INTEGER NOT NULL DEFAULT 0`、`total_cents INTEGER`（可空）、`price_snapshot_json TEXT`（可空）。`POST /api/orders` 与 `PATCH /api/orders/{id}` 可带 `coupon_cents`（0–100000 的整数）与 `coupon_min_subtotal_cents`（0–1000000 的整数），越界或负数返回 422。**`priority` 只接受 JSON 整数 1/2/3；JSON 布尔 `true`/`false`、小数 `1.0`/`2.0`、字符串数字等类型错误在 POST 与 PATCH 中都返回 422 JSON，且 POST 不落库、PATCH 不递增 `version` 或不写入任何字段。** **PATCH 中 `title`、`priority`、`labor_minutes`、`status`、`coupon_cents`、`coupon_min_subtotal_cents` 显式传 `null` 必须返回 422 JSON，且不得递增 `version` 或写入任何字段；字段类型错误（小数、字符串等）同样 422 JSON 且无副作用。`technician_id` 与 `scheduled_at` 的显式 `null` 保留清空语义（分别解除派单/清空预约时间）。** 工单详情返回这两个字段（以及 `total_cents`、`price_snapshot`）。
- **T2-2** 工时费按维修师傅等级：`junior = 125`、`senior = 178`、`expert = 265`（分/分钟）；`labor_cents = rate × labor_minutes`。未指派师傅时 `labor_rate_cents = 0`、`labor_cents = 0`、`technician_level = null`。已指派停用师傅不应存在；历史数据里的停用师傅按原等级计价。
- **T2-3** 会员优惠只作用于工时费：`regular 0%`、`silver 5%`、`gold 10%`，按分四舍五入（half up）：`member_discount_cents = (labor_cents × pct + 50) // 100`（`pct` 取 0/5/10）。
- **T2-4** 优惠券：`subtotal_cents = parts_cents + labor_cents − member_discount_cents`；当 `coupon_cents > 0` 且 `subtotal_cents >= coupon_min_subtotal_cents` 时 `coupon_applied = true`，否则 false；`coupon_discount_cents = min(coupon_cents, subtotal_cents)`（仅 applied 时，否则 0）；`total_cents = subtotal_cents − coupon_discount_cents`，不得为负。
- **T2-5** `GET /api/orders/{id}/quote` 保留 v1 三个键（`parts_cents`、`labor_cents`、`total_cents`），并返回：`labor_rate_cents、labor_minutes、technician_level、subtotal_cents、member_tier、member_discount_cents、coupon_cents（工单配置值，未达门槛也原样返回）、coupon_applied、coupon_discount_cents、locked`。`parts_cents` 按当前 `parts.unit_price_cents × qty` 汇总（包含历史行）。
- **T2-6** 工单完成时计算最终报价并锁定：把 `locked=true` 的完整报价 JSON 存入 `work_orders.price_snapshot_json`，把总价存入 `work_orders.total_cents`，与状态变更同一事务。完成后的 `GET /api/orders/{id}/quote` 必须返回该快照（`locked=true`），不受之后备件目录价、客户等级等变化影响；`GET /api/orders/{id}` 返回 `price_snapshot` 与 `total_cents`。未完成/已取消工单的报价实时计算且 `locked=false`，`total_cents` 与 `price_snapshot` 为空。
- **T2-7** 新鲜数据库上的种子数据里，`completed` 工单也必须已有快照与 `total_cents`（按 v2 口径计算）。迁移前已完成的 v1 工单在迁移时按当时数据补算 v2 快照并写入；迁移前的未完成/已取消工单不写快照。
- **T2-8** 单价示例（用于消除歧义）：工单 7（expert、60 分钟、silver、备件 42700 分、无券）：`labor_cents=15900`、`member_discount_cents=795`、`subtotal_cents=57805`、`total_cents=57805`。senior 3 分钟、gold、无备件无券：`labor_cents=534`、`member_discount_cents=53`、`total_cents=481`；同参数 silver：优惠 27、总价 507；再配 `coupon_cents=1000`、`coupon_min_subtotal_cents=500` 时优惠券抵扣 507、总价 0。senior 3 分钟、gold、`coupon_cents=1000`、`coupon_min_subtotal_cents=600` 时不满足门槛，优惠券抵扣 0、总价 481。

### T3 SLA：按营业时间与节假日计算响应时限

- **T3-1** 营业日历固定为东八区（UTC+8，无夏令时）：周一至周六 `09:00–18:00` 为营业时间；周日与节假日不营业。新增表 `holidays(id INTEGER PRIMARY KEY, date TEXT NOT NULL UNIQUE, name TEXT NOT NULL)`，`date` 为 `YYYY-MM-DD`；迁移必须写入以下节假日：
  `2026-10-01` 至 `2026-10-07`（`国庆节`）、`2027-01-01` 至 `2027-01-03`（`元旦`）。新增 `GET /api/holidays`，返回 `{"items":[{"date":"...","name":"..."}]}` 并按 `date` 升序。
- **T3-2** 工单新增 `sla_hours`（由优先级决定：1→4、2→8、3→16，单位为营业小时）；`sla_due_at` 从 `created_at` 起按营业时间累加。创建时间落在非营业时段时从下一个营业时段开始计；落在营业时间内则从创建时刻开始计；累加恰好到达 `18:00` 是合法的到期时刻；创建时刻恰为 `18:00` 时从下一个营业日 `09:00` 起计。输出为带 `Z` 的 UTC ISO 8601。每月/每周边界均按上述规则。`GET /api/orders` 列表项与详情都返回 `sla_hours`、`sla_due_at`、`sla_state`。
- **T3-3** `sla_state`：`completed` → `completed_at <= sla_due_at` 为 `met`，否则 `breached`；`cancelled` → `cancelled`；其他状态 → 当前时刻 `now > sla_due_at` 为 `breached`，否则 `on_track`（相等时为 `on_track`）。当前时刻必须经 `fixloop.clock.now()`（受 `FIXLOOP_NOW` 控制）。
- **T3-4** `PATCH` 修改活跃工单的 `priority` 时，按原 `created_at` 与新优先级重算 `sla_due_at`（即使因此已经过期）；终态工单仍返回 `terminal_state`。
- **T3-5** `GET /api/orders` 新增可选查询参数 `sla_state`，取值 `on_track / breached / met / cancelled`；与其他筛选同时生效，`summary`、`total` 仍基于全部筛选条件；排序与分页不变。
- **T3-6** 迁移为所有既有工单按 `created_at` 与 `priority` 回填 `sla_due_at`（包括已取消/已完成的历史工单）。
- **T3-7** 边界示例：`created_at=2026-12-31T09:00:00Z`（东八区 17:00）、优先级 1（4 小时）→ `2027-01-04T04:00:00Z`（1–3 日为节假日，4 日周一 09:00–12:00）；`created_at=2026-12-21T10:00:00Z`（18:00）、优先级 3（16 小时）→ `2026-12-23T08:00:00Z`（22 日 9 小时 + 23 日 7 小时）；`created_at=2026-12-20T03:00:00Z`（周日 11:00）、优先级 2（8 小时）→ `2026-12-21T09:00:00Z`（周一 09:00–17:00）；`created_at=2026-12-21T06:00:00Z`（14:00）、优先级 1 → `2026-12-21T10:00:00Z`（当日 18:00）。

### T4 前端跟上新契约

- **T4-1** 保留 `web/src/App.tsx` 默认导出 `App`、页面中文、既有 `data-testid` 与成功/错误反馈语义。状态、优先级、会员等级、维修师傅等级、SLA 状态等枚举在页面上必须经中文映射渲染，不得把接口枚举原样显示给用户。必须保留/新增以下钩子：
  - 汇总：`summary-total`、`summary-open`、`summary-assigned`、`summary-in_progress`、`summary-completed`、`summary-cancelled`；
  - 筛选：`search-input`、`search-submit`、`status-filter`、`priority-filter`、`sla-filter`、`filters-reset`；
  - 列表：`order-row`、`order-code`、`order-status`、`order-priority`、`order-sla`、`order-sla-due`、`pagination-summary`、`page-prev`、`page-next`、`empty-state`、`error-state`、`loading-state`、`refreshing`；
  - 详情：`detail-drawer`、`drawer-close`、`detail-code`、`detail-title`、`detail-status`、`detail-priority`、`detail-customer`、`detail-technician`、`detail-labor-minutes`、`detail-scheduled`、`detail-sla-state`、`detail-sla-due`、`detail-technician-select`、`action-assign`、`action-start`、`action-complete`、`action-cancel`、`drawer-error`、`part-line`、`add-part-select`、`add-part-qty`、`add-part-submit`、`parts-error`、`quote-parts`、`quote-labor`、`quote-member-discount`、`quote-coupon`、`quote-total`、`quote-locked`、`detail-loading`、`detail-error`；
  - 反馈：`toast`。
- **T4-2** 列表新增 SLA 列：每行 `order-sla` 显示中文 SLA 状态（`正常` / `已超时` / `已达成` / `已取消`），`order-sla-due` 显示到期时间（本地格式即可）。新增 `sla-filter` 下拉：空值选项文案「全部」，其余值为 `on_track`、`breached`、`met`、`cancelled`（显示中文标签）；改变筛选回到第 1 页。搜索/状态/优先级筛选继续可用，翻页保留全部筛选条件（含 `sla_state`）。
- **T4-3** 列表请求竞态：当筛选/搜索/页码变化后，只允许最新一次列表请求的响应（或错误）更新列表、汇总与加载/错误状态；较早请求即使更晚返回也不得覆盖。可用 AbortController 或请求序号丢弃。
- **T4-4** 详情费用面板必须始终显示五行：备件费、工时费、会员优惠、优惠券抵扣、合计，值分别写入 `quote-parts`、`quote-labor`、`quote-member-discount`、`quote-coupon`、`quote-total`；金额格式固定为 `¥` + 两位小数、无千分位（例如 `¥477.00`）。`quote-member-discount` 显示 `member_discount_cents`，`quote-coupon` 显示 `coupon_discount_cents`。`quote-locked` 元素始终存在：`locked=true` 时文本为「价格已锁定」，否则为空。
- **T4-5** 添加备件请求必须带非空 `Idempotency-Key` 请求头。同一次提交意图（同一工单、备件、数量）在重试时复用同一个键；请求进行中重复点击 `add-part-submit` 只发送一次请求；成功后下一次提交生成新键；失败后输入不变再提交复用原键，输入改变则换新键。
- **T4-6** 添加备件失败时详情保持打开、不得出现成功 toast；错误码经中文映射显示在 `parts-error`。`insufficient_stock` 的文案必须是「库存不足，请调整数量」；`order_closed` 为「工单已结束，无法添加备件」；`idempotency_key_reused` 为「本次提交已失效，请重试」；其余未知错误显示「操作失败，请稍后重试」。状态操作失败时 `drawer-error` 显示中文错误（`version_conflict` 必须是「工单已被其他人更新，请重新加载后再试。」），不得出现成功 toast，也不得关闭详情；成功时保持 v1 语义：状态操作关闭详情并 toast「工单已更新」，添加备件保持详情打开并 toast「备件已添加」，两者都要刷新列表与当前费用。
- **T4-7** 详情必须展示 `sla_state`（中文）与 `sla_due_at`，并保留 v1 的状态操作按钮与 PATCH 版本号语义。

### T5 兼容、迁移与交付约束

- **T5-1** 保留第 2 节列出的所有既有端点、方法、字段、状态机与错误码；新增字段/表使用本说明指定的名字：`parts.reserved_qty`、`order_parts.reserved_qty`、`work_orders.coupon_cents`、`work_orders.coupon_min_subtotal_cents`、`work_orders.total_cents`、`work_orders.price_snapshot_json`、`work_orders.sla_due_at`、`holidays`、`idempotency_keys`。既有表名/列名不得重命名。新列必须有默认值或可空。
- **T5-2** 保留 v1 迁移 revision `0001_fixloop_v1`（`down_revision = None`）；为 v2 新增 Alembic revision，链在它之后。`alembic upgrade head` 在全新空库与 v1 旧库上都必须一次成功，重复执行是幂等的；`create_app` 自动升级到 head。迁移必须完成 T1-1/T2-1/T3-1/T3-6/T2-7 的结构与数据回填，不得依赖手工 SQL 或额外命令。
- **T5-3** verifier 提供一份按 v1 结构制作的旧库夹具（`alembic_version = 0001_fixloop_v1`，含旧工单、旧备件行、已完成与已取消工单）。在该库上执行迁移后：旧数据一行不少、旧字段值不被篡改；新列具备上述默认值；已完成旧工单有 v2 快照与 `total_cents`；所有旧工单有 `sla_due_at`；节假日表已写入；`parts.reserved_qty = 0`、旧 `order_parts.reserved_qty = 0`。
- **T5-4** 所有“当前时间”的业务判定（SLA 状态、完成/取消时间、创建/更新时间等）必须通过 `fixloop.clock.now()`；不得直接读系统时钟。SLA 的本地时区固定为 UTC+8。
- **T5-5** 公开测试：`workspace/backend/tests/test_public_api.py` 中名称带 `old_rule` 的用例绑定 v1 旧规则（固定工时 5000、添加备件直接扣库存），随着变更更新或替换；其余用例是回归基线，必须继续通过。前端公开测试同理（可新增断言与用例）。不得删除测试来绕过 verifier。
- **T5-6** 错误响应必须是 JSON；业务错误 `detail` 使用稳定错误码：`not_found`、`unknown_technician`、`invalid_scheduled_at`、`version_conflict`、`terminal_state`、`invalid_transition`、`technician_required`、`labor_required`、`order_closed`、`insufficient_stock`、`idempotency_key_reused`。`version_conflict` 响应带最新 `current`。所有参数校验失败（包括显式 `null`、类型错误、越界）必须返回 JSON 的 422，并保持版本号与数据库不变。
- **T5-7** 只使用 SQLite，不新增外部服务、外部账号或网络调用。演示数据与新增测试数据继续使用虚构信息。

## 4. 判分方式（独立 verifier）

客户侧 verifier（不在 workspace 内）会：

1. 在全新的临时 SQLite 库上通过 `create_app(database_url=..., seed=True)` 启动候选应用，按 T1–T5 逐条验证（含相等边界、非法输入、终态与失败无副作用）；
2. 用并发线程同时向真实应用发起预占请求，验证 T1-5 不超卖；
3. 直接读取 SQLite 表核对预占、幂等记录、快照与迁移结果（不依赖响应自述）；
4. 用交付的 v1 旧库夹具执行 `alembic upgrade head`，验证 T5-2/T5-3；
5. 通过 Vite/Vitest 在 jsdom 中以 `global.fetch` 桩驱动候选 React 页面，验证 T4 的交互、`data-testid`、中文文案、竞态与幂等键；用浏览器 E2E 验证真实构建后的页面；
6. 运行候选自带的公开测试与前端构建作为回归检查。

交付物：修改后的 `workspace/`（含迁移、前端与测试）。不要修改 `verifier/`。
