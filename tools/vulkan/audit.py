#!/usr/bin/env python3
"""Static audit for the Lime Vulkan port.

Never compiles, links, or runs a build tool. It only reads text files and
computes hashes/counts. Gate convention: exit code is the result, problem
lines start with "!!".

    python tools/vulkan/audit.py              # verify against committed manifests
    python tools/vulkan/audit.py --refresh    # regenerate manifests, then verify
    python tools/vulkan/audit.py --verbose    # show every computed fact

The native C++ layer under project/ is excluded by .gitignore, so
native-manifest.json is the only in-repo record that pairs the Haxe layer
with a concrete native-layer state. Refresh it whenever project/ changes.
"""

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

NATIVE_MANIFEST = HERE / "native-manifest.json"
LIB_INVENTORY = HERE / "lib-inventory.json"
ARCHIVE = HERE / "scripts"
SCRIPTS_SOURCE = ROOT / ".workbuddy" / "scripts"

CFFI = ROOT / "src" / "lime" / "_internal" / "backend" / "native" / "NativeCFFI.hx"
CPP = ROOT / "project" / "src" / "ExternalInterface.cpp"
VK_HX = ROOT / "src" / "lime" / "graphics" / "vulkan" / "VK.hx"
STRUCTURE_TYPE = ROOT / "src" / "lime" / "graphics" / "vulkan" / "VKStructureType.hx"
PROGRESS = ROOT / "docs" / "vulkan-progress.md"


def read_text(path):
    return path.read_text(encoding="utf-8", errors="replace")


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def line_count(path):
    return len(read_text(path).splitlines())


def native_files():
    """Files that define the native layer, excluding vendored library sources."""
    found = []
    for name in ("project/Build.xml", "project/BuildHashlink.xml"):
        p = ROOT / name
        if p.is_file():
            found.append(p)
    src = ROOT / "project" / "src"
    if src.is_dir():
        found.extend(sorted(p for p in src.rglob("*")
                            if p.is_file() and p.suffix.lower() in (".cpp", ".h", ".hpp")))
    lib = ROOT / "project" / "lib"
    if lib.is_dir():
        found.extend(sorted(lib.glob("*-files.xml")))
    return sorted(set(found), key=lambda p: p.as_posix())


def compute_facts():
    cffi_text = read_text(CFFI)
    cpp_text = read_text(CPP)
    vk_text = read_text(VK_HX)
    st_text = read_text(STRUCTURE_TYPE)

    hx_syms = sorted(set(re.findall(r"lime_vk_[A-Za-z0-9_]*", cffi_text)))
    cpp_syms = sorted(set(re.findall(r"lime_vk_[A-Za-z0-9_]*", cpp_text)))

    table = re.search(
        r"vulkanFeatureStructInfos\s*\[\s*\]\s*=\s*\{(.*?)\n\s*\}\s*;",
        cpp_text, re.S)
    table_entries = len(re.findall(r"\{\s*VK_STRUCTURE_TYPE_", table.group(1))) if table else -1

    vk_dir = ROOT / "src" / "lime" / "graphics" / "vulkan"

    return {
        "lime_vk_symbols_haxe": len(hx_syms),
        "lime_vk_symbols_cpp": len(cpp_syms),
        "lime_vk_symbol_digest": sha256_text("\n".join(hx_syms)),
        "vulkan_haxe_top_files": len(list(vk_dir.glob("*.hx"))),
        "structure_type_constants": len(re.findall(r"public static (?:inline )?var", st_text)),
        "format_constants": len(re.findall(r"public static inline var FORMAT_", vk_text)),
        "device_feature_constants": len(re.findall(r"public static inline var DEVICE_FEATURE_", vk_text)),
        "feature_struct_table": table_entries,
        "lines_ExternalInterface_cpp": line_count(CPP),
        "lines_NativeCFFI_hx": line_count(CFFI),
        "lines_VK_hx": line_count(VK_HX),
    }


def build_native_manifest(facts):
    files = []
    for p in native_files():
        files.append({
            "path": p.relative_to(ROOT).as_posix(),
            "bytes": p.stat().st_size,
            "lines": line_count(p) if p.suffix.lower() in (".cpp", ".h", ".hpp", ".xml") else None,
            "sha256": sha256_file(p),
        })
    return {
        "schema": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "purpose": "Pairs the in-repo Haxe layer with the native layer excluded by .gitignore:/project/.",
        "refresh": "python tools/vulkan/audit.py --refresh",
        "haxe_layer": facts,
        "native_file_count": len(files),
        "native_files": files,
    }


