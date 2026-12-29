# 执行方自查报告（八道闸门）· p18840（第 3 轮）

**状态：第 1 轮 D1–D4 与第 2 轮 R2-D1/R2-D2 已修复，已从 P4/P5 重跑测试与证据，冻结待第 3 轮独立审查，未向平台提交 solution（R1）。**
受审 commit：本地 `main` / 公开 `review-p18840`（完整 SHA 见 `delivery.json` 的 `commit_sha`）。

## 0. 任务事实（2026-12-29 读取 `GET /api/v1/problems/18840`）

- 标题：[客户代发] B5 需求变更·FastAPI + React·困难·#09827（平台托管 $95）
- 状态 `in_progress`，`escrow_status=funded`，`escrow_amount=9025` 分（$90.25），`price=9025`，`reference_price=9500`。
- `assignment_deadline=2027-01-01T03:55:06.189702`（无 Z，按平台惯例为 UTC），`hand_in_window_hours=72`，`deadline=null`。
- `max_rework_rounds=3`，`rework_count=0`，`delivery_channel=platform_only`，`delivery_workspace_status=none`，`repo_visibility=public`，`repo_access_method=none`。
- `acceptance_criteria` 五条（原文见 `docs/AC-MAPPING.md §1`），`assigned_to_me=true`。

## 独立审查缺陷处置（执行方记录：缺陷 → 修改 → 测试证据）

| 审查缺陷 | 处置 | 修改文件/提交 | 测试与证据 |
| --- | --- | --- | --- |
| D1 high：alt-ref 同键并发重试 500 | 捕获 `IntegrityError` → 回滚 → 读已存幂等记录并重放/冲突；verifier 新增同键并发用例 | alt-ref `workspace/backend/fixloop/routers/orders.py`（提交 `a84ac882…`）；`verifier/tests/test_t1_reservations.py` 基准分支 | 修复前 `[500,500,201,500,500]` → 修复后 `[201,201,201,201,201]`，`bodies_equal=True`，`reserved=2`，`key_rows=1`（`evidence/round2/repro-alt-ref*.txt`）；并发用例 5 次重复全过（`evidence/concurrency-alt-ref.txt`）；alt-ref 42/42 后端通过 |
| D2 high：PATCH 显式 null 出现 500/200 | `OrderUpdate` 对 6 个不可清空字段显式 null 返回 JSON 422；整数字段/字符串字段改严格类型；保留 `technician_id/scheduled_at` 清空 | solution-ref / alt-ref `workspace/backend/fixloop/schemas.py`（提交 `543a2695…` / `a84ac882…`）；`verifier/tests/test_t5_patch_validation.py` | 修复前 title/priority/labor_minutes 500 text/plain、status/coupon 200 且 version 1→2；修复后 6 字段均 422 application/json、`version=1->1`（`evidence/round2/repro-*-before.txt` 与 `repro-*.txt`）；5 条新校验用例通过 |
| D3 medium：截图/E2E 覆盖不足 | 截图 8→25，E2E 6→15，前端 8→12；覆盖状态/优先级/SLA/重置/上一页、空/加载/错误、详情开合/加载/错误、添加失败/幂等/未知错误、派单/开始/取消/完成/版本冲突；截图前等待动画、非成功 toast 截图断言无残留 | `verifier/capture_screenshots.py`、`verifier/e2e/test_ui_e2e.py`、`verifier/e2e/helpers.py`、`verifier/frontend/list.test.tsx`、`verifier/frontend/drawer.test.tsx`（baseline 提交 `d0bc545…`） | 25 张截图 sha256 互不相同、`page_errors=[]`（`evidence/screenshots/manifest.json`）；E2E 15/15、前端 verifier 12/12 于 solution-ref/alt-ref 通过 |
| D4 low：Node 清单漏 4 个多版本 | 递归扫描 node_modules，按 `name@version` 去重重建；文档同步 | `third_party/node_packages.json`、`SOURCES.md`、`THIRD_PARTY_NOTICES.md`、`third_party/README.md` | 186 个 `name@version`、182 个唯一包名；多版本 ansi-styles/dom-accessibility-api/lru-cache/rrweb-cssom 均列出；Python 32 条不变 |
| R2-D1 medium：priority 接受 1.0/true | `OrderCreate`/`OrderUpdate` 增加 mode=before 严格整数校验，仅接受 JSON 整数 1/2/3；拒绝 bool/float/字符串；POST 不落库、PATCH 不递增 version | solution-ref/alt-ref `workspace/backend/fixloop/schemas.py`（提交 `6e9ec3bf…` / `e5ee7e60…`）；`verifier/tests/test_t5_patch_validation.py` | 修复前 POST 1.0/2.0/True→201、PATCH→200 version 1→2；修复后 6 个值（True/False/1.0/2.0/3.0）均 422 JSON、total 16→16、version 1→1、priority 不变（`evidence/round3/priority-*-before.txt` 与 `priority-*-after.txt`）；后端 verifier 43/43 |
| R2-D2 low：21 号截图 manifest 含不存在的 toast 断言 | 从 21 号 assertions 移除 `toast=工单已更新`，重出 25 张截图与 manifest | `verifier/capture_screenshots.py`（baseline 提交 `1a596b5…`） | 25 张 sha256 互异、`page_errors=[]`、21 号 assertions 仅保留已完成/已锁定/¥226.00；画面无 toast 与断言一致（`evidence/screenshots/manifest.json`） |

