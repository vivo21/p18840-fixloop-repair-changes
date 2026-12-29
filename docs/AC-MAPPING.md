# 平台 AC 与交付物逐项映射（第 2 轮）

## 1. 平台验收标准（`GET /api/v1/problems/18840` 原文）

1. 一道完整的「FastAPI + React·需求变更」题：任务说明、初始 workspace、参考解、verifier 齐全。
2. 环境能独立启动并稳定复现。
3. verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能/交互。
4. 不完整实现与规避测试不通过；不同正确实现均通过。
5. 附来源与授权说明。

| AC | 交付证据 | 验证 |
| --- | --- | --- |
| AC1 完整题包 | `TASK.md`（任务说明 + 判分方式，含显式 null/严格 priority/同键并发口径）；`trajectory.md`；`workspace/` + `baseline` 分支（初始 workspace）；`solution-ref` / `solution/reference.patch`（参考解）；`alt-ref` / `solution/alternative.patch`（第二正确实现）；`verifier/`（43 后端 + 12 前端 + 15 E2E）；`docs/VERIFIER-DESIGN.md`、`docs/BRANCHES.md` | `verifier/validate_evidence.py`；分支表 `docs/BRANCHES.md`；`evidence/runs/*.json` |
| AC2 独立启动/稳定复现 | 固定依赖（`workspace/backend/requirements*.txt`、`workspace/web/package-lock.json`）；`create_app` 自动迁移；SQLite 无外部服务；固定种子与时钟；E2E 真实 uvicorn+Edge；CI 式运行器 `verifier/run.py` | `solution-ref`/`alt-ref` 全量 run 各 15/15 E2E 通过；并发与同键并发各 5/5 重复通过；v1 夹具迁移 7/7；全新克隆记录见 `EVIDENCE.md §10` |
| AC3 verifier 独立设计与覆盖 | verifier 不导入候选内部业务函数；HTTP/DB/夹具/构建产物四层；后端 43 例覆盖 T1–T5 + 回归 + 显式 null/类型/越界 + priority bool/float + 同键并发；前端 12 例覆盖 T4 + loading/empty/error + 三种错误文案；E2E 15 例覆盖真实交互与受控网络状态 | `evidence/runs/solution-ref.json`（43+12+15 全过）；`evidence/runs/baseline.json`（40+7+7 失败） |
| AC4 规避失败、不同正确实现通过 | `solution-ref` 与 `alt-ref` 两套架构不同的正确实现均全过；`evade-1..4` 各被目标用例拦截；补丁可独立还原 | 结果矩阵见 `README.md §三`、`docs/BRANCHES.md`、`evidence/runs/*.json` |
| AC5 来源与授权 | `SOURCES.md`（原创/虚构/授权声明）；`LICENSE`（MIT）；`THIRD_PARTY_NOTICES.md`；`third_party/python_packages.json`（32 包）与 `node_packages.json`（186 个已安装 name@version 实例，182 个唯一包名，含 4 个多版本） | 包元数据实测生成；`SOURCES.md §3` |

## 2. 工单 description 的【每题须含】逐条对证据（SOP §4.2）

| # | 工单原文条目 | 证据（文件 / 测试 / 说明） | 状态 |
| --- | --- | --- | --- |
| 1 | 任务说明 | `TASK.md`（1–4 节，含环境、v1 现状、T1–T5 最终口径、判分方式）；`trajectory.md`（四轮变更来龙去脉） | 有 |
| 2 | 初始 workspace（保留模块关系/依赖/业务数据/必要服务） | `workspace/`（`baseline` 分支）：FastAPI 路由/服务/模型/迁移/种子/公开测试；React 组件/API/中文文案/公开测试；`package-lock.json`、`requirements*.txt`；v1 迁移 `0001_fixloop_v1`；固定 5 客户/4 师傅/8 备件/16 工单种子；SQLite 服务零外依赖 | 有 |
| 3 | 参考解 | `solution-ref` 分支（`6e9ec3bf…`）与 `solution/reference.patch`；`alt-ref` 分支（`e5ee7e60…`）与 `solution/alternative.patch`；两套实现均 43+12+15 全过 | 有 |
| 4 | 验收标准或 verifier | `TASK.md §4` + `verifier/`（43 pytest + 12 Vitest + 15 Playwright）+ `verifier/fixtures/v1_fixloop.sql` + `verifier/run.py`；`docs/VERIFIER-DESIGN.md`；`docs/AC-MAPPING.md` | 有 |
| 5 | 来源可追溯、授权覆盖 AI 训练与评测并允许改写加工 | `SOURCES.md`（原创声明、虚构数据、授权范围、无有效凭证/隐私/无权第三方内容）；`LICENSE`（MIT）；`trajectory.md` 记录构建过程 | 有 |
| 6 | 不得含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容 | 种子/夹具/截图全部虚构（陈雨桐等化名、WO-100x、SKU 自拟）；`SOURCES.md` 声明；仓库内无 `.env`、token、密钥；第三方仅通过公开包管理器依赖并附许可清单 | 有 |
| 7 | 开源或购买素材须附来源与许可证 | 未使用外部素材/购买素材；依赖清单 `third_party/python_packages.json`（32）、`third_party/node_packages.json`（186 name@version 实例/182 唯一包名）、`THIRD_PARTY_NOTICES.md`；无 Playwright 浏览器二进制入库（E2E 使用本机 Edge） | 有 |

