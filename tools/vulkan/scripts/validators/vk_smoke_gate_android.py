# -*- coding: utf-8 -*-
"""
Android 版 Vulkan smoke 门禁。

流程:
  1. (默认) 构建 APK: 在 tests/vulkan-smoke 里 `haxelib run lime build android -arm64-only`
  2. adb install -r <apk>
  3. 清空 logcat,启动 org.openfl.lime.vulkansmoke 主 Activity
  4. 流式读 logcat 直到出现 "[vk] SMOKE SUMMARY"(Android 默认 30s 定时结束,
     超时上限 = 30s + 150s 余量)
  5. 判定: summary 存在 / status=PASS / 无 FAIL 行;问题行以 "!!" 开头,
     进程退出码即结论(0=过,1=不过)。

用法:
  python vk_smoke_gate_android.py            # 构建 + 安装 + 运行
  python vk_smoke_gate_android.py --no-build # 跳过构建(用现有 APK)
"""
import argparse, glob, os, re, subprocess, sys, time

PROJECT_DIR = r"D:\Lime-8.4.0-preview\tests\vulkan-smoke"
PACKAGE = "org.openfl.lime.vulkansmoke"
ADB = r"C:\Users\Administrator\AppData\Local\Android\Sdk\platform-tools\adb.exe"
SUMMARY_TIMEOUT = 180  # 30s smoke + 启动/加载余量


def sh(cmd, cwd=None, check=False):
    print("== " + " ".join(cmd))
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          shell=False, encoding="utf-8", errors="replace")
    if proc.stdout.strip():
        print(proc.stdout.rstrip())
    if proc.stderr.strip():
        print(proc.stderr.rstrip())
    if check and proc.returncode != 0:
        raise SystemExit("!! command failed: " + " ".join(cmd))
    return proc


def find_apk():
    patterns = [
        os.path.join(PROJECT_DIR, "Export", "android", "**", "outputs", "apk", "debug", "*.apk"),
        os.path.join(PROJECT_DIR, "Export", "android", "bin", "**", "*.apk"),
    ]
    found = []
    for pattern in patterns:
        found.extend(glob.glob(pattern, recursive=True))
    if not found:
        raise SystemExit("!! no APK found under Export/android (build first)")
    return max(found, key=os.path.getmtime)


def resolve_activity():
    proc = sh([ADB, "shell", "cmd", "package", "resolve-activity", "--brief", PACKAGE])
    lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if "/" in ln]
    if lines:
        return lines[-1]
    return PACKAGE + "/.MainActivity"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(ADB):
        print("!! adb not found: " + ADB)
        return 1

    devices = sh([ADB, "devices"]).stdout or ""
    if len([ln for ln in devices.splitlines() if "\tdevice" in ln]) == 0:
        print("!! no android device attached (adb devices)")
        return 1

    if not args.no_build:
        sh(["haxelib", "run", "lime", "build", "android", "-arm64-only"],
           cwd=PROJECT_DIR, check=True)

    apk = find_apk()
    print("== apk: " + apk)
    sh([ADB, "install", "-r", apk], check=True)

    activity = resolve_activity()
    sh([ADB, "logcat", "-c"])
    sh([ADB, "shell", "am", "force-stop", PACKAGE])
    sh([ADB, "shell", "am", "start", "-n", activity])

    log_path = os.path.join(os.environ.get("TEMP", "/tmp"), "vk-android-smoke.log")
    lines = []
    summary = None
    deadline = time.time() + SUMMARY_TIMEOUT

    with open(log_path, "w", encoding="utf-8") as handle:
        proc = subprocess.Popen([ADB, "logcat"], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace")
        try:
            while time.time() < deadline:
                line = proc.stdout.readline()
                if not line:
                    time.sleep(0.2)
                    if proc.poll() is not None:
                        break
                    continue
                handle.write(line)
                handle.flush()
                # lime 的 trace 走 hxcpp stdout,logcat 里通常落在 stdout/lime tag 行
                lines.append(line.rstrip())
                if "SMOKE SUMMARY" in line:
                    summary = line.rstrip()
                    break
        finally:
            proc.terminate()
            sh([ADB, "shell", "am", "force-stop", PACKAGE])

    text = "\n".join(lines)
    problems = []

    if summary is None:
        problems.append("SMOKE SUMMARY line missing (run did not finish? log: %s)" % log_path)
        status = None
    else:
        m = re.search(r"status=(\w+)", summary)
        status = m.group(1) if m else None
        if status != "PASS":
            problems.append("summary status=%s (expected PASS)" % status)

    fail_lines = [ln for ln in lines if re.search(r"\[api\] FAIL|\[vk\] FAIL|Vulkan smoke failed", ln)]
    if fail_lines:
        problems.append("%d FAIL line(s), first: %s" % (len(fail_lines), fail_lines[0]))

    print()
    print("== android smoke gate report")
    print("   device activity : " + activity)
    print("   summary         : " + (summary or "MISSING"))
    print("   log             : " + log_path)

    for problem in problems:
        print("!! " + problem)

    verdict = "PASS" if not problems else "FAIL"
    print("GATE: " + verdict)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