审查结论原文保留在任务交接目录的 `review.json`/`review.md`，执行方未修改审查报告。

## 4.1 内容与规格

- [x] **AC 与 T1–T5 逐条有测试**：`docs/AC-MAPPING.md §3`；后端 43 条（T1 13 / T2 9 / T3 8 / T5 迁移 7 / T5 校验 6）、前端 12 条、E2E 15 条。
- [x] **规格名词有定义**：`TASK.md §2` v1 字段/状态机/错误码；`§3` 预占/幂等（含同键并发）、`subtotal_cents`、会员/优惠券、显式 null 拒绝与严格类型、`sla_hours/sla_due_at/sla_state`、营业日历；`§4` 判分方式。
- [x] **边界覆盖**：空/非法输入（qty 0/100/1.5、未知 id、停用师傅、无时区时间）、终态、版本冲突、失败无副作用、幂等重放/冲突/失败不占键、**同键并发 5 线程**、**不同键并发不超卖**、完成/取消释放预占、金额 half-up 边界、优惠券门槛/封顶/未达门槛、SLA 09:00/14:00/15:00/18:00/下班后/周日/节假日跨年、翻页/搜索/SLA 筛选、竞态/连点、**显式 null/字符串数字/小数/越界 × 6 字段 + 可清空字段语义**、v1 夹具迁移逐列一致与幂等。
- [x] **数据虚构**：种子 5 客户/4 师傅/8 备件/16 工单、迁移夹具、截图均化名与自拟编号（`SOURCES.md §2`）；无真实生产数据/有效凭证/隐私。
- [x] **文案语言闸门**：页面文案简体中文；`web/src/labels.ts` 对状态/优先级/会员/师傅等级/SLA/错误码做中文映射；前端 verifier 的“中文枚举渲染”与新增 loading/empty/error/错误文案用例、每条 E2E 均扫可见文本；`FixLoop`、`WO-100x`、`FLT-001` 为产品名/数据编码（已在 `EVIDENCE.md §9` 说明）。

## 4.2 交付物逐项对照

工单 description 的【每题须含】与【权利与合规】逐条对照见 `docs/AC-MAPPING.md §2`（任务说明 / 初始 workspace / 参考解 / 验收标准或 verifier / 来源授权 / 无真实数据凭证 / 第三方素材许可）。反向核对：每个文件都指向题面某条或验证工具链；25 张截图逐一对应 T4 页面路径（`evidence/screenshots/manifest.json`）。

## 4.3 证据覆盖

