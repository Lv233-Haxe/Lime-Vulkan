#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Vulkan smoke gate —— 把「Validation Error == 0」变成退出码。

用法：
    # 只解析已有日志（CI / 手动跑过之后）
    python vk_smoke_gate.py --log /tmp/vk.txt

    # 自己跑再判（调用方负责把 INCLUDE / LIB / PATH 设好）
    python vk_smoke_gate.py --run --seconds 60

    # 快速模式（3 秒，检查逻辑用；不要求跑满 20 次 resize）
    python vk_smoke_gate.py --run --quick

判定项（全部必须通过，否则退出码 1）：
    1. 日志里没有 Validation Error（`^Validation Error`）
    2. 没有 FAIL / "Vulkan smoke failed"
    3. `[api] PASS` 不少于 --min-pass（默认 30）
    4. 出现 `PASS render-to-image`（渲染 + 像素回读真的跑过）
    5. 出现 smoke summary 行，且 runtimeProbeFailures=0
    6. 完整跑（seconds >= 30）时 resizes 必须等于 --resizes（默认 20），
       且 recreations >= resizes（每次 resize 都真的重建了 swapchain）

问题行统一以 `!!` 开头（与仓库其它校验脚本一致），只看退出码。
"""

import argparse
import os
import re
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
SMOKE_DIR = os.path.join(REPO_ROOT, "tests", "vulkan-smoke")

RE_VALIDATION = re.compile(r"^Validation Error", re.M)
RE_FAIL = re.compile(r"\bFAIL\b|Vulkan smoke failed")
RE_PASS_COUNT = re.compile(r"\[api\] PASS")
RE_RENDER = re.compile(r"PASS render-to-image")
RE_SUMMARY = re.compile(
    r"\[vk\] smoke summary: seconds=(\d+) frames=(\d+) resizes=(\d+) "
    r"recreations=(\d+) runtimeProbeFailures=(\d+) deviceAlive=(\w+)"
)


def run_smoke(seconds=None, quick=False, log_path=None):
    env = dict(os.environ)
    if quick:
        env["LIME_VK_SMOKE_QUICK"] = "1"
    elif seconds:
        env["LIME_VK_SMOKE_SECONDS"] = str(seconds)

    if not os.path.isdir(SMOKE_DIR):
        print("!! smoke directory not found: %s" % SMOKE_DIR)
        return None

    print("== running: lime test windows (in %s)" % SMOKE_DIR)
    proc = subprocess.run(["lime", "test", "windows"], cwd=SMOKE_DIR, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = proc.stdout.decode("utf-8", "replace")
    if log_path:
        try:
            # NOTE: this is a native-Windows Python, so a Git-Bash path like
            # /tmp/x.txt is not writable - pass a Windows path instead.
            with open(log_path, "w", encoding="utf-8") as handle:
                handle.write(text)
            print("== log written to %s" % log_path)
        except OSError as error:
            print("!! could not write log to %s (%s)" % (log_path, error))
    return text


def check(text, quick, min_pass, expect_resizes):
    problems = []
    lines = text.splitlines()

    validation_errors = len(RE_VALIDATION.findall(text))
    fail_lines = [l for l in lines if RE_FAIL.search(l) and "FAIL" in l]
    pass_count = len(RE_PASS_COUNT.findall(text))
    has_render = bool(RE_RENDER.search(text))
    summary = RE_SUMMARY.search(text)

    print("== smoke gate report")
    print("   validation errors : %d" % validation_errors)
    print("   [api] PASS lines  : %d" % pass_count)
    print("   render-to-image   : %s" % ("PASS found" if has_render else "MISSING"))

    if validation_errors:
        problems.append("%d Validation Error line(s)" % validation_errors)
        print("!! validation errors:")
        for l in lines:
            if RE_VALIDATION.match(l):
                print("     %s" % l[:140])

    if fail_lines:
        problems.append("%d FAIL line(s)" % len(fail_lines))
        for l in fail_lines[:5]:
            print("!! %s" % l.strip()[:140])

    if pass_count < min_pass:
        problems.append("[api] PASS only %d (< %d)" % (pass_count, min_pass))

    if not has_render:
        problems.append("render-to-image PASS line missing")

    if summary is None:
        problems.append("smoke summary line missing (run did not finish?)")
    else:
        seconds, frames, resizes, recreations, probe_failures, alive = summary.groups()
        seconds, frames, resizes = int(seconds), int(frames), int(resizes)
        recreations, probe_failures = int(recreations), int(probe_failures)
        print("   summary           : seconds=%d frames=%d resizes=%d recreations=%d probesFailed=%d alive=%s"
              % (seconds, frames, resizes, recreations, probe_failures, alive))

        if probe_failures != 0 or alive != "true":
            problems.append("runtime device probe failed (runtimeProbeFailures=%d)" % probe_failures)

        if quick or seconds < 30:
            if resizes < 1:
                problems.append("no window resize happened during the stress run")
        else:
            if resizes != expect_resizes:
                problems.append("resizes=%d, expected %d" % (resizes, expect_resizes))
            if recreations < resizes:
                problems.append("recreations=%d < resizes=%d (some resizes did not rebuild the swapchain)"
                                % (recreations, resizes))

    print("")
    if problems:
        for p in problems:
            print("!! %s" % p)
        print("GATE: FAIL")
        return 1

    print("GATE: PASS (0 validation errors, 0 FAIL, %d PASS)" % pass_count)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", help="parse an existing smoke log instead of running")
    ap.add_argument("--run", action="store_true", help="run the smoke first")
    ap.add_argument("--seconds", type=int, default=None, help="LIME_VK_SMOKE_SECONDS for the run")
    ap.add_argument("--quick", action="store_true", help="3s smoke run (relaxed resize expectations)")
    ap.add_argument("--min-pass", type=int, default=30)
    ap.add_argument("--resizes", type=int, default=20)
    ap.add_argument("--save-log", help="when running, also write the output here")
    args = ap.parse_args()

    if args.log:
        text = open(args.log, encoding="utf-8", errors="replace").read()
    elif args.run:
        text = run_smoke(args.seconds, args.quick, args.save_log)
        if text is None:
            return 1
    else:
        ap.error("pass --log <file> or --run")

    return check(text, args.quick, args.min_pass, args.resizes)


if __name__ == "__main__":
    sys.exit(main())
