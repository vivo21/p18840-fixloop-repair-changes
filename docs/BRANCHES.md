# 分支与判分结果（第 3 轮）

`baseline` 为初始 workspace + 题面 + verifier 的公共基线；其余实现分支均以它为父提交，只改 `workspace/`。
7 个分支的 `verifier/` 树哈希完全一致：`8090822162a992f6c4e623de25b857ecda1a01e3`。

| 分支 | 完整 commit | 相对 baseline 的路线 | 预期判分 |
| --- | --- | --- | --- |
| `baseline` | `1a596b5b6f50c62abe763427aa2ea3905245bdc7` | v1 原始实现 | 变更项失败 |
| `solution-ref` | `6e9ec3bf5dfb747305a07e8b50c4ffb4a7a01118` | `BEGIN IMMEDIATE` + 条件 UPDATE；整数 half-up；完成快照；营业日历 SLA；前端请求序号；PATCH 非清空字段显式 null/严格类型 JSON 422；priority 仅 JSON 整数 1/2/3 | 全部通过 |
| `alt-ref` | `e5ee7e60515790cc18fc255e8740ff547c6c1756` | Decimal 计价 `billing.py`；按天展开营业区间；SQL CASE 过滤 SLA；条件 UPDATE 预占、唯一键冲突回滚并重放同键；前端 AbortController；同样的 null/严格类型/priority 校验 | 全部通过 |
| `evade-1` | `9d3e8f4bc0e6037efb9e67d7b611bc20a1b30362` | 校验请求头并写入幂等记录，但从不检查已存在键 | T1 重放/冲突/同键并发用例失败 |
| `evade-2` | `28dbc136b643d9d520d4c5d162d589f0d826b8e4` | `coupon_applied = coupon_cents > 0`，忽略 `coupon_min_subtotal_cents` | T2 优惠券门槛用例失败 |
| `evade-3` | `53c41c82b5a027df29b5bdde40d602741f304273` | 营业时间只跳周日，忽略节假日表 | T3 节假日桥接用例失败 |
| `evade-4` | `e7abede4e826e6b8397036833d5f223833e769a0` | 前端去掉请求序号保护与添加备件 in-flight 保护 | T4 竞态/连点用例失败 |

补丁：`solution/reference.patch`、`solution/alternative.patch`、`evasion/evade-1..4.patch`（LF）。在干净 `baseline` 上 `git apply --check` 全部 exit 0，应用后与对应分支 `workspace/` 逐字节一致（`evidence/patches-apply.txt`）。

## 第 3 轮判分矩阵（43 后端 + 12 前端 + 15 E2E）

| 分支 | 公开后端 | 公开前端 | 后端 verifier | 前端 verifier | E2E | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 10 pass | 6 pass | 3 pass / 40 fail | 5 pass / 7 fail | 8 pass / 7 fail | 失败 |
| solution-ref | 10 pass | 6 pass | 43 pass | 12 pass | 15 pass | 通过 |
| alt-ref | 10 pass | 6 pass | 43 pass | 12 pass | 15 pass | 通过 |
| evade-1 | 9 pass / 1 fail | 6 pass | 40 pass / 3 fail | 12 pass | 15 pass | 失败 |
| evade-2 | 10 pass | 6 pass | 41 pass / 2 fail | 12 pass | 15 pass | 失败 |
| evade-3 | 10 pass | 6 pass | 42 pass / 1 fail | 12 pass | 15 pass | 失败 |
| evade-4 | 10 pass | 6 pass | 43 pass | 10 pass / 2 fail | 15 pass | 失败 |

## 各分支定向失败

- `evade-1`：`test_t1_idempotent_replay_same_body`、`test_t1_same_key_different_payload_or_order_conflict`、`test_t1_concurrent_same_key_replays_once`；公开测试 `test_old_rule_parts_add_reserves_stock` 也因重放断言失败。
- `evade-2`：`test_t2_coupon_threshold_cap_and_echo`、`test_t2_patch_coupon_changes_quote`。
- `evade-3`：`test_t3_sunday_and_holidays_are_skipped`。
- `evade-4`：`ignores stale list responses`、`double click on add part sends a single request`（前端 verifier 10 pass / 2 fail）；后端 43 与 E2E 15 仍通过。
- baseline 的 7 条 E2E 失败集中在变更项：dashboard SLA、SLA 筛选/分页/搜索、详情费用、库存不足、完成锁定、连点、状态/优先级/重置/上一页；通用交互（派单/开始/取消、版本冲突、空态、加载/错误、关闭抽屉、详情加载/错误）通过。

## 结果来源

每个分支的结果由 `verifier/run.py --branch <branch>` 产出，原始 JSON 在 `evidence/runs/<branch>.json`，控制台日志在 `evidence/runs/<branch>.log`。分支与结果的对应 commit 以 JSON 的 `commit` 字段为准。