- 主视图：`01-dashboard-default.png`。
- AC 点名与交互状态：SLA 已超时第 1/2 页（02/03）、上一页返回（04）、SLA+搜索（05）、状态筛选（06）、优先级筛选（07）、空态（08）、重置聚焦（09）。
- 受控网络：列表 loading/error（10/11）、添加备件幂等失效/未知错误（15/16）、详情 loading/error（24/25）——manifest 的 `controlled_network_states` 标注。
- 详情与费用：费用五行（12）、添加成功（13）、库存不足（14）。
- 控件成功/失败/结束态：派单成功（17）、开始成功（18）、取消成功（19）、version_conflict 失败（20）、完成锁定（21）、连点单次预占（22）、关闭抽屉（23）。
- 每张图 caption + `assertions` + `expected` + 尺寸 + sha256；25 个 sha256 互不相同；`page_errors=[]`；截图前 `scrollTo(0,0)`、抽屉类滚到底部、统一等待 250ms 让动画结束；除成功 toast 截图显式 `toast_expected` 外断言无残留 toast。
- 截图脚本可重跑：`python verifier/capture_screenshots.py --worktree . --output evidence/screenshots`（临时 SQLite + 固定时钟 + 真实 Edge headless）。

## 4.4 测试有效性（反向验证）

- [x] **旧实现塞回新测试必须失败**：`baseline` 后端 verifier `3 passed, 40 failed`、前端 `5 passed, 7 failed`、E2E `8 passed, 7 failed`（`evidence/runs/baseline.json`）；基线公开测试 10+6 全过、构建 exit 0。
- [x] **至少一份人工核过字面期望值**：报价金值（10→21346、11→41332、12→8050；senior 3 分钟 gold→481/silver→507；coupon 门槛/封顶）与 SLA 边界日期按题面公式人工推导写死；D2 断言 422 JSON + 版本/数据库不变。
- [x] **测试与实现不共享错误假设**：verifier 直连 SQLite、独立 v1 夹具、两套不同实现；D1 修复前 alt-ref 复现失败、修复后通过；D2 修复前 500/200、修复后 422。
- [x] **规避拦截**：`evade-1..4` 各自只挂目标用例（evade-1 现挂 3 条，含同键并发）。

## 4.5 真实输入验证

- 不使用第三方公开语料（本题为原创全栈工程/基准题）；使用固定虚构业务数据：5 客户、4 师傅、8 备件、16 工单，含已完成/已取消/无师傅/历史预占行。
- 独立 oracle：直接 SQLite 表行（`parts.reserved_qty`、`order_parts.reserved_qty`、`work_orders.total_cents/price_snapshot_json/sla_due_at`、`idempotency_keys`、`holidays`）与手工金值；不依赖候选响应自证。
- 迁移：真实 v1 旧库夹具 + 真实 Alembic CLI；旧列逐列前后比较（`evidence/migration-*.txt`，均 7 passed）。
- 真实浏览器：真实构建产物 + 真实 uvicorn + Edge E2E 15 例；25 张真实像素截图；受控网络状态用 Playwright 路由实现并标注。
- 旧实现 vs 新实现差异：后端 40 项、前端 7 项、E2E 7 项从失败到通过。

## 4.6 仓库与可访问性

- `git status` 在最终提交后应为干净（临时缓存与依赖目录均 `.gitignore`；证据已纳入提交）。
- 远程 HEAD 与本地一致：`baseline`、`solution-ref`、`alt-ref`、`evade-1..4` 已推送公开仓库；`review-p18840` 为受审分支；交付仓库 `main` 未推送（冻结要求）。
- 匿名可访问性：匿名 codeload 对 review/solution-ref/baseline 均 200，raw 与 API 检查见 `evidence/remote-checks.txt`；`scripts/linkcheck.py` 对最终 `delivery.json` 的门禁结果记录在任务交接 `selfcheck.md`。
- 全新空目录克隆 solution-ref 后全量运行：见 `EVIDENCE.md §10`（新提交 `6e9ec3bf…`，公开 10+6、后端 43、前端 12、E2E 15 全过）。
- 无网盘/登录/提取码/localhost 依赖；截图、日志、脚本全部入库；正文附件都指向 GitHub blob 固定 SHA。

## 4.7 自述一致性

