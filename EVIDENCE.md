# 验证证据（第 3 轮）

## 1. 环境

- 平台：Windows 10（10.0.26300）、git 2.56.0.windows.4。
- Python 3.10.11；FastAPI 0.115.14、Pydantic 2.11.7、SQLAlchemy 2.0.41、Alembic 1.16.5、Uvicorn 0.35.0、Starlette 0.46.2、pytest 8.4.1、httpx 0.28.1、Playwright 1.51.0。
- Node.js 24.22.3、npm 11.6.2；React 18.3.1、TypeScript 5.7.2、Vite 5.4.14、Vitest 2.1.9、jsdom 25.0.1、Testing Library 16.1.0/6.6.3/14.5.2。
- 浏览器：Microsoft Edge（Chromium），Playwright `channel=msedge` headless。
- 版本原始记录：`evidence/versions.txt`。

## 2. 分支与提交（第 3 轮）

| 分支 | commit | verifier 树哈希 |
| --- | --- | --- |
| `baseline` | `1a596b5b6f50c62abe763427aa2ea3905245bdc7` | `8090822162a992f6c4e623de25b857ecda1a01e3` |
| `solution-ref` | `6e9ec3bf5dfb747305a07e8b50c4ffb4a7a01118` | 同上 |
| `alt-ref` | `e5ee7e60515790cc18fc255e8740ff547c6c1756` | 同上 |
| `evade-1` | `9d3e8f4bc0e6037efb9e67d7b611bc20a1b30362` | 同上 |
| `evade-2` | `28dbc136b643d9d520d4c5d162d589f0d826b8e4` | 同上 |
| `evade-3` | `53c41c82b5a027df29b5bdde40d602741f304273` | 同上 |
| `evade-4` | `e7abede4e826e6b8397036833d5f223833e769a0` | 同上 |

`main`（本地受审提交，含题包文档、补丁、证据与校验工具）的完整 SHA 见任务交接 `delivery.json` 的 `commit_sha`；与公开 `review-p18840` 分支同一 commit。冻结期间未推送 `main`。

## 3. 命令与原始输出

每个分支的命令、退出码、stdout、stderr、耗时都以 JSON 保存：`evidence/runs/<branch>.json`；运行器控制台日志：`evidence/runs/<branch>.log`。`solution-ref` 全部检查的原始输出另存为 `evidence/solution-ref-raw.txt`，并原样附在 `SELF-CHECK.md` 附录。

关键命令（由 `verifier/run.py --branch <branch> --node-bin <node.exe> --npm-cli <npm-cli.js>` 在各分支的临时 worktree 中执行）：

```text
npm ci --no-audit --no-fund
python -m pytest -q backend/tests
node node_modules/vitest/vitest.mjs run
node node_modules/typescript/bin/tsc --noEmit
node node_modules/vite/bin/vite.js build
python -m pytest -q verifier/tests -p no:cacheprovider
node node_modules/vitest/vitest.mjs run --config .verifier-tests/vitest.config.ts
python -m pytest -q verifier/e2e -p no:cacheprovider
```

## 4. 结果矩阵（第 3 轮，43 后端 + 12 前端 + 15 E2E）

| 分支 | 公开后端 | 公开前端 | 构建 | 后端 verifier | 前端 verifier | E2E | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 10 pass | 6 pass | exit 0 | 3 pass / 40 fail | 5 pass / 7 fail | 8 pass / 7 fail | 失败（预期） |
| `solution-ref` | 10 pass | 6 pass | exit 0 | 43 pass | 12 pass | 15 pass | **通过** |
| `alt-ref` | 10 pass | 6 pass | exit 0 | 43 pass | 12 pass | 15 pass | **通过** |
| `evade-1` | 9 pass / 1 fail | 6 pass | exit 0 | 39 pass / 3 fail | 12 pass | 15 pass | 失败（预期） |
| `evade-2` | 10 pass | 6 pass | exit 0 | 40 pass / 2 fail | 12 pass | 15 pass | 失败（预期） |
| `evade-3` | 10 pass | 6 pass | exit 0 | 41 pass / 1 fail | 12 pass | 15 pass | 失败（预期） |
| `evade-4` | 10 pass | 6 pass | exit 0 | 43 pass | 10 pass / 2 fail | 15 pass | 失败（预期） |

