#!/usr/bin/env python3
"""核对交付证据：MANIFEST、截图、分支结果矩阵、补丁文件。"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
errors: list[str] = []


def fail(message: str) -> None:
    errors.append(message)
    print("FAIL:", message)


def ok(message: str) -> None:
    print("ok:  ", message)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# 1. MANIFEST.sha256
manifest_path = ROOT / "MANIFEST.sha256"
if not manifest_path.is_file():
    fail("MANIFEST.sha256 missing")
else:
    checked = 0
    bad = 0
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([0-9a-f]{64})  (.+)$", line)
        if not match:
            continue
        expected, rel = match.groups()
        target = ROOT / rel
        checked += 1
        if not target.is_file() or sha256(target) != expected:
            bad += 1
            fail(f"manifest mismatch: {rel}")
    if bad == 0:
        ok(f"MANIFEST {checked} files match")
    else:
        fail(f"MANIFEST {bad}/{checked} mismatches")

# 2. screenshots
manifest = ROOT / "evidence" / "screenshots" / "manifest.json"
if not manifest.is_file():
    fail("screenshots manifest missing")
else:
    data = json.loads(manifest.read_text(encoding="utf-8"))
    shots = data.get("screenshots", [])
    hashes = [item["sha256"] for item in shots]
    if len(shots) != 25:
        fail(f"expected 25 screenshots, got {len(shots)}")
    if len(set(hashes)) != len(hashes):
        fail("screenshot hashes not unique")
    for item in shots:
        path = manifest.parent / item["file"]
        if not path.is_file():
            fail(f"missing screenshot {item['file']}")
            continue
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != item["sha256"]:
            fail(f"screenshot hash mismatch {item['file']}")
        width, height = struct.unpack(">II", raw[16:24])
        if (width, height) != (item["width"], item["height"]):
            fail(f"screenshot dimension mismatch {item['file']}")
    if data.get("page_errors"):
        fail(f"page errors recorded: {data['page_errors']}")
    ok(f"screenshots {len(shots)} files, unique sha256 {len(set(hashes))}")

# 3. branch matrix
expected = {
    "baseline": {
        "pass": False,
        "public_backend": (0, 10, 0),
        "public_frontend": (0, 6, 0),
        "backend_verifier": (1, 3, 40),
        "frontend_verifier": (1, 5, 7),
        "e2e": (1, 8, 7),
    },
    "solution-ref": {
        "pass": True,
        "public_backend": (0, 10, 0),
        "public_frontend": (0, 6, 0),
        "backend_verifier": (0, 43, 0),
        "frontend_verifier": (0, 12, 0),
        "e2e": (0, 15, 0),
    },
    "alt-ref": {
        "pass": True,
        "public_backend": (0, 10, 0),
        "public_frontend": (0, 6, 0),
        "backend_verifier": (0, 43, 0),
        "frontend_verifier": (0, 12, 0),
        "e2e": (0, 15, 0),
    },
    "evade-1": {
        "pass": False,
        "public_backend": (1, 9, 1),
        "backend_verifier": (1, 40, 3),
        "frontend_verifier": (0, 12, 0),
        "e2e": (0, 15, 0),
    },
    "evade-2": {"pass": False, "backend_verifier": (1, 41, 2), "frontend_verifier": (0, 12, 0), "e2e": (0, 15, 0)},
    "evade-3": {"pass": False, "backend_verifier": (1, 42, 1), "frontend_verifier": (0, 12, 0), "e2e": (0, 15, 0)},
    "evade-4": {"pass": False, "backend_verifier": (0, 43, 0), "frontend_verifier": (1, 10, 2), "e2e": (0, 15, 0)},
}
target_failures = {
    "evade-1": {
        "test_t1_idempotent_replay_same_body",
        "test_t1_same_key_different_payload_or_order_conflict",
        "test_t1_concurrent_same_key_replays_once",
    },
    "evade-2": {"test_t2_coupon_threshold_cap_and_echo", "test_t2_patch_coupon_changes_quote"},
    "evade-3": {"test_t3_sunday_and_holidays_are_skipped"},
}


def git_head(branch: str):
    result = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", branch],
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else None


for branch, rules in expected.items():
    path = ROOT / "evidence" / "runs" / f"{branch}.json"
    if not path.is_file():
        fail(f"missing run json {branch}")
        continue
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("pass") is not rules["pass"]:
        fail(f"{branch} pass flag unexpected: {data.get('pass')}")
    head = git_head(branch)
    if head and data.get("commit") != head:
        fail(f"{branch} run commit {data.get('commit')} != git HEAD {head}")
    for check, spec in rules.items():
        if check == "pass":
            continue
        exit_code, passed, failed = spec
        item = data.get("checks", {}).get(check)
        if not item:
            fail(f"{branch} missing check {check}")
            continue
        if item.get("exit_code") != exit_code:
            fail(f"{branch} {check} exit {item.get('exit_code')} != {exit_code}")
        summary = item.get("summary")
        if summary is not None:
            if summary.get("passed") != passed or summary.get("failed") != failed:
                fail(
                    f"{branch} {check} counts {summary.get('passed')}/{summary.get('failed')} "
                    f"!= expected {passed}/{failed}"
                )
    if branch in target_failures:
        names = set()
        for check_name in ("public_backend", "backend_verifier", "frontend_verifier"):
            summary = (data.get("checks", {}).get(check_name) or {}).get("summary") or {}
            names.update(item.split("::")[-1] for item in summary.get("failed_tests", []))
        if not target_failures[branch].issubset(names):
            fail(f"{branch} missing target failures {target_failures[branch] - names}")
    ok(f"run {branch} matches expected matrix")

# 4. patches
for rel in (
    "solution/reference.patch",
    "solution/alternative.patch",
    "evasion/evade-1.patch",
    "evasion/evade-2.patch",
    "evasion/evade-3.patch",
    "evasion/evade-4.patch",
):
    path = ROOT / rel
    if not path.is_file() or path.stat().st_size == 0:
        fail(f"missing/empty patch {rel}")
    elif b"\r\n" in path.read_bytes():
        fail(f"patch contains CRLF {rel}")
ok("patch files present and LF")

# 5. extra evidence
for rel in (
    "evidence/patches-apply.txt",
    "evidence/concurrency-solution-ref.txt",
    "evidence/concurrency-alt-ref.txt",
    "evidence/migration-solution-ref.txt",
    "evidence/migration-alt-ref.txt",
    "evidence/versions.txt",
    "evidence/round2/repro-solution-ref-before.txt",
    "evidence/round2/repro-alt-ref-before.txt",
    "evidence/round2/repro-solution-ref.txt",
    "evidence/round2/repro-alt-ref.txt",
    "evidence/fresh-clone-solution-ref.json",
    "evidence/fresh-clone-solution-ref.log",
    "evidence/solution-ref-raw.txt",
    "evidence/remote-checks.txt",
    "evidence/round3/priority-solution-ref-before.txt",
    "evidence/round3/priority-alt-ref-before.txt",
    "evidence/round3/priority-solution-ref-after.txt",
    "evidence/round3/priority-alt-ref-after.txt",
):
    if not (ROOT / rel).is_file():
        fail(f"missing evidence {rel}")
ok("extra evidence files present")

print()
if errors:
    print(f"FAILED: {len(errors)} problem(s)")
    sys.exit(1)
print("ALL EVIDENCE CHECKS PASSED")