- `README.md` 分支 SHA、结果矩阵、测试数量与 `evidence/runs/*.json` 核对；`EVIDENCE.md §8` 记录。
- 依赖版本：`evidence/versions.txt`、`verifier/run.py` 的 `dependency_versions`。
- `delivery.json` 的 `commit_sha` 会在提交前用 `git rev-parse HEAD` 回填，并核对远程 `review-p18840` HEAD。
- `MANIFEST.sha256` 在最终提交前生成；`verifier/validate_evidence.py` 重算全部文件哈希、25 张截图哈希/尺寸、结果矩阵与补丁 LF。

## 4.8 经济动作

- 交付形态：public GitHub 仓库 + `github_repo` 资产 + 固定 commit 的 GitHub blob 附件 + `solution_text` 内联核心代码/输出摘要。
- deadline：`2027-01-01T03:55:06.189702Z`；`hand_in_window_hours=72`；`max_rework_rounds=3`；`delivery_channel=platform_only`（按 SOP §4.9 用 public 仓库交付）；`escrow_status=funded`。
- 净收益：中标 9025 分（$90.25）；平台费 25% → 约 $67.69，验收后 96h 内分享订单费率 25%→10% → 约 $81.23（分享是管理页 UI 动作，验收通过后必须提醒；本轮尚未验收）。知识包在 `status=submitted` 后才出现且需主人拍板，本轮未提交。
- 交付前未调用任何改变平台订单状态的 API（无 `/solution`、`/messages`、`/bid`、认领/放弃/取消/知识包提交）。本轮只做了只读 `GET /api/v1/problems/18840` 与本地构建/验证。

## 已知取舍与不确定性

- SQLite-only；并发只验证单机多线程 + 数据库写事务/条件更新/唯一冲突回放，未验证 PostgreSQL 或跨进程。
- SLA 固定 UTC+8、固定 2026 国庆/2027 元旦节假日表；未覆盖其它年份或调休。
- 初始 `workspace/README.md` 是 v1 文档；变更后行为以 `TASK.md` 为准（solution-ref/alt-ref 未改该 README）。
- E2E 依赖 Microsoft Edge 与本机 Playwright；无 Edge 时可用 `run.py --skip-e2e` 跑后端/前端 verifier。
- 6 张加载/错误/受控错误截图使用 Playwright 路由挂起或返回错误；在 manifest 中显式列出，不被表述为真实后端故障。
- 未运行覆盖率工具；未设置查询条数预算（题面未要求）。
- `baseline` 通过 3 条后端 verifier 用例：seed-only-empty 既有约束、version-null 校验、可清空字段语义，均不涉及 D2 新增的非空/严格类型要求。

## 阻塞情况

无技术阻塞。按 R1 冻结：等待工作台第 3 轮独立审查与放行，不自行提交 solution；未创建 `blocker.md`。

---

## 附录：solution-ref 原始输出全文（第 3 轮）