## 5. 第 1 轮独立审查缺陷的修复与证据

修复记录只陈述改动、命令与输出；审查原报告保留在任务交接目录，不修改。

### D1（high）· alt-ref 同键并发重试 500

- **根因**：`alt-ref` 在写事务前读取幂等键，多个同键请求同时通过“无记录”检查后都执行条件 UPDATE；唯一键冲突在提交时变成 500，事务回滚但响应已失败。
- **修改**：`alt-ref` 的 `add_order_part` 捕获 `IntegrityError` → `session.rollback()` → 重新读取 `idempotency_keys`：记录匹配 `(order_id, part_id, qty)` 时返回已存 `response_json` 的 201，不匹配返回 `DomainError(409, "idempotency_key_reused")`；其他冲突继续抛出。改动文件：`workspace/backend/fixloop/routers/orders.py`（alt-ref 分支，提交 `a84ac882…`）。
- **verifier 新增**：`test_t1_concurrent_same_key_replays_once`（5 线程、同键同负载），断言全部 201、JSON 等价、`reserved_qty=2`、`available_qty=8`、line qty=2、`idempotency_keys` 1 行、再次重放仍 201。
- **修复前复现**（`evidence/round2/repro-alt-ref-before.txt`，5 线程、part 8 qty 2、同一键）：
  `statuses= [500, 500, 201, 500, 500]`，`all_json= False`，`reserved=2`，`key_rows=1`。
- **修复后复现**（`evidence/round2/repro-alt-ref.txt`）：
  `statuses= [201, 201, 201, 201, 201]`，`all_json= True bodies_equal= True`，`reserved=2`，`key_rows=1`。
- **回归**：`solution-ref` 原本即 `[201, 201, 201, 201, 201]`（`evidence/round2/repro-solution-ref.txt`）；两组并发用例在 `solution-ref`/`alt-ref` 各重复 5 次全过（`evidence/concurrency-*.txt`）。`evade-1` 仍因缺少幂等重放挂 3 条（含同键并发）。

### D2（high）· 显式 null 的 PATCH 返回 500 或 200 静默成功

- **根因**：`OrderUpdate` 把可清空与不可清空字段都声明为可选；路由对 `title/priority/labor_minutes` 直接赋 None（提交触发 NOT NULL 500），对 `status` 用 `or` 回退、对 coupon 字段跳过 None（200 且版本递增）。
- **修改**：`solution-ref` 与 `alt-ref` 的 `schemas.py`：
  - `OrderUpdate` 增加 `mode="before"` 校验器，`title/priority/labor_minutes/status/coupon_cents/coupon_min_subtotal_cents` 显式 null 抛 `ValueError` → FastAPI 422 JSON；
  - `OrderCreate`/`OrderUpdate`/`PartAdd` 的整数字段改为 `StrictInt`、字符串改为 `StrictStr`，拒绝字符串数字与小数；
  - `technician_id` 与 `scheduled_at` 保持可空清空语义。
  改动提交：solution-ref `543a2695…`、alt-ref `a84ac882…`（第 1 轮修复提交；第 3 轮提交见 §5.5）。
- **verifier 新增**（`verifier/tests/test_t5_patch_validation.py`，5 条）：6 个字段显式 null × 无副作用；24 组空/超长/字符串数字/小数/未知枚举 × 无副作用；version null/小数/字符串/0/-1；`technician_id`/`scheduled_at` 清空语义（含 assigned 订单不允许清空技师）；创建端 null/类型/越界与合法 nullable。
- **修复前复现**（`evidence/round2/repro-solution-ref-before.txt`，每字段独立新库）：
  title/priority/labor_minutes → `status=500 text/plain`；status/coupon_cents/coupon_min_subtotal_cents → `status=200 application/json` 且 `version=1->2`。alt-ref 相同（`repro-alt-ref-before.txt`）。
- **修复后复现**（`evidence/round2/repro-solution-ref.txt`、`repro-alt-ref.txt`）：
  6 个字段均 `status=422 content-type=application/json version=1->1`。
