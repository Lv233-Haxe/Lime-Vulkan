# -*- coding: utf-8 -*-
"""
扫描 OpenFL/Flixel 源码引用的 lime 符号，检查本仓库 lime 是否全部提供。
只读扫描，不做任何修改。
"""
import os, re, sys, json, io

LIME_SRC = r"D:\Lime-8.4.0-preview\src"
BASE_LIME = r"D:\Psych-Online-CNVE-NEO\.haxelib\lime\8,4,0\src"
CONSUMERS = {
    "openfl-9.6.0-dev": r"D:\Psych-Online-CNVE-NEO\.haxelib\openfl\9,6,0-dev\src",
    "flixel-6.2.0":     r"D:\Psych-Online-CNVE-NEO\.haxelib\flixel\6,2,0\flixel",
}

# ---------- 1. 建立 lime 类索引 ----------
def index_lime(root):
    classes = set()
    files = {}
    for dirpath, _dirs, files_ in os.walk(root):
        for f in files_:
            if not f.endswith(".hx"):
                continue
            full = os.path.join(dirpath, f)
            rel = os.path.relpath(full, root).replace("\\", "/")
            key = rel[:-3]           # lime/graphics/Image
            cls = key.replace("/", ".")
            classes.add(cls)
            files[cls] = full
    return classes, files

local_classes, local_files = index_lime(LIME_SRC)
base_classes, _ = index_lime(BASE_LIME)

IMPORT_RE = re.compile(r"^\s*import\s+([A-Za-z_][\w.]*)\s*;", re.M)
FQ_RE     = re.compile(r"\blime((?:\.[A-Za-z_]\w*)+)")

report = {}
for name, root in CONSUMERS.items():
    refs = {}          # 符号 -> 出现文件数
    ver_gates = {}     # 版本条件 -> 计数
    for dirpath, _d, fl in os.walk(root):
        for f in fl:
            if not f.endswith(".hx"):
                continue
            full = os.path.join(dirpath, f)
            try:
                src = io.open(full, encoding="utf-8", errors="replace").read()
            except Exception:
                continue
            for sym in IMPORT_RE.findall(src):
                if sym.startswith("lime.") or sym == "lime":
                    refs[sym] = refs.get(sym, 0) + 1
            for tail in FQ_RE.findall(src):
                sym = "lime" + tail
                refs[sym] = refs.get(sym, 0) + 1
            for vmethod in ["lime >=", "lime <", "lime =="]:
                for m in re.finditer(re.escape(vmethod) + r'\s*"?([0-9][\w.\-]*)"?', src):
                    gate = vmethod + ' "' + m.group(1) + '"'
                    ver_gates[gate] = ver_gates.get(gate, 0) + 1

    missing_local, missing_base, ok = [], [], []
    for sym in sorted(refs):
        # 可能是类路径，也可能是包/子成员；逐级回退判断
        parts = sym.split(".")
        candidate = None
        found = False
        for i in range(len(parts), 0, -1):
            cand = ".".join(parts[:i])
            if cand in local_classes:
                candidate = cand
                found = True
                break
        if not found:
            # 可能是静态成员/子类型，检查父类型文件里有没有这个标识符
            parent = ".".join(parts[:-1])
            member = parts[-1]
            if parent in local_files:
                try:
                    psrc = io.open(local_files[parent], encoding="utf-8", errors="replace").read()
                except Exception:
                    psrc = ""
                if re.search(r"\b" + re.escape(member) + r"\b", psrc):
                    found = True
                    candidate = parent + "::" + member
        if found:
            ok.append((sym, candidate))
        else:
            missing_local.append(sym)
            if ".".join(parts) in base_classes:
                missing_base.append(sym)
    report[name] = {
        "total_refs": len(refs),
        "resolved": len(ok),
        "unresolved": missing_local,
        "unresolved_but_in_base_lime": missing_base,
        "version_gates": dict(sorted(ver_gates.items(), key=lambda kv: -kv[1])),
    }

print(json.dumps(report, indent=2, ensure_ascii=False))

# ---------- 2. 本仓库相对 upstream 8.4.0 的删除/新增类 ----------
removed = sorted(base_classes - local_classes)
added   = sorted(local_classes - base_classes)
print("\n== 相对 upstream lime 8.4.0 ==")
print("删除的类:", removed if removed else "无")
print("新增的类(%d):" % len(added))
for a in added:
    print("   +", a)
