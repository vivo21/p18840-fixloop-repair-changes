# p18840 · FixLoop 家电上门维修工单台 ·「FastAPI + React · 需求变更」困难题包

> ClawHunt 问题 18840（工作台任务 p18840）交付物。**状态：第 1 轮独立审查 D1–D4 已修复，自查已重跑，冻结待第 2 轮独立审查；未向平台提交 solution。**
> 公开仓库的审查分支为 `review-p18840`（与本地 `main` 同一受审 commit，见任务交接文件 `delivery.json` 的 `commit_sha`）；交付仓库的 `main` 分支在冻结期间未推送。
> 实现分支：`baseline`、`solution-ref`、`alt-ref`、`evade-1..4`（均为可检出的公开审查分支）。

## 一、这是什么

一道面向 AI 编程 Agent 的完整「需求变更」基准题（benchmark task）：

- **任务说明**：`TASK.md`（T1 备件预占/幂等/并发与同键并发重试、T2 工时计价/会员/优惠券/快照/显式 null 拒绝、T3 营业时间 SLA、T4 前端契约、T5 兼容迁移与 JSON 422）。
- **需求变更轨迹**：`trajectory.md`（四轮客户反馈合并为最终口径）。
- **初始 workspace**：`workspace/`（即 `baseline` 分支）——可运行的 FixLoop v1：FastAPI 0.115.14 + SQLAlchemy 2.0.41 + Alembic 1.16.5 + SQLite，React 18.3.1 + TypeScript 5.7.2 + Vite 5.4.14 + Vitest 2.1.9。含 v1 迁移 `0001_fixloop_v1`、固定虚构种子、公开后端测试 10 条与前端测试 6 条。
- **参考解**：`solution-ref` 分支（`solution/reference.patch`）——SQLite `BEGIN IMMEDIATE` 事务内预占与幂等、持久化幂等键、整数 half-up 计价、完成快照、营业日历 SLA、请求序号竞态保护；PATCH 非清空字段显式 null / 错误类型一律 JSON 422。
- **另一套正确实现**：`alt-ref` 分支（`solution/alternative.patch`）——Decimal 计价、按天展开营业区间、SQL CASE 过滤 SLA 状态、条件 UPDATE 预占、唯一冲突后回滚并重放同键并发请求、`AbortController` 前端竞态保护；模块名与代码路径均不同。
- **不完整/规避实现**：`evade-1..4` 分支（`evasion/evade-*.patch`），各自保留一个典型缺陷，用于证明 AC4。
- **独立 verifier**：`verifier/`（不在初始 workspace 内）。**42 条后端 pytest + 12 条前端 Vitest + 15 条真实浏览器 E2E**，加候选公开测试与构建检查。

## 二、分支与提交（第 2 轮修复后）

| 分支 | 角色 | 完整 commit |
| --- | --- | --- |
| `baseline` | 初始 workspace + verifier + 题面 | `d0bc545c3737cfbe47d5d3ff8fc2bbd495e74302` |
| `solution-ref` | 参考实现（T1–T5，含 D2 修复） | `543a2695b7ae1f40850e8d5bb9aa2bba3bab4f28` |
| `alt-ref` | 另一套正确实现（含 D1/D2 修复） | `a84ac882ede33582ae1189b694eab919bc365c23` |
| `evade-1` | 接受幂等键但从不重放/冲突 | `2538f7bd99fdf4320361dc146fde39ec983a0a26` |
| `evade-2` | 优惠券忽略使用门槛 | `474492f84e0109e336c35e413359f69c6198229c` |
| `evade-3` | SLA 只跳周日、忽略节假日 | `b10a4a06971204c1f1b12c4656fd2311c06ef041` |
| `evade-4` | 前端不丢弃旧响应、无连点保护 | `5d723a3f50a9dc3032deda02f5e8c38839b153f6` |

所有实现分支都以 `baseline` 为父提交，仅修改 `workspace/`；7 个分支 `verifier/` 树哈希一致（`6a7368fdc3b31882fdf3e0f1faacf62a93ec01a1`）。补丁为 LF 文本，已在干净基线上验证 `git apply --check` 通过且应用后与对应分支逐字节一致（`evidence/patches-apply.txt`）。

## 三、验证结果（本机实测，第 2 轮）

环境：Windows、Python 3.10.11、Node.js 24.22.3、npm 11.6.2、Microsoft Edge（Chromium，Playwright 1.51.0 channel=msedge）；Python 关键版本见 `evidence/versions.txt`。每个分支都由 `verifier/run.py --branch <branch>` 在全新临时 worktree 中执行 `npm ci` → 公开后端测试 → 公开前端测试 → `tsc --noEmit` → `vite build` → 后端 verifier → 前端 verifier → 浏览器 E2E。

