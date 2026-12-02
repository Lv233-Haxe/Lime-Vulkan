#!/usr/bin/env python3
"""Detect neko/HL API cross-contamination inside ExternalInterface.cpp.

The file carries two parallel implementations of every Vulkan entry point:

  * neko side  - `value lime_vk_xxx (...)`              uses `alloc_*` / `val_*`
  * HL side    - `HL_PRIM vdynamic* HL_NAME(hl_vk_xxx)` uses `hl_dyn_*` / `hl_hash_utf8`

They look similar enough that pasting a block from one side into the other is
easy, and the compiler then reports a wall of unrelated-looking C2664 / C2440:

    error C2664: "void (value,int,value)": 无法将参数 3 从"vdynamic *"转换为"value"
    error C2440: "return": 无法从"value"转换为"vdynamic *"

That is: a `value result = alloc_empty_object ()` block sitting inside an
`HL_PRIM vdynamic*` function. `alloc_field` wants a `value` for argument 3, and
`HLCreateVulkanHandleValue` returns `vdynamic*`; the two worlds do not convert.

This script walks every function body, works out which side it belongs to from
its signature, and flags calls that belong to the other side.
"""

import os
import re
import sys

ROOT = r"D:\Lime-8.4.0-preview"
CPP = os.path.join(ROOT, "project", "src", "ExternalInterface.cpp")

# neko-side CFFI surface
NEKO_ONLY = {
    "alloc_empty_object", "alloc_field", "alloc_int", "alloc_null", "alloc_bool",
    "alloc_string", "alloc_array", "alloc_object", "alloc_best_int", "alloc_any",
    "val_id", "val_data", "val_int", "val_string", "val_bool", "val_null",
    "val_field", "val_number", "val_float", "val_this",
}

# HL-side surface
HL_ONLY = {
    "hl_alloc_dynobj", "hl_dyn_setp", "hl_dyn_seti", "hl_dyn_getp", "hl_dyn_geti",
    "hl_hash_utf8", "hl_alloc_array", "hl_aptr", "hl_alloc_strbytes",
    "hlt_dynobj", "hlt_i32", "hlt_f64", "hlt_bool",
}

FUNC_START = re.compile(r"^\t(?:HL_PRIM\s+[\w*\s]+|[\w*\s]+)\b(\w+)\s*\(")
HL_SIG = re.compile(r"HL_PRIM")
NEKO_SIG = re.compile(r"^\t(?:value|void|int|double|vbyte\*)\s+\w+\s*\(")


def functions(lines):
    """Yield (start_line, end_line, signature_text, body_lines)."""
    i = 0
    while i < len(lines):
        line = lines[i]
        if HL_SIG.search(line) or (NEKO_SIG.match(line) and not line.lstrip().startswith("//")):
            # collect the signature up to and including the opening brace
            sig = line
            j = i
            while j < len(lines) and "{" not in lines[j]:
                j += 1
                if j < len(lines):
                    sig += " " + lines[j].strip()
            if j >= len(lines):
                break
            depth = 0
            k = j
            while k < len(lines):
                depth += lines[k].count("{") - lines[k].count("}")
                if depth <= 0:
                    break
                k += 1
            body = lines[i + 1:k]
            yield i + 1, k + 1, sig, body
            i = k + 1
        else:
            i += 1


def main():
    src = open(CPP, encoding="utf-8-sig", errors="replace").read()
    lines = src.split("\n")

    problems = []
    hl_funcs = 0
    neko_funcs = 0
    scanned = 0

    for start, end, sig, body in functions(lines):
        is_hl = bool(HL_SIG.search(sig))
        if not is_hl and not NEKO_SIG.match(sig):
            continue
        scanned += 1
        if is_hl:
            hl_funcs += 1
            wrong_set, wrong_side, owner = NEKO_ONLY, "neko", "hl_*"
        else:
            neko_funcs += 1
            wrong_set, wrong_side, owner = HL_ONLY, "HL", "lime_vk_*"

        for offset, bline in enumerate(body):
            code = re.sub(r"//.*$", "", bline)
            for name in sorted(wrong_set):
                if re.search(r"(?<![\w.])%s\b" % re.escape(name), code):
                    problems.append((
                        start + offset + 1,
                        "%s (in %s body, lines %d-%d) uses %s-side `%s`"
                        % (sig.split("(")[0].strip()[:52], owner, start, end, wrong_side, name),
                    ))

    print("functions scanned            : %d (HL: %d, neko: %d)" % (scanned, hl_funcs, neko_funcs))
    print("cross-side API misuse sites  : %d" % len(problems))
    print("(exit code is 0 only when there are none)")

    if problems:
        print("")
        for line, msg in problems:
            # the !! prefix is the house convention for "actionable problem line" -
            # without it a caller grepping for ^!! reads this check as clean
            print("  !! line %-7d %s" % (line, msg))
        print("")
        print("neko side: value + alloc_* / val_*")
        print("HL   side: vdynamic* + hl_dyn_* / hl_hash_utf8 / hlt_*")
        return 1

    print("")
    print("OK: no function body calls into the other CFFI runtime's API.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
