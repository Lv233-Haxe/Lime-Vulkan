#!/usr/bin/env python3
"""Source-encoding guard for the native (C/C++) sources.

Why this exists
---------------

`project/src/ExternalInterface.cpp` contains non-ASCII comments (Chinese, plus a
few em-dashes). It has no UTF-8 BOM, so MSVC falls back to the *system* codepage
(936 on a zh-CN machine, 1252 elsewhere) and decodes those bytes as GBK.

That is not merely cosmetic. A GBK decoder greedily pairs a lead byte
(0x81-0xFE) with the *next* byte, so a multi-byte UTF-8 sequence gets re-cut into
different byte pairs than the author intended. Near a line boundary this
desynchronises the parser and the following line stops being code. Observed
fallout:

    line 15881  // ... Bytes*。          <- U+3002 is E3 80 82
    line 15882  static int GetVulkanBytesLength (value bytes) {
                                             ^ this whole line became comment text

    error C2065: "bytes": 未声明的标识符      (reported 15883; the real line is 15884)
    error C3861: "HLCreateVulkanHandleValue": 找不到标识符   (x73, all cascade)
    ... 100+ errors, plus fatal error C1003

The signature line vanished from the compiler's view, leaving the body orphaned.
Every MSVC line number from there on was exactly one *lower* than the real file
line - the tell-tale sign of a line-boundary desync. (The helpers it then
complained about were present all along; they are simply on an earlier line and
the compiler had already lost sync.)

Fix: a UTF-8 BOM. MSVC honours it and decodes the file as UTF-8 regardless of
the system codepage; GCC/Clang accept it too. The BOM is therefore load-bearing:
stripping it silently reintroduces the whole cascade.

This script fails if any project-owned C/C++ source carries non-ASCII bytes
without a BOM.
"""

import os
import sys

ROOT = r"D:\Lime-8.4.0-preview"
SCAN_DIRS = ["project/src", "src", "tests", "tools"]
EXTS = (".cpp", ".h", ".hpp", ".cc", ".c", ".m", ".mm")
SKIP_DIRS = {"obj", "bin", "gen", ".git", ".haxelib"}

BOM = b"\xef\xbb\xbf"


def main():
    errors = []
    warnings = []
    bom_files = []
    scanned = 0

    for rel in SCAN_DIRS:
        base = os.path.join(ROOT, rel)
        if not os.path.isdir(base):
            continue
        for dirpath, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in sorted(files):
                if not f.endswith(EXTS):
                    continue
                scanned += 1
                path = os.path.join(dirpath, f)
                relpath = os.path.relpath(path, ROOT)
                raw = open(path, "rb").read()
                has_bom = raw[:3] == BOM
                body = raw[3:] if has_bom else raw
                nonascii_lines = [i + 1 for i, l in enumerate(body.split(b"\n"))
                                  if any(b > 127 for b in l)]

                if nonascii_lines and not has_bom:
                    errors.append((relpath, nonascii_lines))
                elif nonascii_lines and has_bom:
                    bom_files.append((relpath, len(nonascii_lines)))
                elif has_bom and not nonascii_lines:
                    warnings.append((relpath, "BOM without non-ASCII bytes (harmless, but unnecessary)"))

    print("C/C++ sources scanned                      : %d" % scanned)
    print("non-ASCII files protected by a UTF-8 BOM   : %d" % len(bom_files))
    for relpath, n in bom_files:
        print("    %-56s %d non-ASCII line(s)" % (relpath, n))
    for relpath, msg in warnings:
        print("  warn %s: %s" % (relpath, msg))

    if errors:
        print("")
        print("!! %d file(s) contain non-ASCII bytes WITHOUT a UTF-8 BOM:" % len(errors))
        for relpath, lines in errors:
            preview = ", ".join(str(x) for x in lines[:8])
            more = "" if len(lines) <= 8 else " (+%d more)" % (len(lines) - 8)
            print("  %s" % relpath)
            print("      non-ASCII lines: %s%s" % (preview, more))
        print("")
        print("MSVC will decode these with the system codepage (cp936 / cp1252).")
        print("A multi-byte sequence can then eat a line ending and merge the next")
        print("line into the comment, producing C2065 / C3861 cascades and C1003.")
        print("")
        print("Fix - add a UTF-8 BOM (content byte-for-byte unchanged):")
        print("    python -c \"import io;p=r'<file>';d=open(p,'rb').read();"
              "open(p,'wb').write(b'\\xef\\xbb\\xbf'+d)\"")
        print("Do NOT 'fix' it by switching the tooling to encoding='utf-8-sig' on")
        print("write - that strips the BOM again on the next splice.")
        return 1

    print("")
    print("OK: every C/C++ source with non-ASCII bytes is BOM-protected,")
    print("    so MSVC parses it as UTF-8 regardless of the system codepage.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