## 3. T1–T5 到 verifier 用例

| 变更 | 关键用例 |
| --- | --- |
| T1-1/2 预占与可用量 | `test_t1_reserve_does_not_consume_and_exposes_available`、`test_t1_legacy_seed_lines_are_not_reserved` |
| T1-2/4 幂等键 | `test_t1_requires_idempotency_key`、`test_t1_idempotent_replay_same_body`、`test_t1_same_key_different_payload_or_order_conflict`、`test_t1_failed_request_does_not_consume_key`、`test_t1_new_key_adds_again_and_rejects_bad_input`、`test_t1_concurrent_same_key_replays_once` |
| T1-5 并发 | `test_t1_concurrent_reservations_do_not_oversell`（+ `evidence/concurrency-*.txt` 各 5 次重复，含同键并发） |
| T1-6 完成/取消/失败无副作用 | `test_t1_complete_consumes_reserved_stock`、`test_t1_cancel_releases_reserved_stock`、`test_t1_completion_requires_technician_and_labor`、`test_t1_terminal_and_version_failures_have_no_inventory_effects` |
| T2-1/2/3 工时与会员 | `test_t2_expert_silver_breakdown_for_seed_order`、`test_t2_labor_rates_by_technician_level_and_unassigned`、`test_t2_member_discount_rounds_half_up` |
| T2-1/5 显式 null/类型 | `test_t5_patch_rejects_explicit_null_without_side_effects`、`test_t5_patch_rejects_invalid_types_and_ranges_without_side_effects`、`test_t5_patch_version_null_or_fraction_rejected`、`test_t5_patch_clearable_fields_keep_clear_semantics`、`test_t5_create_rejects_null_types_and_ranges_without_side_effects`、`test_t5_priority_rejects_bool_and_float_for_create_and_patch` |
| T2-4/5 优惠券 | `test_t2_coupon_threshold_cap_and_echo`、`test_t2_coupon_validation`、`test_t2_patch_coupon_changes_quote` |
| T2-6/7 快照 | `test_t2_completion_freezes_snapshot`、`test_t2_active_and_cancelled_quotes_are_live`、`test_t2_seeded_completed_orders_have_snapshots`、迁移回填用例 |
| T3-1/7 节假日与边界 | `test_t3_business_hours_priority_mapping`、`test_t3_after_hours_start_next_open`、`test_t3_sunday_and_holidays_are_skipped`、`test_t3_exact_boundaries`、`test_t3_holidays_endpoint` |
| T3-3/4/5 状态与筛选 | `test_t3_sla_states_and_met_breached`、`test_t3_priority_change_recomputes_due`、`test_t3_list_filter_by_sla_state_and_summary` |
| T4 前端 | 12 条 Vitest（`list.test.tsx` 6 + `drawer.test.tsx` 6）+ 15 条 E2E；`evidence/screenshots/` 25 张真实截图 |
| T5 兼容/迁移 | `test_t5_*` 7 条 + `test_t5_v1_regression_behaviors` + `test_t5_error_codes_are_json` + 5 条校验用例；`evidence/migration-*.txt` |
| 公开回归 | `workspace/backend/tests/test_public_api.py` 10 条 + `workspace/web/src/test/App.test.tsx` 6 条；正确实现全部通过 |
