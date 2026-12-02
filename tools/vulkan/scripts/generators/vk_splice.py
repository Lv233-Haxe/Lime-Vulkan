#!/usr/bin/env python3
"""Splice the generated vk_gen.py snippets into the real source files.

Every anchor must occur exactly once - the script aborts otherwise, so a silent
mis-splice is impossible. A .bak copy of each target is written first.
"""

import os
import shutil
import sys

ROOT = r"D:\Lime-8.4.0-preview"
GEN = os.path.join(ROOT, ".workbuddy", "scripts", "gen")

NATIVE_CFFI = os.path.join(ROOT, "src", "lime", "_internal", "backend", "native", "NativeCFFI.hx")
EXT_IFACE = os.path.join(ROOT, "project", "src", "ExternalInterface.cpp")


# NOTE: read/write deliberately use "utf-8" (NOT "utf-8-sig") here.
# ExternalInterface.cpp must keep its UTF-8 BOM - MSVC falls back to the system
# codepage (cp936/cp1252) without it, and the non-ASCII comments then eat the
# first character of the following line ("。\nstatic" -> "。s" + "tatic").
# Plain "utf-8" round-trips the BOM as a U+FEFF character, so it is preserved.
# Switching these to "utf-8-sig" would silently strip it and reintroduce C2065
# / C3861 cascades on the next splice.


def read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def write(p, s):
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(s)


def snippet(name):
    with open(os.path.join(GEN, name), encoding="utf-8", newline="") as f:
        return f.read().strip("\n") + "\n"


def splice(path, anchor, insert, mode, label):
    text = read(path)
    count = text.count(anchor)
    if count != 1:
        print("ABORT: anchor for %s occurs %d times in %s" % (label, count, os.path.basename(path)))
        print("anchor repr: %r" % anchor[:200])
        sys.exit(1)
    if mode == "before":
        text = text.replace(anchor, insert + anchor)
    else:
        text = text.replace(anchor, anchor + insert)
    write(path, text)
    print("  ok  %-18s -> %s" % (label, os.path.basename(path)))


def main():
    backup_dir = os.path.join(ROOT, ".workbuddy", "backup")
    os.makedirs(backup_dir, exist_ok=True)
    for p in (NATIVE_CFFI, EXT_IFACE):
        bak = os.path.join(backup_dir, os.path.basename(p) + ".bak")
        if not os.path.exists(bak):
            shutil.copy2(p, bak)
            print("backed up -> %s" % bak)

    IMPL = snippet("cpp_impl.txt")
    STUB = snippet("cpp_stub.txt")
    PRIME = snippet("cpp_prime.txt")
    HLP = snippet("cpp_hlprim.txt")
    DECL = snippet("hx_decl.txt")
    CALL = snippet("hx_callable.txt")
    LOAD = snippet("hx_load.txt")
    NAT = snippet("hx_hlnative.txt")

    jobs = [
        (EXT_IFACE, "\n#else\n\tstatic inline bool LimeVulkanUnavailableBool () {", "\n" + IMPL, "before", "real impls"),
        (EXT_IFACE,
         '\tHL_PRIM bool HL_NAME(hl_vulkan_renderer_resize) (HL_CFFIPointer* handle) {\n\n'
         '\t\tlastVulkanRendererError = "Lime was built without lime-vulkan support";\n'
         '\t\treturn false;\n\n\t}\n#endif\n', "\n" + STUB, "before", "stubs"),
        (EXT_IFACE, "\tDEFINE_PRIME0 (lime_vk_get_last_error);\n", PRIME + "\n", "after", "DEFINE_PRIME"),
        (EXT_IFACE, "\tDEFINE_HL_PRIM (_BYTES, hl_vk_get_last_error, _NO_ARG);\n", HLP + "\n", "after", "DEFINE_HL_PRIM"),
        (NATIVE_CFFI,
         "\t#end\n\n\t@:cffi private static function lime_vk_get_last_error():Dynamic;",
         DECL + "\n", "before", "@:cffi decls"),
        (NATIVE_CFFI, "\t#end\n\tprivate static var lime_vk_get_last_error = new cpp.Callable", CALL + "\n", "before", "cpp.Callable"),
        (NATIVE_CFFI, "\t#end\n\tprivate static var lime_vk_get_last_error = CFFI.load", LOAD + "\n", "before", "CFFI.load (neko)"),
        (NATIVE_CFFI, '\t#end\n\n\t@:hlNative("lime", "hl_vk_get_last_error")', NAT + "\n", "before", "@:hlNative"),
    ]

    # phase 1: verify every anchor resolves exactly once
    texts = {}
    ok = True
    for path, anchor, _, _, label in jobs:
        if path not in texts:
            texts[path] = read(path)
        n = texts[path].count(anchor)
        if n != 1:
            ok = False
            print("ANCHOR FAIL  %-18s in %s : %d matches" % (label, os.path.basename(path), n))
            print("    anchor: %r" % anchor[:160])
    if not ok:
        print("\nno files written.")
        sys.exit(1)
    print("all 8 anchors verified unique\n")

    # phase 1.5: snapshot the pre-splice state so a batch can always be replayed
    # from a known-good baseline without reconstructing it from generated text
    pre = os.path.join(backup_dir, "pre-splice")
    os.makedirs(pre, exist_ok=True)
    for path, text in texts.items():
        with open(os.path.join(pre, os.path.basename(path)), "w", encoding="utf-8", newline="") as f:
            f.write(text)
    print("pre-splice snapshot -> %s\n" % pre)

    # phase 2: apply
    for path, anchor, insert, mode, label in jobs:
        text = texts[path]
        texts[path] = text.replace(anchor, (insert + anchor) if mode == "before" else (anchor + insert))
        print("  ok  %-18s -> %s" % (label, os.path.basename(path)))
    for path, text in texts.items():
        write(path, text)

    print("\nwritten: %d file(s)" % len(texts))


if __name__ == "__main__":
    main()