| 分支 | 公开后端 | 公开前端 | 构建 | 后端 verifier | 前端 verifier | 浏览器 E2E | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | 10/10 | 6/6 | 通过 | 3 通过 / **39 失败** | 5 通过 / **7 失败** | 8 通过 / **7 失败** | 基线应失败 |
| `solution-ref` | 10/10 | 6/6 | 通过 | **42/42** | **12/12** | **15/15** | 通过 |
| `alt-ref` | 10/10 | 6/6 | 通过 | **42/42** | **12/12** | **15/15** | 通过 |
| `evade-1` | 9/10（1 失败） | 6/6 | 通过 | 39/42（挂 3） | 12/12 | 15/15 | 拦截 T1 幂等/同键并发 |
| `evade-2` | 10/10 | 6/6 | 通过 | 40/42（挂 2） | 12/12 | 15/15 | 拦截 T2 优惠券门槛 |
| `evade-3` | 10/10 | 6/6 | 通过 | 41/42（挂 1） | 12/12 | 15/15 | 拦截 T3 节假日 |
| `evade-4` | 10/10 | 6/6 | 通过 | 42/42 | 10/12（挂 2） | 15/15 | 拦截 T4 竞态/连点 |

原始输出全文在 `evidence/runs/<branch>.json`（结构化，含每条命令 stdout/stderr/exit code）与 `evidence/runs/<branch>.log`（运行器控制台输出）。定向失败测试名见 `EVIDENCE.md`。

### 第 1 轮缺陷修复要点（详见 `EVIDENCE.md §5`）

- **D1**：`alt-ref` 并发同键重试改为“唯一冲突后回滚并按已存记录重放/冲突”；verifier 新增 5 线程同键同负载并发用例。修复前 `[500,500,201,500,500]`，修复后两套正确实现均 `[201,201,201,201,201]`、响应等价、只预占一次、`idempotency_keys` 1 行。
- **D2**：`solution-ref` 与 `alt-ref` 的 PATCH 对 `title/priority/labor_minutes/status/coupon_cents/coupon_min_subtotal_cents` 显式 null 返回 JSON 422 且无版本/数据库副作用；严格类型拒绝字符串数字与小数；保留 `technician_id/scheduled_at` 清空语义。verifier 新增 5 条校验用例（null、类型、越界、清空语义、创建端）。
- **D3**：截图由 8 张扩展到 **25 张**，覆盖主视图、SLA/状态/优先级筛选、重置聚焦、上一页/下一页、空/加载/错误、详情打开/关闭、添加成功/库存不足/幂等失效/未知错误、派单/开始/完成/取消成功与结束态、version_conflict 中文错误、详情加载/错误、连点单次预占；E2E 由 6 条扩展到 **15 条**，新增派单/开始/取消、版本冲突、筛选/重置/上一页、空态、列表 loading/error、详情 loading/error、关闭抽屉；前端 verifier 新增 loading/empty/error 与幂等/关单/未知错误文案用例。截图前统一等待动画稳定并断言无残留 toast（成功 toast 的截图显式声明）。
- **D4**：Node 许可清单按实际安装的 **186 个 name@version 实例**重建（182 个唯一包名）；明确列出 4 个多版本实例：ansi-styles 4.3.0/5.2.0、dom-accessibility-api 0.5.16/0.6.3、lru-cache 5.1.1/10.4.3、rrweb-cssom 0.7.1/0.8.0。

### 额外验证（第 2 轮重跑）

- **基线反向验证（§4.4）**：v1 基线上后端 verifier 39 条失败、前端 verifier 7 条失败、E2E 7 条失败；公开测试 10+6 仍通过、构建 exit 0。基线通过的 3 条后端用例是既有 seed-only-empty 约束、version-null 校验与可清空字段语义（不涉及新增的 D2 严格类型/非空要求）。
- **并发稳定性**：`solution-ref` 与 `alt-ref` 各重复 5 次，同时运行“不同键并发预占”与“同键同负载并发重试”，每次 2 条全过；同键并发稳定为 5 个 201、响应等价、`reserved_qty=2`、`idempotency_keys` 1 行。原始输出 `evidence/concurrency-solution-ref.txt`、`evidence/concurrency-alt-ref.txt`。
- **D1/D2 复现**：修复前/后独立复现脚本输出在 `evidence/round2/repro-*.txt`；修复前 alt-ref 同键并发有 500、solution-ref/alt-ref 的 null PATCH 出现 500 或 200 递增版本；修复后均为 201/201/201/201/201 或 JSON 422（版本不变）。
- **迁移夹具**：`verifier/fixtures/v1_fixloop.sql` 执行 `alembic upgrade head` 后旧数据逐列不变、新列/回填/节假日正确，重复升级幂等；`evidence/migration-solution-ref.txt`、`evidence/migration-alt-ref.txt` 均 7 passed。
- **浏览器证据**：`evidence/screenshots/` **25 张** 1440×900 真实 Edge 截图，每张带 DOM 断言与 sha256，25 个哈希互不相同（`manifest.json`）；6 张受控网络状态（加载/错误/幂等/未知错误/详情加载/详情错误）在 manifest 的 `controlled_network_states` 中标注。
- **补丁**：6 个补丁均在干净基线上 `git apply --check` 通过并逐字节还原对应分支（`evidence/patches-apply.txt`）。

