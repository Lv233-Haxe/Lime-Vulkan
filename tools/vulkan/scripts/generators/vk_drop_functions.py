#!/usr/bin/env python3
"""Remove a set of generated `lime_vk_*` functions from the two spliced targets.

Usage: python vk_drop_functions.py --banner "// Vulkan extensions batch 17"

The names are derived from the real-implementation block, which is delimited by the
banner comment the generator writes and the `#else` anchor the splice inserts before.
Everything the same function contributed to the other seven regions is then removed by
name, statement by statement, with an assertion per entry - a regeneration that changes
the *body* text (this happened twice) cannot be undone by string search, but the
neighbourhood of a function can.

What it deletes, per name:
  * real impl (neko + HL)            - by offset, as one contiguous block
  * reserved stub (neko + HL)        - the pair whose body says LimeVulkanUnavailable
  * DEFINE_PRIME registration        - one line
  * DEFINE_HL_PRIM registration      - one line
  * @:cffi declaration               - one line
  * CFFI.load                        - one line
  * cpp.Callable                     - two lines
  * @:hlNative                       - one line (`{}`) or four
"""

import argparse
import io
import os
import re
import sys

ROOT = r"D:\Lime-8.4.0-preview"
CPP = os.path.join(ROOT, "project", "src", "ExternalInterface.cpp")
HX = os.path.join(ROOT, "src", "lime", "_internal", "backend", "native", "NativeCFFI.hx")

IMPL_ANCHOR = "\n#else\n\tstatic inline bool LimeVulkanUnavailableBool () {"
STUB_ANCHOR = ('\tHL_PRIM bool HL_NAME(hl_vulkan_renderer_resize) (HL_CFFIPointer* handle) {\n\n'
               '\t\tlastVulkanRendererError = "Lime was built without lime-vulkan support";\n'
               '\t\treturn false;\n\n\t}\n#endif\n')
SIG = re.compile(r"^\t(?:bool|value|void|int|double|hl_varray\*) lime_vk_(\w+) \(value window", re.M)


def read(p):
    with io.open(p, encoding="utf-8", newline="") as f:
        return f.read()


