#!/usr/bin/env python3
"""Reconstruct the pre-batch state of the two spliced files.

Removes exactly the eight blocks that vk_splice.py inserted, so
`.workbuddy/backup/pre-splice/` holds the state the current generator batch was
applied on top of.

Note: this reconstructs whatever the CURRENT generator output would have been
spliced into - it is a rollback point for the current batch, not an archive of
every historical state. Run it BEFORE the next splice.
"""

import os

ROOT = r"D:\Lime-8.4.0-preview"
GEN = os.path.join(ROOT, ".workbuddy", "scripts", "gen")
OUT = os.path.join(ROOT, ".workbuddy", "backup", "pre-splice")

EXT_IFACE = os.path.join(ROOT, "project", "src", "ExternalInterface.cpp")
NATIVE_CFFI = os.path.join(ROOT, "src", "lime", "_internal", "backend", "native", "NativeCFFI.hx")

# Optional byte-size assertions; empty means "just report".
EXPECTED = {}


def read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def snip(name):
    with open(os.path.join(GEN, name), encoding="utf-8", newline="") as f:
        return f.read().strip("\n") + "\n"


def main():
    os.makedirs(OUT, exist_ok=True)

    IMPL, STUB = snip("cpp_impl.txt"), snip("cpp_stub.txt")
    PRIME, HLP = snip("cpp_prime.txt"), snip("cpp_hlprim.txt")
    DECL, CALL = snip("hx_decl.txt"), snip("hx_callable.txt")
    LOAD, NAT = snip("hx_load.txt"), snip("hx_hlnative.txt")

    jobs = [
        (EXT_IFACE, IMPL, "\n" + IMPL),
        (EXT_IFACE, STUB, "\n" + STUB),
        (EXT_IFACE, PRIME + "\n", "\tDEFINE_PRIME0 (lime_vk_get_last_error);\n" + PRIME + "\n"),
        (EXT_IFACE, HLP + "\n", "\tDEFINE_HL_PRIM (_BYTES, hl_vk_get_last_error, _NO_ARG);\n" + HLP + "\n"),
        (NATIVE_CFFI, DECL + "\n", DECL + "\n\t#end\n\n\t@:cffi private static function lime_vk_get_last_error():Dynamic;"),
        (NATIVE_CFFI, CALL + "\n", CALL + "\n\t#end\n\tprivate static var lime_vk_get_last_error = new cpp.Callable"),
        (NATIVE_CFFI, LOAD + "\n", LOAD + "\n\t#end\n\tprivate static var lime_vk_get_last_error = CFFI.load"),
        (NATIVE_CFFI, NAT + "\n", NAT + "\n\t#end\n\n\t@:hlNative(\"lime\", \"hl_vk_get_last_error\")"),
    ]

    texts = {p: read(p) for p in (EXT_IFACE, NATIVE_CFFI)}

    for path, needle, wrapper in jobs:
        text = texts[path]
        if needle not in text:
            print("MISS  %-30s (%d bytes) in %s" % ("needle", len(needle), os.path.basename(path)))
            return 1
        if text.count(needle) != 1:
            print("AMBIGUOUS %d matches in %s" % (text.count(needle), os.path.basename(path)))
            return 1
        texts[path] = text.replace(needle, "")

    # the DEFINE_PRIME / DEFINE_HL_PRIM anchors need their own line restored
    texts[EXT_IFACE] = texts[EXT_IFACE].replace("\n\n\n\tDEFINE_PRIME0", "\n\tDEFINE_PRIME0")

    ok = True
    for path, text in texts.items():
        name = os.path.basename(path)
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
        size = len(text.encode("utf-8"))
        exp = EXPECTED.get(name)
        if exp is None:
            mark = "written"
        else:
            mark = "MATCH" if size == exp else "DIFF (expected %d)" % exp
            if size != exp:
                ok = False
        print("%-24s %8d bytes  %s" % (name, size, mark))

    print("\npre-splice baseline ->", OUT)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
