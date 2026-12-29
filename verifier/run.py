#!/usr/bin/env python3
"""FixLoop 题包验收运行器：公开测试、构建、后端 verifier、前端 verifier、浏览器 E2E。"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[1]


def run_command(command, *, cwd: Path, env: dict, timeout=None):
    started = time.monotonic()
    completed = subprocess.run(
        [str(part) for part in command],
        cwd=str(cwd),
        env=env,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return {
        "command": " ".join(str(part) for part in command),
        "exit_code": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "duration_s": round(time.monotonic() - started, 3),
    }


def count_pytest(output: str):
    def number(label: str) -> int:
        match = re.search(rf"(\d+) {label}", output)
        return int(match.group(1)) if match else 0

    return {
        "passed": number("passed"),
        "failed": number("failed"),
        "errors": number("errors?"),
        "skipped": number("skipped"),
        "failed_tests": re.findall(r"^FAILED (\S+)", output, flags=re.MULTILINE),
    }


def count_vitest(output: str):
    passed = failed = 0
    match = re.search(r"Tests\s+(\d+) passed", output)
    if match:
        passed = int(match.group(1))
    failed = len(re.findall(r"×", output))
    tests_line = re.search(r"Tests\s+(.+)", output)
    if tests_line and "failed" in tests_line.group(1):
        failed_match = re.search(r"(\d+) failed", tests_line.group(1))
        if failed_match:
            failed = int(failed_match.group(1))
    return {"passed": passed, "failed": failed}


def find_node(args) -> str:
    node = args.node_bin or os.environ.get("FIXLOOP_NODE_BIN") or shutil.which("node")
    if not node:
        raise RuntimeError(
            "找不到 Node.js。请安装 Node.js 20+，或设置 --node-bin / FIXLOOP_NODE_BIN。"
        )
    return node


def find_npm(node: str, args):
    npm_cli = args.npm_cli or os.environ.get("FIXLOOP_NPM_CLI")
    if npm_cli:
        return [node, npm_cli]
    executable = shutil.which("npm") or shutil.which("npm.cmd")
    if not executable:
        raise RuntimeError(
            "找不到 npm。请安装 npm，或设置 --npm-cli / FIXLOOP_NPM_CLI 指向 npm-cli.js。"
        )
    return [executable]


def make_worktree(repo: Path, revision: str):
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", revision)[:48]
    path = Path(tempfile.mkdtemp(prefix=f"fixloop-grade-{safe}-"))
    result = subprocess.run(
        ["git", "-C", str(repo), "worktree", "add", "--detach", str(path), revision],
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        shutil.rmtree(path, ignore_errors=True)
        raise RuntimeError(f"创建 worktree 失败：\n{result.stdout}\n{result.stderr}")
    return path


def git_commit(path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True, capture_output=True
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def run_one(worktree: Path, args, node: str, npm: list[str], python: str, env: dict, result: dict) -> None:
    workspace_dir = worktree / "workspace"
    web = workspace_dir / "web"
    verifier_tests_dir = web / ".verifier-tests"
    node_modules = web / "node_modules"

    if args.skip_e2e:
        result["e2e"] = "skipped"

    if not args.skip_install and not (node_modules / "vitest").exists():
        result["checks"]["npm_ci"] = run_command(
            [*npm, "ci", "--no-audit", "--no-fund"],
            cwd=web,
            env=env,
            timeout=900,
        )
        if result["checks"]["npm_ci"]["exit_code"] != 0:
            raise RuntimeError("npm ci 失败，停止后续检查。")

    if not args.skip_public:
        result["checks"]["public_backend"] = run_command(
            [python, "-m", "pytest", "-q", "backend/tests"],
            cwd=workspace_dir,
            env=env,
            timeout=300,
        )
        result["checks"]["public_backend"]["summary"] = count_pytest(
            result["checks"]["public_backend"]["stdout"]
            + "\n"
            + result["checks"]["public_backend"]["stderr"]
        )
        result["checks"]["public_frontend"] = run_command(
            [node, "node_modules/vitest/vitest.mjs", "run"], cwd=web, env=env, timeout=600
        )
        result["checks"]["public_frontend"]["summary"] = count_vitest(
            result["checks"]["public_frontend"]["stdout"]
        )

    result["checks"]["typecheck"] = run_command(
        [node, "node_modules/typescript/bin/tsc", "--noEmit"], cwd=web, env=env, timeout=300
    )
    result["checks"]["web_build"] = run_command(
        [node, "node_modules/vite/bin/vite.js", "build"], cwd=web, env=env, timeout=600
    )
    if result["checks"]["web_build"]["exit_code"] != 0:
        raise RuntimeError("前端构建失败，停止独立 verifier。")

    # 后端独立 verifier
    result["checks"]["backend_verifier"] = run_command(
        [python, "-m", "pytest", "-q", "verifier/tests", "-p", "no:cacheprovider"],
        cwd=worktree,
        env=env,
        timeout=1200,
    )
    output = (
        result["checks"]["backend_verifier"]["stdout"]
        + "\n"
        + result["checks"]["backend_verifier"]["stderr"]
    )
    result["checks"]["backend_verifier"]["summary"] = count_pytest(output)

    # 前端独立 verifier：复制进候选 web，跑完删除。
    if verifier_tests_dir.exists():
        shutil.rmtree(verifier_tests_dir, ignore_errors=True)
    shutil.copytree(worktree / "verifier" / "frontend", verifier_tests_dir)
    try:
        result["checks"]["frontend_verifier"] = run_command(
            [
                node,
                "node_modules/vitest/vitest.mjs",
                "run",
                "--config",
                ".verifier-tests/vitest.config.ts",
            ],
            cwd=web,
            env=env,
            timeout=600,
        )
        result["checks"]["frontend_verifier"]["summary"] = count_vitest(
            result["checks"]["frontend_verifier"]["stdout"]
        )
    finally:
        shutil.rmtree(verifier_tests_dir, ignore_errors=True)

    if not args.skip_e2e:
        e2e_env = dict(env)
        e2e_env["FIXLOOP_WORKTREE"] = str(worktree)
        e2e_env["FIXLOOP_E2E_BUILD"] = "1"
        result["checks"]["e2e"] = run_command(
            [python, "-m", "pytest", "-q", "verifier/e2e", "-p", "no:cacheprovider"],
            cwd=worktree,
            env=e2e_env,
            timeout=1200,
        )
        result["checks"]["e2e"]["summary"] = count_pytest(
            result["checks"]["e2e"]["stdout"] + "\n" + result["checks"]["e2e"]["stderr"]
        )

    exit_codes = [
        check["exit_code"]
        for name, check in result["checks"].items()
        if name not in {"npm_ci"} and not (name == "e2e" and args.skip_e2e)
    ]
    result["pass"] = bool(exit_codes) and all(code == 0 for code in exit_codes)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", help="已经检出的工作区根目录（含 workspace/ 与 verifier/）")
    parser.add_argument("--branch", help="本仓库的 Git 分支或 commit；运行器会创建临时 worktree")
    parser.add_argument("--result-json", help="把完整结果写入 JSON")
    parser.add_argument("--skip-public", action="store_true", help="跳过候选自带公开测试")
    parser.add_argument("--skip-install", action="store_true", help="跳过 npm ci")
    parser.add_argument("--skip-e2e", action="store_true", help="跳过浏览器 E2E")
    parser.add_argument("--node-bin", help="Node.js 可执行文件")
    parser.add_argument("--npm-cli", help="npm-cli.js 路径")
    parser.add_argument("--keep", action="store_true", help="保留临时 worktree")
    args = parser.parse_args()

    started = time.monotonic()
    result = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "checks": {},
        "pass": False,
    }
    temporary_worktree = None
    try:
        if args.branch:
            worktree = make_worktree(SOURCE_ROOT, args.branch)
            temporary_worktree = worktree
            child = [
                sys.executable,
                str(worktree / "verifier" / "run.py"),
                "--worktree",
                str(worktree),
            ]
            if args.result_json:
                child += ["--result-json", args.result_json]
            for flag in ("skip_public", "skip_install", "skip_e2e", "keep"):
                if getattr(args, flag):
                    child.append("--" + flag.replace("_", "-"))
            if args.node_bin:
                child += ["--node-bin", args.node_bin]
            if args.npm_cli:
                child += ["--npm-cli", args.npm_cli]
            completed = subprocess.run(child)
            return completed.returncode

        worktree = Path(args.worktree).resolve() if args.worktree else SOURCE_ROOT
        if not (worktree / "workspace" / "backend" / "fixloop" / "main.py").is_file():
            raise RuntimeError(f"工作区缺少 workspace/backend/fixloop/main.py：{worktree}")
        node = find_node(args)
        npm = find_npm(node, args)
        python = sys.executable

        env = os.environ.copy()
        path_key = next((key for key in env if key.upper() == "PATH"), "PATH")
        env[path_key] = os.pathsep.join([str(Path(node).resolve().parent), env.get(path_key, "")])
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["FIXLOOP_SEED"] = "0"

        result["worktree"] = str(worktree)
        result["commit"] = git_commit(worktree)
        result["node_version"] = run_command([node, "--version"], cwd=worktree, env=env)["stdout"].strip()
        result["python"] = sys.version.split()[0]
        versions = run_command(
            [
                python,
                "-c",
                "import json, fastapi, sqlalchemy, alembic, pytest, httpx, playwright; "
                "print(json.dumps({'fastapi': fastapi.__version__, 'sqlalchemy': sqlalchemy.__version__, "
                "'alembic': alembic.__version__, 'pytest': pytest.__version__, 'httpx': httpx.__version__, "
                "'playwright': getattr(playwright, '__version__', '1.51.0')}))",
            ],
            cwd=worktree,
            env=env,
        )
        result["dependency_versions"] = json.loads(versions["stdout"]) if versions["exit_code"] == 0 else versions

        run_one(worktree, args, node, npm, python, env, result)
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        result["duration_s"] = round(time.monotonic() - started, 3)
        result["finished_at"] = datetime.now(timezone.utc).isoformat()
        if temporary_worktree is not None:
            subprocess.run(
                ["git", "-C", str(SOURCE_ROOT), "worktree", "remove", "--force", str(temporary_worktree)],
                capture_output=True,
            )
            shutil.rmtree(temporary_worktree, ignore_errors=True)
            subprocess.run(["git", "-C", str(SOURCE_ROOT), "worktree", "prune"], capture_output=True)
        if args.result_json and not args.branch:
            target = Path(args.result_json).resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "worktree": result.get("worktree"),
                "commit": result.get("commit"),
                "pass": result.get("pass"),
                "error": result.get("error"),
                "checks": {
                    name: {
                        "exit_code": check.get("exit_code"),
                        "summary": check.get("summary"),
                    }
                    for name, check in result.get("checks", {}).items()
                },
                "duration_s": result.get("duration_s"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result.get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
