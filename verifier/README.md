# 独立 verifier 使用说明

## 前置

- Python 3.10+，安装 `verifier/requirements.txt`（与 `workspace/backend/requirements-dev.txt` 同版本）。
- Node.js 20+ 与 npm；Microsoft Edge（仅 E2E 需要，Playwright `channel=msedge`）。
- 后端不需要外部数据库：全部用临时 SQLite 文件。

## 一条命令

在仓库根目录执行：

```text
python -m pip install -r verifier/requirements.txt
python verifier/run.py --worktree .
```

运行器会依次执行：`npm ci`（缺 `workspace/web/node_modules` 时）→ 公开后端测试（`workspace/backend/tests`，10 条）→ 公开前端测试（`workspace/web`，6 条）→ `tsc --noEmit` → `vite build` → 后端 verifier（`verifier/tests`，43 条）→ 前端 verifier（`verifier/frontend`，12 条）→ 浏览器 E2E（`verifier/e2e`，15 条），并输出每步 exit code 与摘要。

```text
# Node/npm 不在 PATH 时（本机证据即如此运行）
python verifier/run.py --worktree . --node-bin D:\...\node.exe --npm-cli D:\...\npm-cli.js
# 只跑某个分支（自动创建并清理临时 worktree）
python verifier/run.py --branch solution-ref
# 可选开关
--skip-public  --skip-install  --skip-e2e  --result-json <path>  --keep
```

## 只跑某一部分

```text
python -m pytest verifier/tests -q -p no:cacheprovider      # 后端 43 条
python verifier/capture_screenshots.py --worktree . --output evidence/screenshots
```

前端 Verifier 需要在候选 `workspace/web` 下存在 `node_modules`，由运行器把 `verifier/frontend/` 复制为 `workspace/web/.verifier-tests/` 后以独立配置执行，结束即删除。

## 目录

```text
verifier/
  run.py                    统一运行器（公开测试、构建、后端/前端 verifier、E2E、结果 JSON）
  support.py                启动候选 create_app、直连 SQLite 的公共工具
  conftest.py               后端 verifier fixtures（临时库、固定时钟、seed）
  tests/                    后端 pytest 43 条（T1/T2/T3/T5 + T5 显式 null/类型校验）
  fixtures/v1_fixloop.sql   v1 旧库夹具（alembic_version=0001_fixloop_v1）
  frontend/                 Vitest 12 条（list 6 + drawer 6）与 fetch 桩
  e2e/                      Playwright 15 条（真实 uvicorn + 构建产物 + Edge）
  capture_screenshots.py    重出 25 张 1440×900 证据截图与 manifest.json
  validate_evidence.py      校验 MANIFEST、截图、各分支结果与补丁
```

## 结果口径

- 后端 verifier 首条需要候选实现 `create_app` 与题面固定的表/列名；不导入候选内部业务函数。
- 前端 verifier 只依赖 `web/src/App.tsx` 默认导出与 `TASK.md §T4-1` 的 `data-testid`；fetch 桩支持 AbortSignal。
- E2E 每个用例起独立 SQLite 与 uvicorn，固定 `FIXLOOP_NOW=2026-12-21T06:00:00Z`。
- 判分不是「测试全绿即完成」：AC4 还要求基线、四个规避实现失败与两套正确实现通过，见 `evidence/runs/`。
