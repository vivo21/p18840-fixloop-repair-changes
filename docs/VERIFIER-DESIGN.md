# Verifier 设计（第 2 轮）

## 1. 目标与独立性

verifier 只通过客户可观察的契约判分，不导入候选内部业务函数、不读候选测试的期望值：

- 后端：通过 `fixloop.main.create_app(database_url=..., seed=True, static_dir=...)` 启动候选应用，经 ASGI/TestClient 发 HTTP 请求；断言响应状态码、JSON 字段与数据库真实行。
- 直接 SQLite 核对：用独立 `sqlite3` 连接读取 `parts.reserved_qty`、`order_parts.reserved_qty`、`work_orders.total_cents`、`price_snapshot_json`、`sla_due_at`、`idempotency_keys`、`holidays` 等题面固定的表/列名；不依赖候选的 ORM 类或序列化函数。
- 迁移：使用独立制作的 v1 旧库夹具（`fixtures/v1_fixloop.sql`，由 v1 迁移生成，含 `alembic_version=0001_fixloop_v1`），以真实 Alembic CLI 执行 `upgrade head`，比较升级前后的旧列逐值一致。
- 前端：在 jsdom 里用 `global.fetch` 桩渲染候选 `web/src/App.tsx` 的默认导出，通过 TASK 指定的 `data-testid` 与可见中文文案断言交互；桩支持 `AbortSignal`，因此 AbortController 与请求序号两种正确实现都能通过。
- 浏览器：真实构建候选前端、用 uvicorn 启动候选后端、Playwright（`channel=msedge`）驱动真实页面；受控网络状态用 Playwright 路由挂起或返回错误实现，并在截图 manifest 标注。

参考解（`solution-ref`）与另一套实现（`alt-ref`）在模块划分、计价库（整数 vs Decimal）、SLA 算法（区间消耗 vs 按天展开）、列表 SLA 过滤（Python vs SQL CASE）、预占原语（`BEGIN IMMEDIATE` vs 条件 UPDATE + 唯一冲突回放）、前端竞态原语（请求序号 vs AbortController）上均不同，二者都被同一份 verifier 判为全过。

## 2. 后端 verifier（43 例）

| 文件 | 用例数 | 覆盖 |
| --- | --- | --- |
| `verifier/tests/test_t1_reservations.py` | 13 | 预占不扣库存、`reserved_qty/available_qty`、幂等头校验、同键同体重放、同键不同内容/工单冲突、失败不占键、新键累加与非法输入、终态拒绝、完成消耗预占、取消释放预占、完成前置条件（师傅/工时）、版本冲突/非法流转/终态无副作用、5 线程**不同键**并发不超卖、5 线程**同键同负载**并发重放且只预占一次、历史行 reserved=0 |
| `verifier/tests/test_t2_pricing.py` | 9 | expert/silver 完整报价、三档工时单价与未指派、会员折扣 half-up 边界（534×5%=27、534×10%=53）、优惠券门槛/封顶/回显、字段校验、PATCH 优惠券、完成快照冻结（改目录价不影响）、活跃/取消实时报价、种子已完成工单快照金值（21346/41332/8050） |
| `verifier/tests/test_t3_sla.py` | 8 | 优先级 4/8/16 小时、18:00 与下班后起算、周日跳过、节假日桥接（2026-12-31→2027-01-04）、09:00/14:00/15:00 边界、改优先级重算、state 的 on_track/breached/met/cancelled 及相等边界、列表 sla_state 筛选与 summary、节假日端点 10 条 |
| `verifier/tests/test_t5_migration_compat.py` | 7 | 新库 schema/head/holidays、v1 夹具升级保留旧数据并回填（3 个快照金值、全部 sla_due_at、reserved=0）、升级幂等、空库迁移、seed 只在空库写、v1 回归（列表/搜索/分页/详情/版本冲突/创建/状态机/备件）、错误码 JSON |
| `verifier/tests/test_t5_patch_validation.py` | 6 | PATCH 6 个不可清空字段显式 null → 422 JSON 且版本/字段不变；非法类型/越界矩阵（空/超长/字符串数字/小数/未知枚举，含 priority 的 true/false/1.0/2.0/3.0）无副作用；version null/小数/字符串/0/-1；可清空字段 `technician_id/scheduled_at` 语义；创建端 null/类型/越界与合法 nullable；独立 priority 用例覆盖 POST/PATCH 的 True/False/1.0/2.0/3.0 并核对版本、总数与数据库行不变 |

计时与随机性：SLA 相关用例全部通过 `FIXLOOP_NOW` 固定时钟；种子固定；并发用例使用 `threading.Barrier` 同时发起 5 个真实 HTTP 请求：
- 不同键争抢 stock=2：断言状态码排序 `[201, 201, 409, 409, 409]` 及落库 reserved=2；
- 同键同负载重复 5 次：断言全部 201、响应体等价、reserved=2、line qty=2、关键表各一行、重放仍 201。

