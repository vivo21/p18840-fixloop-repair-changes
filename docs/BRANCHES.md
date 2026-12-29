# 分支与判分结果（第 2 轮）

`baseline` 为初始 workspace + 题面 + verifier 的公共基线；其余实现分支均以它为父提交，只改 `workspace/`。
7 个分支的 `verifier/` 树哈希完全一致：`6a7368fdc3b31882fdf3e0f1faacf62a93ec01a1`。

| 分支 | 完整 commit | 相对 baseline 的路线 | 预期判分 |
| --- | --- | --- | --- |
| `baseline` | `d0bc545c3737cfbe47d5d3ff8fc2bbd495e74302` | v1 原始实现 | 变更项全部失败 |
| `solution-ref` | `543a2695b7ae1f40850e8d5bb9aa2bba3bab4f28` | `BEGIN IMMEDIATE` + 条件 UPDATE；整数 half-up；完成快照；营业日历 SLA；前端请求序号；PATCH 非清空字段显式 null/严格类型 JSON 422 | 全部通过 |
| `alt-ref` | `a84ac882ede33582ae1189b694eab919bc365c23` | Decimal 计价 `billing.py`；按天展开营业区间；SQL CASE 过滤 SLA；条件 UPDATE 预占、唯一键冲突回滚并重放同键；前端 AbortController；同样的 null/严格类型校验 | 全部通过 |
| `evade-1` | `2538f7bd99fdf4320361dc146fde39ec983a0a26` | 校验请求头并写入幂等记录，但从不检查已存在键 | T1 重放/冲突/同键并发用例失败 |
| `evade-2` | `474492f84e0109e336c35e413359f69c6198229c` | `coupon_applied = coupon_cents > 0`，忽略 `coupon_min_subtotal_cents` | T2 优惠券门槛用例失败 |
| `evade-3` | `b10a4a06971204c1f1b12c4656fd2311c06ef041` | 营业时间只跳周日，忽略节假日表 | T3 节假日桥接用例失败 |
| `evade-4` | `5d723a3f50a9dc3032deda02f5e8c38839b153f6` | 前端去掉请求序号保护与添加备件 in-flight 保护 | T4 竞态/连点用例失败 |

补丁：`solution/reference.patch`、`solution/alternative.patch`、`evasion/evade-1..4.patch`（LF）。在干净 `baseline` 上 `git apply --check` 全部 exit 0，应用后与对应分支 `workspace/` 逐字节一致（`evidence/patches-apply.txt`）。

## 第 2 轮判分矩阵（42 后端 + 12 前端 + 15 E2E）

| 分支 | 公开后端 | 公开前端 | 后端 verifier | 前端 verifier | E2E | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 10 pass | 6 pass | 3 pass / 39 fail | 5 pass / 7 fail | 8 pass / 7 fail | 失败 |
| solution-ref | 10 pass | 6 pass | 42 pass | 12 pass | 15 pass | 通过 |
| alt-ref | 10 pass | 6 pass | 42 pass | 12 pass | 15 pass | 通过 |
| evade-1 | 9 pass / 1 fail | 6 pass | 39 pass / 3 fail | 12 pass | 15 pass | 失败 |
| evade-2 | 10 pass | 6 pass | 40 pass / 2 fail | 12 pass | 15 pass | 失败 |
| evade-3 | 10 pass | 6 pass | 41 pass / 1 fail | 12 pass | 15 pass | 失败 |
| evade-4 | 10 pass | 6 pass | 42 pass | 10 pass / 2 fail | 15 pass | 失败 |

## 各分支定向失败

- `evade-1`：`test_t1_idempotent_replay_same_body`、`test_t1_same_key_different_payload_or_order_conflict`、`test_t1_concurrent_same_key_replays_once`；公开测试 `test_old_rule_parts_add_reserves_stock` 也因重放断言失败。
- `evade-2`：`test_t2_coupon_threshold_cap_and_echo`、`test_t2_patch_coupon_changes_quote`。
- `evade-3`：`test_t3_sunday_and_holidays_are_skipped`。
- `evade-4`：`ignores stale list responses`、`double click on add part sends a single request`（前端 verifier 10 pass / 2 fail）；后端 42 与 E2E 15 仍通过——后端幂等键保证了真实页面连点不会重复预占，但前端「请求进行中只发一次」的契约由单元级 verifier 单独守住。
- baseline 的 7 条 E2E 失败集中在变更项：dashboard SLA、SLA 筛选/分页/搜索、详情费用、库存不足、完成锁定、连点、状态/优先级/重置/上一页；基线已具备的派单/开始/取消、版本冲突、空态、加载/错误、关闭抽屉、详情加载/错误等通用交互则通过。

## 结果来源

每个分支的结果由 `verifier/run.py --branch <branch>` 产出，原始 JSON 在 `evidence/runs/<branch>.json`，控制台日志在 `evidence/runs/<branch>.log`。分支与结果的对应 commit 以 JSON 的 `commit` 字段为准。
