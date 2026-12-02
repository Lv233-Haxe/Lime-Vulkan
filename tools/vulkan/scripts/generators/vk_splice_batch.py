#!/usr/bin/env python3
"""Splice exactly one batch module into the two targets.

The full generator emits *every* batch it can find, so splicing one module means
temporarily removing the others from its view: rename them to `*.py.spliced` so the
`vk_batch*.py` glob misses them, and run a copy of the generator whose built-in FUNCS
and HELPERS blocks are emptied. The fragment then contains only the requested batch.

It also does the two things that were forgotten by hand more than once:
  * strip the `HLLimeVulkanUnavailableArray` stub helper the generator always prepends
    (the cpp already has exactly one, and a second copy does not compile)
  * label the impl section so a later `vk_drop_functions.py` can find the block

Usage: python vk_splice_batch.py vk_batch17.py --label "// Vulkan extensions batch 17 (see docs/vulkan-progress.md)"
"""

import argparse
import glob
import importlib.util
import io
import os
import re
import subprocess
import sys

# a definition is "return type then the name then an open paren" - `[ \t]+` rather
# than `\s+`, because a call preceded by `return` would otherwise pass for one
DEFN_RE_TMPL = (r"(?:^|\n)[ \t]*(?:static[ \t]+|inline[ \t]+)?"
                r"(?!(?:return|if|for|while|switch|else|do|case|sizeof|throw|new)[ \t])"
                r"[A-Za-z_][\w:<>, \*&]*?[ \t]+%s[ \t]*\(")

# helper calls a generated body can make
HELPER_CALL_RE = re.compile(
    r"\b((?:HL)?(?:Create|Get|Read|Fill|Combine|Normalize|Encode|Decode|Copy|Alloc|Build)"
    r"[A-Za-z0-9_]*)\s*\(")

HELPER_DEF_RE = re.compile(
    r"^[ \t]*(?:static[ \t]+)?[A-Za-z_][\w:<>, \*&]*?[ \t]+(\w+)[ \t]*\([^;{]*\)[ \t]*\{", re.M)
FUNC_HEAD_RE = re.compile(
    r"^\t(?:bool|value|void|int|double|hl_varray\*) lime_vk_\w+ \(value window", re.M)


def drop_already_defined_helpers(fragment_path, target_text):
    """Remove helper definitions the target file already has.

    The helper text travels with *every* generated batch, but each batch is spliced in
    its own generator run - so the in-generator de-duplication cannot see across runs
    and splicing two batches in a row emitted every shared helper twice (MSVC C2084).
    The durable rule is the one from the stub-helper lesson: before inserting a
    definition, check whether the symbol is already there.
    """
    text = io.open(fragment_path, encoding="utf-8").read()
    m = FUNC_HEAD_RE.search(text)
    head, rest = (text[:m.start()], text[m.start():]) if m else (text, "")
    heads = list(HELPER_DEF_RE.finditer(head))
    if not heads:
        return [], []
    prefix = head[:heads[0].start()]
    keep, drop = [], []
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(head)
        name, chunk = h.group(1), head[h.start():end]
        # a call site never matches: DEFN_RE_TMPL rejects a preceding `return` etc.
        if re.search(DEFN_RE_TMPL % re.escape(name), target_text):
            drop.append(name)
        else:
            keep.append(chunk)
    if drop:
        io.open(fragment_path, "w", encoding="utf-8", newline="\n").write(
            prefix + "".join(keep) + rest)
    return keep, drop

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
PY = r"C:\Users\Administrator\.workbuddy\binaries\python\versions\3.13.12\python.exe"