## 四、如何复现

前置：Python 3.10+、Node.js 20+ 与 npm、Microsoft Edge（E2E 用）。

```text
python -m pip install -r verifier/requirements.txt
python verifier/run.py --worktree .
```

- 若 Node/npm 不在 PATH：`python verifier/run.py --worktree . --node-bin <node.exe> --npm-cli <npm-cli.js>`。
- `--skip-install` 跳过 `npm ci`（已有 `workspace/web/node_modules` 时）；`--skip-public` 只跑独立 verifier；`--skip-e2e` 跳过浏览器；`--result-json <path>` 保存完整输出。
- 任意分支：`python verifier/run.py --branch solution-ref`（自动创建临时 worktree、安装前端依赖、清理）。
- 只跑后端 verifier：在仓库根执行 `python -m pytest verifier/tests -q -p no:cacheprovider`（42 条）。
- 只重出截图：在仓库根执行 `python verifier/capture_screenshots.py --worktree . --output evidence/screenshots`（需先构建 `workspace/web/dist`）。
- 校验证据与清单：`python verifier/validate_evidence.py`。

候选 Agent 的做题起点是 `workspace/` 目录（不包含 `verifier/`、`solution/`、`evasion/`）；题面为 `TASK.md`。

## 五、目录

```text
TASK.md                 候选 Agent 看到的任务说明（T1–T5 + 判分方式）
trajectory.md           四轮客户反馈与变更单轨迹
README.md               本文件
EVIDENCE.md             命令、原始输出来源、版本、SHA、反向验证与第 2 轮修复证据
SELF-CHECK.md           执行方八道闸门自查（含原始输出附录）
SOURCES.md              来源、数据虚构声明与授权
LICENSE                 MIT（本包原创代码）
THIRD_PARTY_NOTICES.md  第三方依赖许可说明
third_party/            Python/Node 已安装包清单（实测元数据）
docs/                   分支、verifier 设计、AC 映射
workspace/              初始 workspace（v1 baseline）
verifier/               独立 verifier（后端/前端/E2E/运行器/夹具/截图脚本）
solution/               参考解与替代实现补丁
evasion/                四个规避实现补丁
evidence/               runs、截图、迁移/并发/补丁验证、版本、第 2 轮复现
MANIFEST.sha256         本提交全部文件（除自身）的 SHA-256
```

## 六、已知范围与取舍

- 题面是「单轮合并后的最终口径」+ `trajectory.md` 展示多轮变更背景；最终验收只以 `TASK.md` 为准。
- 运行环境固定 SQLite（无外部服务），便于独立启动；并发不变量用 SQLite 写事务与条件更新验证，不涉及 PostgreSQL。
- SLA 的本地时区固定为 UTC+8（无夏令时），节假日表由迁移固定写入 2026 国庆与 2027 元旦；题面已给出边界示例与具体日期。
- 初始 `workspace/README.md` 描述的是 v1 基线；变更后的行为以 `TASK.md` 为准。`solution-ref`/`alt-ref` 只改业务代码、迁移与测试，没有改写 v1 README。
- 前端 verifier 用 jsdom + `global.fetch` 桩（支持 AbortSignal）；E2E 用真实构建产物与真实 uvicorn，受控网络状态用 Playwright 路由挂起/返回错误实现并在 manifest 标注。
- 公开测试中 2 条名称含 `old_rule` 的用例绑定 v1 规则，在两个正确实现中已按变更更新；其余回归用例保持不变。
- 未运行代码覆盖率工具；判分以 verifier 行为断言为准。

## 七、来源与授权

本包全部代码、故事、虚构数据、界面、题面与 verifier 为本单原创，以 MIT License 发布；未使用真实生产数据、有效凭证或第三方专有素材。依赖及其许可证见 `SOURCES.md`、`THIRD_PARTY_NOTICES.md` 与 `third_party/`。授权覆盖 AI 模型训练与评测并允许改写加工。