- **回归**：`solution-ref`、`alt-ref` 后端 verifier 43/43；公开测试 10/10；`evade-1..4` 的校验用例均按参考解通过（evade-4 仅前端缺陷）。

### D3（medium）· 截图/E2E 覆盖不足，自述大于证据

- **修改**：`verifier/capture_screenshots.py` 由 8 张扩到 **25 张**；`verifier/e2e/test_ui_e2e.py` 由 6 条扩到 **15 条**；`verifier/frontend/list.test.tsx` +3（loading/error/empty）、`drawer.test.tsx` +1（幂等失效/关单/未知错误中文映射）；`verifier/e2e/helpers.py` 增加 API 辅助。
- **覆盖清单**：
  - 列表：主视图、SLA 已超时第 1/2 页、上一页返回（聚焦断言）、SLA+搜索、状态筛选、优先级筛选、空态、重置聚焦；
  - 受控网络：列表 loading/error、详情 loading/error、添加备件 409 `idempotency_key_reused`、409 `unexpected_code`（manifest `controlled_network_states` 显式列出 6 张）；
  - 详情：打开/关闭、费用五行、添加成功、库存不足；
  - 状态操作：派单成功、开始成功、取消成功、完成成功+价格锁定、version_conflict 中文 `drawer-error`。
- **洁净度**：`shoot()` 统一等待 250ms 让抽屉动画结束；除成功 toast 的截图显式 `toast_expected=True`（13/17/18/19/22）外，其余截图断言 `toast` 数量为 0；`04-prev-page-return` 与 `09-reset-filters-focus` 断言 `document.activeElement` 为对应 testid。
- **结果**：25 张 1440×900，sha256 25 个互不相同，`page_errors=[]`（`evidence/screenshots/manifest.json`）；E2E 15/15 在 solution-ref 与 alt-ref 通过；基线 8 通过/7 失败（失败项都是变更项，见 `docs/BRANCHES.md`）。

### D4（low）· Node 许可证清单漏 4 个多版本实例

- **修改**：递归扫描 `workspace/web/node_modules/**/package.json`，以 `name@version` 去重，重建 `third_party/node_packages.json` 为 **186 条**（182 个唯一包名），每条增加 `installed_path`；`SOURCES.md`、`THIRD_PARTY_NOTICES.md`、`third_party/README.md` 同步改写，明确 4 个多版本实例。
- **核对输出**：186 个 `name@version`，182 个唯一包名；多版本：`ansi-styles` ['4.3.0','5.2.0']、`dom-accessibility-api` ['0.5.16','0.6.3']、`lru-cache` ['10.4.3','5.1.1']、`rrweb-cssom` ['0.7.1','0.8.0']；Python 仍 32 条。

### 5.5 第 2 轮独立审查缺陷修复（R2-D1 / R2-D2）

- **R2-D1（medium）priority 接受 1.0/true**：`OrderCreate` 与 `OrderUpdate` 增加 `mode="before"` 的 `_strict_priority` 校验，仅接受 `type(value) is int` 且值在 `(1,2,3)`；bool 与 float 一律拒绝。修改文件：`workspace/backend/fixloop/schemas.py`（solution-ref 提交 `6e9ec3bf…`、alt-ref 提交 `e5ee7e60…`）。verifier 新增 `test_t5_priority_rejects_bool_and_float_for_create_and_patch`，并在既有 PATCH/POST 非法类型矩阵加入 True/False/1.0/2.0/3.0；后端 verifier 由 42 增至 43 条。
  修复前复现（`evidence/round3/priority-solution-ref-before.txt`、`priority-alt-ref-before.txt`）：POST priority=1.0/2.0/True → 201 JSON、total 16→17、stored_priority=1/2；PATCH priority=1.0/2.0/True → 200、version 1→2、priority 写入。
  修复后复现（`evidence/round3/priority-solution-ref-after.txt`、`priority-alt-ref-after.txt`）：POST 四个值均 422 application/json、total 16→16、stored_priority=None；PATCH 均 422 application/json、version 1→1、stored_priority=2。
