# third_party 清单

由执行方在本机已安装环境生成的许可证元数据清单（2026-12-29）：

| 文件 | 内容 | 数量 |
| --- | --- | --- |
| `python_packages.json` | 后端 venv 中全部 Python 发行包的 name/version/license/license_classifiers/home_page/requires_python | 32 |
| `node_packages.json` | 递归扫描 `workspace/web/node_modules` 全部 `package.json`，去重后的 name/version/license/repository/homepage/installed_path | 186 个 name@version 实例（182 个唯一包名；4 个多版本） |

生成方式：Python `importlib.metadata.distributions()`；Node 递归读取各 `package.json` 并以 `name@version` 去重。
多版本实例：`ansi-styles` 4.3.0/5.2.0、`dom-accessibility-api` 0.5.16/0.6.3、`lru-cache` 5.1.1/10.4.3、`rrweb-cssom` 0.7.1/0.8.0。
后端直接依赖见 `workspace/backend/requirements.txt` 与 `requirements-dev.txt`，前端顶层依赖与锁定版本见 `workspace/web/package.json` 与 `package-lock.json`。
