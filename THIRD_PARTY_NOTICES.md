# Third-Party Notices

本包原创内容以 MIT License 发布（见 `LICENSE`）。以下为运行与测试所用第三方依赖的许可证摘要；每个依赖的完整许可证文本随其安装包分发，请以安装目录内的 LICENSE 文件为准。

## Python（关键包）

| 包 | 版本 | 许可证（元数据） |
| --- | --- | --- |
| FastAPI | 0.115.14 | MIT |
| Pydantic | 2.11.7 | MIT |
| SQLAlchemy | 2.0.41 | MIT |
| Alembic | 1.16.5 | MIT |
| Uvicorn | 0.35.0 | BSD-3-Clause |
| Starlette | 0.46.2 | BSD-3-Clause |
| anyio | 4.16.0 | MIT |
| httpx | 0.28.1 | BSD-3-Clause |
| pytest | 8.4.1 | MIT |
| Playwright | 1.51.0 | Apache-2.0 |
| greenlet | 3.5.6 | MIT AND PSF-2.0 |

完整 32 个 Python 发行包（名称、版本、License 字段/分类器、主页、Requires-Python）见 `third_party/python_packages.json`。其中 `fastapi` 等包的 `License` 字段为空，但 `License :: OSI Approved :: MIT License` 分类器已记录在 JSON 中。

## Node.js（关键包）

| 包 | 版本 | 许可证（元数据） |
| --- | --- | --- |
| React / React DOM | 18.3.1 | MIT |
| Vite | 5.4.14 | MIT |
| `@vitejs/plugin-react` | 4.3.4 | MIT |
| TypeScript | 5.7.2 | Apache-2.0 |
| Vitest | 2.1.9 | MIT |
| jsdom | 25.0.1 | MIT |
| `@testing-library/react` | 16.1.0 | MIT |
| `@testing-library/jest-dom` | 6.6.3 | MIT |
| `@testing-library/user-event` | 14.5.2 | MIT |
| esbuild | 0.21.5 | MIT |
| Rollup | 4.71.1 | MIT |

完整清单 `third_party/node_packages.json` 按实际 `workspace/web/node_modules` 递归扫描得到 **186 个已安装 `name@version` 实例**（182 个唯一包名），每个条目含名称、版本、License、仓库、主页与 `installed_path`；4 个多版本实例为 ansi-styles（4.3.0/5.2.0）、dom-accessibility-api（0.5.16/0.6.3）、lru-cache（5.1.1/10.4.3）、rrweb-cssom（0.7.1/0.8.0）。完整顶层依赖锁定在 `workspace/web/package-lock.json`。

## 说明

- 工具链 Microsoft Edge 仅作为 E2E 浏览器运行时使用，未随本包分发。
- `third_party/*.json` 是许可证元数据清单，不改变各依赖的许可证条款。
- 再分发本包或构建产物时，请保留上述依赖各自的 LICENSE/NOTICE 文件。