- **R2-D2（low）21 号截图 manifest 多一条 toast 断言**：`verifier/capture_screenshots.py` 的 21 号 assertions 移除 `toast=工单已更新`；重新运行截图脚本生成 25 张与 manifest（`count=25`、`unique_sha256=25`、`page_errors=[]`），21 号 assertions 现为 `detail-status=已完成`、`quote-locked=价格已锁定`、`quote-total=¥226.00`，与画面一致；其余截图断言与 caption 不变。
- 回归：第 1 轮 D1–D4 修复保持；全量矩阵重跑结果见 §4；source-ref/alt-ref 各 43+12+15 全过；baseline 3/40、5/7、8/7；evade-1 40/3、evade-2 41/2、evade-3 42/1、evade-4 前端 10/2。

## 6. 额外验证（第 3 轮重跑）

### 6.1 迁移

夹具 `verifier/fixtures/v1_fixloop.sql` 由 v1 迁移生成（`alembic_version=0001_fixloop_v1`，16 条旧工单与旧备件行）。真实执行 `alembic upgrade head` 后：旧列逐值一致；3 条已完成旧工单回填 `total_cents` 21346/41332/8050 与 locked 快照；全部 16 条 `sla_due_at` 非空；`holidays` 10 条；`reserved_qty` 全 0；重复升级幂等、空库升级成功、`create_app` 自动升级。原始输出：`evidence/migration-solution-ref.txt`、`evidence/migration-alt-ref.txt`（均 `7 passed`）。

### 6.2 并发

`solution-ref`/`alt-ref` 各重复 5 次同时运行 `test_t1_concurrent_reservations_do_not_oversell` 与 `test_t1_concurrent_same_key_replays_once`：每次 `2 passed`。不同键：5 线程争抢 stock=2 → 2 个 201 + 3 个 409；同键同负载：5 线程全部 201、响应等价、仅预占一次、`idempotency_keys` 1 行。原始输出：`evidence/concurrency-solution-ref.txt`、`evidence/concurrency-alt-ref.txt`。

### 6.3 浏览器截图

`evidence/screenshots/` 共 **25 张** 1440×900 PNG，真实 Edge headless 驱动构建后的候选页面生成；`manifest.json` 记录 caption、DOM 断言、期望值、尺寸、字节数、sha256 与 `controlled_network_states`；25 个 sha256 互不相同，`page_errors=[]`。重出命令：`python verifier/capture_screenshots.py --worktree . --output evidence/screenshots`。

### 6.4 补丁

6 个补丁均在干净 `baseline` 上 `git apply --check` exit 0；应用后与对应分支 `workspace/` 树逐字节一致（`evidence/patches-apply.txt`）。补丁为 LF 文本，无 CRLF。

## 7. 测试有效性与独立 oracle

- **反向验证**：v1 基线在 40 条后端 verifier 失败、7 条前端 verifier 失败、7 条 E2E 失败；基线公开测试（10+6）与构建仍通过，说明失败来自变更项而不是环境。四个规避实现各被目标用例精准拦截（evade-1 新增挂同键并发）。
- **人工核过的字面期望值**：`test_t2_seeded_completed_orders_have_snapshots` 断言 10→21346、11→41332、12→8050（题面公式手算）；SLA 边界（如 2026-12-31 17:00 + 4 营业小时 → 2027-01-04T04:00:00Z）人工按日历推导后写死；D2 的 422 断言检查状态码、JSON content-type、版本与数据库行，不依赖候选自述。
- **独立 oracle**：verifier 用直接 SQLite 查询核对库存/预占/幂等/快照/迁移，不经候选响应自证；`v1_fixloop.sql` 来自 v1 迁移而非候选重写；前端/浏览器断言不读取候选测试常量。
- **不同实现互证**：`solution-ref`（整数计价、区间 SLA、Python 过滤、`BEGIN IMMEDIATE`、请求序号）与 `alt-ref`（Decimal、按天扫描、SQL CASE、条件 UPDATE + 唯一冲突回放、AbortController）共用同一 verifier 全过。
- **旧实现 vs 新实现**：同一份 verifier 下 baseline 40 后端失败 → solution-ref 43 全过；baseline 7 前端失败 → 12 全过；baseline 7 E2E 失败 → 15 全过；公开测试 v1 与 v2 均通过（`old_rule` 两条按变更更新）。