STUB_HELPER = ('\tstatic inline hl_varray* HLLimeVulkanUnavailableArray () {\n\n'
               '\t\tlastVKError = "Lime was built without lime-vulkan support";\n'
               '\t\treturn 0;\n\n\t}\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("module")
    ap.add_argument("--label", default="")
    ap.add_argument("--xml", default=os.path.join(os.environ.get("VULKAN_SDK", ""),
                                                  "share", "vulkan", "registry", "vk.xml"))
    args = ap.parse_args()
    if not os.path.exists(args.module):
        sys.exit("no such module: %s" % args.module)

    others = [p for p in glob.glob("vk_batch*.py") if os.path.basename(p) != args.module]
    for p in others:
        os.rename(p, p + ".spliced")
    try:
        # a generator copy that knows nothing of its own batches
        src = io.open("vk_gen.py", encoding="utf-8").read()
        start, end = src.index("FUNCS = ["), src.index("# optional extra batches")
        src = src[:start] + "FUNCS = []" + src[src.rindex("]", start, end) + 1:]
        hs = src.index('HELPERS = r"""')
        he = src.index('"""', hs + 13) + 3
        io.open("_vk_gen_one.py", "w", encoding="utf-8", newline="\n").write(
            src[:hs] + 'HELPERS = ""' + src[he:])

        r = subprocess.run([PY, "_vk_gen_one.py"], capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            print(r.stdout[-2000:])
            print(r.stderr[-2000:])
            sys.exit("generator failed")
        loaded = [l for l in r.stdout.split("\n") if l.startswith("loaded batch module")]
        print("\n".join(loaded))
    finally:
        os.remove("_vk_gen_one.py")
        for p in others:
            os.rename(p + ".spliced", p)

    # the stub fragment always starts with a copy of the helper the cpp already has
    p = os.path.join("gen", "cpp_stub.txt")
    s = io.open(p, encoding="utf-8").read()
    if s.count(STUB_HELPER) == 1:
        io.open(p, "w", encoding="utf-8", newline="\n").write(s.replace(STUB_HELPER, "").lstrip("\n"))
        print("stripped the duplicate stub helper")
    elif s.count(STUB_HELPER) == 0:
        print("note: stub helper was already absent")
    else:
        sys.exit("stub helper occurs %d times - unexpected" % s.count(STUB_HELPER))

    if args.label:
        p2 = os.path.join("gen", "cpp_impl.txt")
        t = io.open(p2, encoding="utf-8").read()
        old = "// Vulkan 1.0 core completion batch (see docs/vulkan-progress.md)"
        if t.count(old) == 1:
            t = t.replace(old, args.label)
        elif args.label not in t:
            sys.exit("cannot label the impl section (banner text changed)")
        io.open(p2, "w", encoding="utf-8", newline="\n").write(t)

    # every helper the batch calls must be defined here or already in the target -
    # otherwise the functions compile to C3861 and the missing piece is 500 lines away
    mod = importlib.util.module_from_spec(
        importlib.util.spec_from_file_location("mod", args.module))
    importlib.util.spec_from_file_location("mod", args.module).loader.exec_module(mod)
    fragment_text = io.open(os.path.join("gen", "cpp_impl.txt"), encoding="utf-8").read()
    cpp_path = os.path.join(os.path.dirname(HERE), "..", "project", "src", "ExternalInterface.cpp")
    target_text = io.open(cpp_path, encoding="utf-8-sig", errors="replace").read()
    hay = fragment_text + "\n" + target_text + "\n" + mod.EXTRA_HELPERS
    called = {n for f in mod.FUNCS for n in HELPER_CALL_RE.findall(f["body"])}
    undefined = sorted(n for n in called
                       if not re.search(r"(?:^|[\s\*&])%s[ \t]*\(" % re.escape(n), hay)
                       or not re.search(DEFN_RE_TMPL % re.escape(n), hay))
    if undefined:
        sys.exit("%s calls helper(s) with no definition here: %s"
                 % (args.module, ", ".join(undefined)))
    print("helper coverage: %d helper name(s) referenced, all defined" % len(called))

    kept, dropped = drop_already_defined_helpers(os.path.join("gen", "cpp_impl.txt"), target_text)
    if dropped:
        print("skipped %d helper definition(s) already in the target: %s"
              % (len(dropped), ", ".join(sorted(dropped)[:4])))
    elif kept:
        print("inserting %d new helper definition(s)" % len(kept))

    # sanity: the fragment must not carry markers left over from the template
    for f in ("cpp_impl.txt", "cpp_stub.txt", "hx_decl.txt"):
        txt = io.open(os.path.join("gen", f), encoding="utf-8").read()
        if "__HOISTED__" in txt or "__NULL__" in txt:
            sys.exit("%s still has generator placeholders" % f)

    r = subprocess.run([PY, "vk_splice.py"], capture_output=True, text=True, encoding="utf-8")
    print(r.stdout[-1600:])
    if r.returncode != 0:
        print(r.stderr[-2000:])
        sys.exit("splice failed")


if __name__ == "__main__":
    main()