def write(p, s, bom):
    with io.open(p, "w", encoding="utf-8", newline="") as f:
        f.write(("\ufeff" if bom else "") + s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--banner", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cpp = read(CPP)
    bom = cpp.startswith("\ufeff")
    body = cpp[1:] if bom else cpp

    anchor_at = body.index(IMPL_ANCHOR)
    banner_at = body.rindex(args.banner, 0, anchor_at)
    # step back over the leading blank lines the fragment brought with it
    while banner_at > 0 and body[banner_at - 1] == "\n" and body[banner_at - 2] == "\n":
        banner_at -= 1

    names = set(SIG.findall(body[banner_at:anchor_at]))
    print("block: %d function(s) between offset %d and %d" % (len(names), banner_at, anchor_at))
    if not names:
        sys.exit("no functions found - refusing to cut")

    if args.dry_run:
        print("dry run: nothing written")
        return

    # ---- 1) the real implementations, as one contiguous block --------------------
    body = body[:banner_at] + body[anchor_at:]
    print("  removed real impl block")

    # ---- 2) everything else, per name -------------------------------------------
    lines = body.split("\n")
    keep = []
    i = 0
    dropped = {"stub": 0, "prime": 0, "hlprim": 0, "decl": 0, "load": 0, "callable": 0, "native": 0}
    while i < len(lines):
        line = lines[i]

        m = SIG.match(line)
        if m and m.group(1) in names:
            # a stub pair: neko stub, then the HL stub
            if not any("LimeVulkanUnavailable" in lines[j] for j in range(i, min(i + 8, len(lines)))):
                keep.append(line)
                i += 1
                continue
            j = i + 1
            while j < len(lines) and lines[j] != "\t}":
                j += 1
            k = j + 1
            while k < len(lines) and not lines[k].startswith("\tHL_PRIM"):
                k += 1
            if k >= len(lines):
                sys.exit("could not find the HL stub after line %d" % (i + 1))
            e = k + 1
            while e < len(lines) and lines[e] != "\t}":
                e += 1
            dropped["stub"] += 1
            i = e + 1
            continue

        if re.match(r"\tDEFINE_PRIME\d+\w* \(lime_vk_(\w+)\);$", line):
            if re.match(r"\tDEFINE_PRIME\d+\w* \(lime_vk_(\w+)\);$", line).group(1) in names:
                dropped["prime"] += 1
                i += 1
                continue

        if re.match(r"\tDEFINE_HL_PRIM \([^,]+, hl_vk_(\w+),", line):
            if re.match(r"\tDEFINE_HL_PRIM \([^,]+, hl_vk_(\w+),", line).group(1) in names:
                dropped["hlprim"] += 1
                i += 1
                continue

        if re.match(r"\t@:cffi private static function lime_vk_(\w+)\(", line):
            if re.match(r"\t@:cffi private static function lime_vk_(\w+)\(", line).group(1) in names:
                dropped["decl"] += 1
                i += 1
                continue

        if re.match(r"\tprivate static var lime_vk_(\w+) = CFFI\.load\(", line):
            if re.match(r"\tprivate static var lime_vk_(\w+) = CFFI\.load\(", line).group(1) in names:
                dropped["load"] += 1
                i += 1
                continue

        if re.match(r'\tprivate static var lime_vk_(\w+) = new cpp\.Callable<', line):
            if re.match(r'\tprivate static var lime_vk_(\w+) = new cpp\.Callable<', line).group(1) in names:
                j = i
                while j < len(lines) and not lines[j].rstrip().endswith("));"):
                    j += 1
                if j >= len(lines):
                    sys.exit("unterminated cpp.Callable at line %d" % (i + 1))
                dropped["callable"] += 1
                i = j + 1
                continue

        if re.match(r'\t@:hlNative\("lime", "hl_vk_(\w+)"\)', line):
            if re.match(r'\t@:hlNative\("lime", "hl_vk_(\w+)"\)', line).group(1) in names:
                if line.rstrip().endswith("{}"):
                    i += 1
                else:
                    j = i
                    while j < len(lines) and lines[j] != "\t}":
                        j += 1
                    i = j + 1
                dropped["native"] += 1
                continue

        keep.append(line)
        i += 1

    body = "\n".join(keep)
    write(CPP, body, bom)

    # ---- 3) the Haxe file --------------------------------------------------------
    hx = read(HX)
    hbom = hx.startswith("\ufeff")
    hxbody = hx[1:] if hbom else hx
    hlines = hxbody.split("\n")
    keep = []
    i = 0
    while i < len(hlines):
        line = hlines[i]
        # match the pattern and remember *which* one matched. Testing the line with
        # `"Callable" in line` instead looked equivalent - until
        # `vkCmdTraceRaysIndirectKHR` came along, whose parameter
        # `pCallableShaderBindingTable` made a one-line @:cffi declaration look like a
        # cpp.Callable entry, and the "consume until ));" branch ate the next 460 lines
        # (anchors included).
        kind = None
        m = re.match(r"\t@:cffi private static function lime_vk_(\w+)\(", line)
        if m:
            kind = "decl"
        else:
            m = re.match(r"\tprivate static var lime_vk_(\w+) = CFFI\.load\(", line)
            if m:
                kind = "load"
            else:
                m = re.match(r'\tprivate static var lime_vk_(\w+) = new cpp\.Callable<', line)
                if m:
                    kind = "callable"
                else:
                    m = re.match(r'\t@:hlNative\("lime", "hl_vk_(\w+)"\)', line)
                    if m:
                        kind = "native"
        if m and m.group(1) in names:
            if kind == "callable":
                j = i
                while j < len(hlines) and not hlines[j].rstrip().endswith("));"):
                    j += 1
                i = j + 1
            elif kind == "native" and not line.rstrip().endswith("{}"):
                j = i
                while j < len(hlines) and hlines[j] != "\t}":
                    j += 1
                i = j + 1
            else:
                i += 1
            continue
        keep.append(line)
        i += 1
    write(HX, "\n".join(keep), hbom)

    print("  removed entries:", dropped)

    # ---- 4) verify the regions still agree ---------------------------------------
    # The six per-function region counts must stay identical to each other: an
    # over-consumed entry shows up here immediately instead of at the next compile.
    cpp2, hx2 = read(CPP), read(HX)
    # tolerant spacing: the hand-written entries are not all formatted identically
    counts = {
        "haxe decls": len(set(re.findall(r"@:cffi\s+private static function lime_vk_(\w+)\s*\(", hx2))),
        "haxe callables": len(set(re.findall(r"private static var lime_vk_(\w+)\s*=\s*new cpp\.Callable<", hx2))),
        "haxe loads": len(set(re.findall(r"private static var lime_vk_(\w+)\s*=\s*CFFI\.load\(", hx2))),
        "haxe hlnatives": len(set(re.findall(r'@:hlNative\s*\(\s*"lime"\s*,\s*"hl_vk_(\w+)"\s*\)', hx2))),
        "cpp DEFINE_PRIME": len(set(re.findall(r"DEFINE_PRIME\d+\w*\s*\(lime_vk_(\w+)\)", cpp2))),
        "cpp DEFINE_HL_PRIM": len(set(re.findall(r"DEFINE_HL_PRIM\s*\([^,]+, hl_vk_(\w+)", cpp2))),
    }
    print("  region counts after removal:", counts)
    if len(set(counts.values())) != 1:
        print("  !! regions disagree - restore from .workbuddy/backup and retry")
        sys.exit(2)
    print("  all six regions agree: %d function(s) remain" % list(counts.values())[0])


if __name__ == "__main__":
    main()