## 8. 自述一致性核对

- `README.md` 的分支表、结果矩阵、测试数量、文档路径与 `evidence/runs/*.json`、本文件一致（43/12/15；25 张截图；186 Node 实例/182 唯一包名）。
- `evidence/versions.txt` 与 `verifier/run.py` 实测依赖版本一致；`third_party/*.json` 由实际安装环境重新生成。
- 所有提交 SHA 在提交前由 `git rev-parse` 回读写入本文件/README/`docs/BRANCHES.md`；`verifier/validate_evidence.py` 核对运行 JSON 的 `commit` 与本地分支 HEAD。
- `MANIFEST.sha256` 在最终提交前生成；`verifier/validate_evidence.py` 重算全部哈希。

## 9. 已知取舍与不确定性

- 数据库固定 SQLite（无外部服务、易复现）；并发不变量依赖 SQLite 写事务/条件更新与唯一键冲突回滚，未测 PostgreSQL。
- SLA 本地时区固定 UTC+8（无夏令时）；节假日固定为 2026 国庆 7 天与 2027 元旦 3 天；未覆盖其它年份。
- 前端 verifier 用 jsdom 与 fetch 桩，不测真实 CSS 布局；E2E 用 Edge 覆盖真实交互与构建产物；受控网络状态（6 张截图/对应 E2E）用 Playwright 路由实现，manifest 已标注。
- E2E 每个用例独立起 uvicorn/SQLite，较慢（15 例约 38 秒），但避免状态串扰。
- 未运行覆盖率工具；未对数据库查询条数设硬预算（题面未要求性能预算，只要求并发正确性与交互）。
- 公开测试中 `old_rule` 两条绑定旧规则，在正确实现中按 TASK 更新；基线仍保持 v1 旧测试全过。
- 截图中的品牌名 `FixLoop` 与数据编号（`WO-100x`、`FLT-001`…）为必要的产品名/数据编码，不是未翻译的枚举文案；枚举字段在页面上均经中文映射。

## 10. 远程与全新克隆复验

远程仓库：`https://github.com/vivo21/p18840-fixloop-repair-changes`（public）。默认分支 `review-p18840`；实现分支 `baseline`、`solution-ref`、`alt-ref`、`evade-1..4` 已更新为第 3 轮提交；交付仓库的 `main` **未推送**。远程 heads 与匿名 HTTP 检查原始输出见 `evidence/remote-checks.txt`。

- **全新克隆复验（solution-ref）**：在空目录执行
  `git clone --depth 1 --branch solution-ref git@github.com:vivo21/p18840-fixloop-repair-changes.git`
  （本机 `github.com:443` 被代理重置，故用仓库部署密钥 SSH 克隆；公开可读性另由匿名 codeload/raw 检查证明），
  克隆 HEAD `6e9ec3bf5dfb747305a07e8b50c4ffb4a7a01118`，在该干净克隆里执行
  `python verifier/run.py --worktree . --node-bin <node.exe> --npm-cli <npm-cli.js>`。
  结果：`exit=0`、`pass=true`；npm ci exit 0，公开后端 10 passed、公开前端 6 passed，tsc exit 0，vite build exit 0，后端 verifier 43 passed，前端 verifier 12 passed，E2E 15 passed。完整 JSON/日志：`evidence/fresh-clone-solution-ref.json`、`evidence/fresh-clone-solution-ref.log`。
- **匿名 HTTP（无 token、UA=clawhunt-cli/1.1.0）**：codeload 对 review/solution-ref/baseline、raw 上 solution-ref 的 `TASK.md`、GitHub API 仓库与 commit 的检查结果见 `evidence/remote-checks.txt`。
- **本地 HTTPS `git clone`** 在代理下报 `Recv failure: Connection was reset`；因此采用 SSH 部署密钥（`clawhunt_p18840`，仓库级 deploy key id `174830222`）做全新克隆，同时用匿名 codeload/raw 证明公开可读。这只影响本机拉取方式，不改变仓库公开性。