## 3. 前端 verifier（12 例）

`verifier/frontend/` 在运行时复制到 `workspace/web/.verifier-tests/`，用候选自己的 `node_modules/vitest` 与一份独立 `vitest.config.ts`（root 指向复制目录）执行。

- `list.test.tsx`（6）：SLA 中文标签与中文枚举渲染、`sla-filter`/搜索/翻页保留参数、旧列表响应不覆盖最新结果（AbortSignal 桩同时支持取消实现）、列表加载态、列表错误态、空态。
- `drawer.test.tsx`（6）：五行费用与金额格式（¥427.00 / ¥159.00 / ¥7.95 / ¥0.00 / ¥578.05）、锁定标记与优惠券、失败后复用 Idempotency-Key / 成功后换新键、连点只发一次 POST、409 version_conflict 的中文文案且详情不关闭、无成功 toast；幂等失效/关单/未知错误的中文映射。

## 4. 浏览器 E2E（15 例）

`verifier/e2e/` 每个用例使用独立临时 SQLite、`FIXLOOP_NOW=2026-12-21T06:00:00Z`、真实 uvicorn（候选构建后的 `web/dist` 由后端托管）、Playwright Edge headless 1440×900：

1. 仪表盘：16 条、8 行、SLA 筛选存在、无 pageerror；
2. SLA=已超时 12 条 → 翻页保留筛选 → 搜索“空调”3 条；
3. WO-1007 详情费用明细 → 添加空调滤网 → 合计 ¥616.05、备件行 3；
4. WO-1001 风扇电机 ×3 库存不足 → 中文错误、详情保持、无 toast、合计仍 ¥344.00；
5. WO-1009 完成维修 → 关闭详情/toast → 重新打开 quote-locked「价格已锁定」、合计 ¥226.00；
6. WO-1001 同步双 click 添加进水阀 → 仅一次预占、合计 ¥387.00、进水阀一行；
7. 派单成功：WO-1001 选择赵师傅 → toast「工单已更新」、状态「已派单」；
8. 开始维修成功：WO-1004 → toast、状态「维修中」；
9. 取消工单成功：WO-1002 → toast、状态「已取消」；
10. 版本冲突：WO-1006 外部更新版本后点击开始维修 → 409，`drawer-error` 中文「工单已被其他人更新，请重新加载后再试。」，详情保持、无 toast；
11. 状态/优先级筛选、重置、SLA 已超时分页、下一页、上一页返回且筛选保留；
12. 空态：搜索不存在 → 「没有符合条件的工单」；
13. 列表加载/错误：路由挂起显示「正在加载工单…」，路由 500 显示「加载失败，请稍后重试」；
14. 关闭抽屉：点击「关闭」后详情消失、列表保留；
15. 详情加载/错误：挂起显示「正在读取工单…」，500 显示「加载工单失败，请稍后重试」且抽屉保持。

## 5. 截图（25 张）与证据覆盖

`verifier/capture_screenshots.py` 一条命令重出 25 张 1440×900 PNG 与 `manifest.json`（caption、DOM 断言、期望、尺寸、字节数、sha256、`controlled_network_states`）。覆盖：
- 主视图、SLA 已超时第 1/2 页、上一页返回聚焦、SLA+搜索、状态筛选、优先级筛选、空态、重置聚焦；
- 列表加载/错误、详情加载/错误（受控路由）；
- 详情费用、添加成功、库存不足、幂等失效、未知错误、关闭抽屉；
- 派单/开始/取消成功、版本冲突失败、完成锁定、连点单次预占。
截图前等待 250ms 让抽屉动画结束；除成功 toast 的截图显式 `toast_expected=True` 外，其余截图断言页面无 toast。25 个 sha256 互不相同。

## 6. 运行器

`verifier/run.py` 顺序：`npm ci`（缺 node_modules 时）→ 公开后端 → 公开前端 → `tsc --noEmit` → `vite build` → 后端 verifier → 前端 verifier → E2E；每步保存命令、exit code、stdout/stderr、耗时，写入 `--result-json`。`--branch` 会创建临时 git worktree 并在结束后清理。

## 7. 判分口径与反规避

- 所有「失败不得有副作用」都同时断言响应状态、业务表行与关联库存/预占/幂等记录。
- 幂等重放比较完整响应 JSON；同键不同负载/工单必须 409；同键并发全部 201 且只落一次。
- 显式 null / 字符串数字 / 小数 / 布尔 / 越界均断言 422 JSON 且版本号、字段、数据库不变；priority 仅接受 JSON 整数 1/2/3。
- 完成快照用直接改 `parts.unit_price_cents` 的方式证明不是现算。
- 迁移用独立 v1 夹具与逐列前后比较，不能通过重建空库蒙混。
- `evade-1..4` 覆盖 T1/T2/T3/T4 四类典型规避，各自只被目标用例拦截，证明用例既有效又不过度耦合实现。