def build_lib_inventory():
    lib = ROOT / "project" / "lib"
    build_path = ROOT / "project" / "Build.xml"
    raw = read_text(build_path) if build_path.is_file() else ""
    clean = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    active = set(re.findall(r'set name="(LIME_[A-Z0-9_]+)"', clean))
    all_defines = set(re.findall(r'set name="(LIME_[A-Z0-9_]+)"', raw))
    commented = all_defines - active

    rows = []
    for d in sorted(p for p in lib.iterdir() if p.is_dir()):
        key = d.name.upper().replace("_", "")
        related = sorted(m for m in all_defines
                         if key and key in m.replace("_", ""))
        states = []
        for m in related:
            if m in active:
                states.append("active")
            elif m in commented:
                states.append("commented_out")
            else:
                states.append("unknown")
        files_xml = lib / (d.name + "-files.xml")
        rows.append({
            "dir": "project/lib/" + d.name,
            "file_count": sum(1 for _ in d.rglob("*") if _.is_file()),
            "files_xml": files_xml.relative_to(ROOT).as_posix() if files_xml.is_file() else None,
            "related_defines": related,
            "define_state": ",".join(sorted(set(states))) if states else "none",
            "build_xml_lines": [i for i, line in enumerate(raw.splitlines(), 1)
                                if "LIME_" in line and key and key in line.upper().replace("_", "")],
        })
    return {
        "schema": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Objective facts only. define_state comes from whether LIME_* appears inside an XML comment; conditional if= clauses are not evaluated.",
        "lib_count": len(rows),
        "libs": rows,
    }


def doc_tokens(facts):
    """Numbers the progress doc's speed-read table must still match."""
    return {
        "lime_vk_symbols_haxe": str(facts["lime_vk_symbols_haxe"]),
        "vulkan_haxe_top_files": str(facts["vulkan_haxe_top_files"]),
        "structure_type_constants": str(facts["structure_type_constants"]),
        "format_constants": str(facts["format_constants"]),
        "device_feature_constants": "1–%d" % (facts["device_feature_constants"] - 1),
        "feature_struct_table": str(facts["feature_struct_table"]),
        "lines_ExternalInterface_cpp": f'{facts["lines_ExternalInterface_cpp"]:,}',
        "lines_NativeCFFI_hx": f'{facts["lines_NativeCFFI_hx"]:,}',
        "lines_VK_hx": f'{facts["lines_VK_hx"]:,}',
    }