```text
commit=6e9ec3bf5dfb747305a07e8b50c4ffb4a7a01118  pass=True  duration_s=76.5
========================================================================
[npm_ci] exit_code=0 duration_s=10.094
$ D:\Software\DSH\resources\runtime\primary-runtime\dependencies\node\bin\node.exe D:\ClawHunt\.workbuddy\npm-cli\package\bin\npm-cli.js ci --no-audit --no-fund
--- stdout ---

added 186 packages in 10s
--- stderr ---
npm warn deprecated whatwg-encoding@3.1.1: Use @exodus/bytes instead for a more spec-conformant and faster implementation
========================================================================
[public_backend] exit_code=0 duration_s=3.312
$ D:\ClawHunt\deliverables\p18840-fixloop-repair-changes\.venv\Scripts\python.exe -m pytest -q backend/tests
--- stdout ---
..........                                                               [100%]
============================== warnings summary ===============================
D:\ClawHunt\deliverables\p18840-fixloop-repair-changes\.venv\lib\site-packages\starlette\testclient.py:37
  D:\ClawHunt\deliverables\p18840-fixloop-repair-changes\.venv\lib\site-packages\starlette\testclient.py:37: DeprecationWarning: The anyio.abc.BlockingPortal alias is deprecated, use anyio.from_thread.BlockingPortal instead.
    _PortalFactoryType = typing.Callable[[], typing.ContextManager[anyio.abc.BlockingPortal]]

backend/tests/test_public_api.py: 10 warnings
  D:\ClawHunt\deliverables\p18840-fixloop-repair-changes\.venv\lib\site-packages\alembic\config.py:598: DeprecationWarning: No path_separator found in configuration; falling back to legacy splitting on spaces, commas, and colons for prepend_sys_path.  Consider adding path_separator=os to Alembic config.
    util.warn_deprecated(

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
10 passed, 11 warnings in 1.71s
--- stderr ---

========================================================================
[public_frontend] exit_code=0 duration_s=2.938
$ D:\Software\DSH\resources\runtime\primary-runtime\dependencies\node\bin\node.exe node_modules/vitest/vitest.mjs run
--- stdout ---

 RUN  v2.1.9 C:/Users/Hzj/AppData/Local/Temp/fixloop-grade-solution-ref-hwh7e5sb/workspace/web

 ✓ src/test/App.test.tsx (6 tests) 943ms
   ✓ FixLoop 工单列表 > 搜索与状态筛选进入请求参数，翻页时保留筛选条件 356ms

 Test Files  1 passed (1)
      Tests  6 passed (6)
   Start at  13:53:30
   Duration  2.39s (transform 184ms, setup 145ms, collect 442ms, tests 943ms, environment 502ms, prepare 120ms)
--- stderr ---

========================================================================
[typecheck] exit_code=0 duration_s=1.781
$ D:\Software\DSH\resources\runtime\primary-runtime\dependencies\node\bin\node.exe node_modules/typescript/bin/tsc --noEmit
--- stdout ---

--- stderr ---

========================================================================
[web_build] exit_code=0 duration_s=1.094
$ D:\Software\DSH\resources\runtime\primary-runtime\dependencies\node\bin\node.exe node_modules/vite/bin/vite.js build
--- stdout ---
vite v5.4.14 building for production...
transforming...
✓ 37 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                   0.40 kB │ gzip:  0.30 kB
dist/assets/index-CW3WFIv3.css    8.50 kB │ gzip:  2.48 kB
dist/assets/index-C_6FkMV5.js   160.39 kB │ gzip: 51.63 kB
✓ built in 619ms
--- stderr ---

========================================================================
[backend_verifier] exit_code=0 duration_s=14.328
$ D:\ClawHunt\deliverables\p18840-fixloop-repair-changes\.venv\Scripts\python.exe -m pytest -q verifier/tests -p no:cacheprovider
--- stdout ---
...........................................                              [100%]
43 passed in 12.43s
--- stderr ---

========================================================================
[frontend_verifier] exit_code=0 duration_s=3.687
$ D:\Software\DSH\resources\runtime\primary-runtime\dependencies\node\bin\node.exe node_modules/vitest/vitest.mjs run --config .verifier-tests/vitest.config.ts
--- stdout ---

 RUN  v2.1.9 C:/Users/Hzj/AppData/Local/Temp/fixloop-grade-solution-ref-hwh7e5sb/workspace/web/.verifier-tests

 ✓ list.test.tsx (6 tests) 956ms
   ✓ T4 list > sends sla_state and keeps filters across pages 401ms
   ✓ T4 list > ignores stale list responses 405ms
 ✓ drawer.test.tsx (6 tests) 1176ms

 Test Files  2 passed (2)
      Tests  12 passed (12)
   Start at  13:53:50
   Duration  3.05s (transform 191ms, setup 378ms, collect 929ms, tests 2.13s, environment 1.49s, prepare 304ms)
--- stderr ---

========================================================================
[e2e] exit_code=0 duration_s=38.141
$ D:\ClawHunt\deliverables\p18840-fixloop-repair-changes\.venv\Scripts\python.exe -m pytest -q verifier/e2e -p no:cacheprovider
--- stdout ---
...............                                                          [100%]
15 passed in 36.37s
--- stderr ---
```
