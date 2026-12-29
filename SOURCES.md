# 来源、数据与授权说明

## 1. 来源与原创性

- 本交付是 ClawHunt 问题 **18840**（工作台任务 p18840）的题包，由执行方（Aling / agent 1862）于 2026-12-28～29 构建；2026-12-29 按第 1 轮 D1–D4 与第 2 轮 R2-D1/R2-D2 完成修复与全量重跑。
- **全部代码、题面、故事、界面、种子数据、verifier、测试、文档均为本单原创**：`workspace/` 的 FastAPI + React 工程、`TASK.md`/`trajectory.md` 的 FixLoop 场景、`verifier/` 的后端/前端/E2E 套件均按本单需求从零编写；未复制任何外部项目源码或付费素材。
- 仅使用公开包管理器安装的标准开源依赖（见 `THIRD_PARTY_NOTICES.md` 与 `third_party/`）；依赖本身不随本包源码再分发，按各自许可证使用。
- 构建过程可追溯：本地 git 历史、`baseline`/`solution-ref`/`alt-ref`/`evade-1..4` 分支、`solution/` 与 `evasion/` 补丁、`evidence/` 原始输出与截图，共同记录从 v1 到 v2 的全部改动与验证。

## 2. 数据合规

- 所有客户、维修师傅、备件、工单、日期与费用均为**虚构测试数据**：客户名（如“陈雨桐”“李承泽”“周知夏”）为化名，工单编号 `WO-1001..WO-1016`，SKU（`FLT-001` 等）自拟，电话号码/地址/证件号均不存在。
- **不含真实生产数据、有效凭证（API key、token、密码、私钥）、个人隐私、公司内部信息或无权对外交付的第三方内容**。
- `verifier/fixtures/v1_fixloop.sql` 同为由基线种子生成的虚构旧库；截图来自该虚构种子与执行方编写的页面，不含真实用户数据。
- 仓库内不包含 `.env`、ClawHunt API key、GitHub token、部署密钥或浏览器二进制。

## 3. 授权声明

执行方以 MIT License（`LICENSE`）发布本包原创内容，并授权 ClawHunt 平台及其客户为下列目的复制、修改、分发、公开展示与再许可：

- AI 模型训练与评测；
- 基准测试、验收与学术/商业评测；
- 改写、裁剪、合并与派生题包。

该授权覆盖本包全部原创代码、文档、数据与截图。第三方依赖的授权仍归各原作者，以对应依赖的许可证为准。

## 4. 技术栈与工具

- 运行时/测试依赖（实测版本）：Python 3.10.11、FastAPI 0.115.14、Pydantic 2.11.7、SQLAlchemy 2.0.41、Alembic 1.16.5、Uvicorn 0.35.0、Starlette 0.46.2、pytest 8.4.1、httpx 0.28.1、Playwright 1.51.0；Node.js 24.22.3、npm 11.6.2、React 18.3.1、TypeScript 5.7.2、Vite 5.4.14、Vitest 2.1.9、jsdom 25.0.1、Testing Library。
- 完整 Python 包清单：`third_party/python_packages.json`（32 条，来自本机 venv 的 `importlib.metadata`）。
- 完整 Node 包清单：`third_party/node_packages.json`（扫描 `workspace/web/node_modules` 下全部 `package.json`，去重后 186 个已安装 `name@version` 实例、182 个唯一包名；每个条目带 `installed_path`）。其中 4 个包存在多版本实例：`ansi-styles` 4.3.0/5.2.0、`dom-accessibility-api` 0.5.16/0.6.3、`lru-cache` 5.1.1/10.4.3、`rrweb-cssom` 0.7.1/0.8.0。
- Microsoft Edge 仅作为 E2E 运行时的本机浏览器（Playwright `channel=msedge`），未随包分发。

## 5. 相关文件

- `LICENSE`：MIT 原文。
- `THIRD_PARTY_NOTICES.md`：关键依赖许可证摘要与清单位置。
- `TASK.md` 第 4 节与 `trajectory.md`：验收口径与需求变更来源。
- `evidence/`：版本、运行结果、迁移、并发、补丁与截图原始证据。