def verify(facts, verbose=False):
    problems = []
    print("Lime Vulkan static audit (no compilation)")
    print("root: %s" % ROOT)

    if facts["lime_vk_symbols_haxe"] != facts["lime_vk_symbols_cpp"]:
        problems.append("lime_vk_* symbol counts differ: Haxe=%d C++=%d"
                        % (facts["lime_vk_symbols_haxe"], facts["lime_vk_symbols_cpp"]))
    else:
        print("OK: lime_vk_* symbols agree: %d" % facts["lime_vk_symbols_haxe"])

    if not NATIVE_MANIFEST.is_file() or not LIB_INVENTORY.is_file():
        problems.append("manifest missing; run: python tools/vulkan/audit.py --refresh")
    else:
        manifest = json.loads(read_text(NATIVE_MANIFEST))
        if manifest.get("haxe_layer") != facts:
            problems.append("native-manifest.json haxe_layer is stale; run --refresh")
        else:
            print("OK: native-manifest.json haxe_layer matches live facts")

        recorded = {r["path"]: r for r in manifest.get("native_files", [])}
        changed = []
        for p in native_files():
            rel = p.relative_to(ROOT).as_posix()
            old = recorded.get(rel)
            if old is None:
                changed.append("new " + rel)
            elif old.get("sha256") != sha256_file(p):
                changed.append("modified " + rel)
        for rel in recorded:
            if not (ROOT / rel).is_file():
                changed.append("deleted " + rel)
        if changed:
            for c in changed[:10]:
                print("   %s" % c)
            if len(changed) > 10:
                print("   ... and %d more" % (len(changed) - 10))
            problems.append("%d native file(s) differ from manifest; run --refresh" % len(changed))
        else:
            print("OK: %d native files match manifest hashes" % len(recorded))

    progress = read_text(PROGRESS)
    marker = "## 0."
    start = progress.find(marker)
    head = progress[start:].split("\n---", 1)[0] if start >= 0 else ""
    doc_problems = []
    for key, token in doc_tokens(facts).items():
        if token not in head:
            doc_problems.append("docs/vulkan-progress.md speed-read table is missing %s (%s)" % (key, token))
    if doc_problems:
        problems.extend(doc_problems)
    else:
        print("OK: progress doc speed-read table matches live counts")

    if ARCHIVE.is_dir():
        archived = {}
        for p in ARCHIVE.rglob("*"):
            if p.is_file() and p.name != "index.json" and p.suffix in (".py", ".json", ".txt", ".hx"):
                archived[p.name] = p
        categories = sorted({p.parent.name for p in archived.values()})
        print("OK: archived scripts: %d files in %d categories (%s)"
              % (len(archived), len(categories), ", ".join(categories)))

        idx_path = ARCHIVE / "index.json"
        if not idx_path.is_file():
            problems.append("scripts/index.json is missing")
        else:
            idx = json.loads(read_text(idx_path))
            recorded = {f["path"]: f["sha256"] for f in idx.get("files", [])}
            bad = [rel for rel, digest in recorded.items()
                   if not (ARCHIVE / rel).is_file() or sha256_file(ARCHIVE / rel) != digest]
            if idx.get("file_count") != len(archived) or bad:
                problems.append("scripts/index.json is stale (%d recorded, %d on disk, %d hash mismatch)"
                                % (len(recorded), len(archived), len(bad)))
            else:
                print("OK: scripts/index.json matches every archived file")

        if SCRIPTS_SOURCE.is_dir():
            source = {}
            for p in SCRIPTS_SOURCE.iterdir():
                if p.is_file() and p.suffix in (".py", ".json"):
                    source[p.name] = p
            gen_dir = SCRIPTS_SOURCE / "gen"
            if gen_dir.is_dir():
                for p in gen_dir.iterdir():
                    if p.is_file():
                        source[p.name] = p
            missing = sorted(set(source) - set(archived))
            if missing:
                problems.append("archive is missing %d script(s): %s"
                                % (len(missing), ", ".join(missing[:5])))
            else:
                print("OK: archive covers every file in .workbuddy/scripts")
            drift = [name for name in source
                     if name in archived
                     and sha256_file(archived[name]) != sha256_file(source[name])]
            if drift:
                problems.append("%d archived script(s) differ byte-for-byte from .workbuddy/scripts: %s"
                                % (len(drift), ", ".join(drift[:5])))
            else:
                print("OK: archived scripts are byte-identical to .workbuddy/scripts")

    include_text = read_text(ROOT / "include.xml")
    if re.search(r'<dependency[^>]+path="dependencies/angle/', include_text):
        problems.append("include.xml still references the removed ANGLE DLLs")
    elif (ROOT / "dependencies" / "angle").exists():
        problems.append("dependencies/angle/ still exists after the SDL3 migration cleanup")
    else:
        print("OK: ANGLE dead dependencies removed from include.xml and dependencies/")
    backup = ROOT / ".workbuddy" / "backup" / "2026-11-04" / "angle-dlls"
    archived_dlls = sorted(p.name for p in backup.glob("*.dll")) if backup.is_dir() else []
    if len(archived_dlls) != 3:
        problems.append("ANGLE DLL backup is incomplete (%d/3); restore point missing" % len(archived_dlls))
    else:
        print("OK: 3 ANGLE DLLs preserved in .workbuddy/backup/2026-11-04/angle-dlls/")

    if verbose:
        print("\nLive facts:")
        for k, v in sorted(facts.items()):
            print("  %-32s %s" % (k, v))

    print()
    if problems:
        for p in problems:
            print("!! " + p)
        return 1
    print("PASS: all static checks green")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="regenerate both manifests")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    if not CFFI.is_file() or not CPP.is_file():
        print("!! required source files are missing (Haxe CFFI or native C++)")
        return 1

    facts = compute_facts()
    if args.refresh:
        NATIVE_MANIFEST.write_text(
            json.dumps(build_native_manifest(facts), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
        LIB_INVENTORY.write_text(
            json.dumps(build_lib_inventory(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
        print("refreshed: %s" % NATIVE_MANIFEST.relative_to(ROOT).as_posix())
        print("refreshed: %s" % LIB_INVENTORY.relative_to(ROOT).as_posix())
        print()
    return verify(facts, args.verbose)


if __name__ == "__main__":
    sys.exit(main())
