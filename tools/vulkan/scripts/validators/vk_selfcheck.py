#!/usr/bin/env python3
"""Structural self-check for a generated batch module (vk_batchN.py).

The generator now does real work (out-parameters, string members, float bit
patterns), so "it produced a file" is not evidence that it produced a *valid* file.
This check reads one batch module and proves the properties that matter, without a
compiler:

  1. no leftover generator placeholders
  2. only the three legal `vk_gen` markers survive (%%N%% / %%A%% / %%H%%)
  3. braces balance
  4. every `packed<X>` / loop `index` / `outData` the body uses is declared before use
  5. the final Vulkan call passes exactly the number of arguments the Vulkan
     prototype takes - an independent check of the whole argument-assembly logic
     (this is the one that catches a struct string member being appended to the call)
  6. the argument list only mentions things in scope, and repeats nothing
  7. one `uint32_t <name>Clamped = ...` declaration per name (several arrays may share
     a length, and a second declaration does not compile)
  8. parameter names are unique, the count stays inside DEFINE_PRIME16, and every
     logical type has a known CFFI mapping
  9. an `array`-kind body really returns through the flat int-vector helper

Usage: python vk_selfcheck.py vk_batch18.py [--xml <vk.xml>]
"""

import argparse
import importlib.util
import os
import re
import sys

KNOWN_MARKERS = ("%%N%%", "%%A%%", "%%H%%")
# byte-buffer placeholders are expanded later, by vk_gen.py (BYTES_EXPR): they are
# legal in a batch body, and neutralize to a literal 0 for the argument analysis
BYTES_MARKER_RE = re.compile(r"%%B(?:DECL|PDECL|PTR|LEN):\w+%%")
PROLOGUE = {"targetWindow", "instance", "device", "physicalDevice", "vkGetInstanceProcAddr",
            "window", "lastVKError", "CombineVulkanHandle"}
LOGICAL_TYPES = {"value", "int", "bool", "double", "HxString", "bytes"}
PARAM_LIMIT = 15                                     # DEFINE_PRIME16 with the window


def load(path):
    spec = importlib.util.spec_from_file_location("batchmod", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.FUNCS


def declared_names(body):
    """Identifiers the body introduces through a declaration."""
    names = set()
    for m in re.finditer(r"\b(?:const\s+)?[A-Za-z_][\w:<>,\s\*&]*?\s([A-Za-z_]\w*)\s*[=;(\[]", body):
        names.add(m.group(1))
    for m in re.finditer(r"std::vector<\w+>\s+(\w+)\s*\(", body):
        names.add(m.group(1))
    return names


def last_call(body):
    calls = list(re.finditer(r"(?<![\w.])(vk[A-Z]\w*)\s*\(([^;]*)\);", body))
    return calls[-1] if calls else None


def count_top_level_args(arg_text):
    """Comma count at parenthesis depth 0, plus one."""
    if not arg_text.strip():
        return 0
    depth = 0
    n = 1
    for ch in arg_text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif ch == "," and depth == 0:
            n += 1
    return n


def check(fn, proto_counts):
    bad = []
    body = fn["body"]
    name = fn["name"]
    # byte-buffer placeholders are vk_gen.py's job: neutralize to a literal 0 so the
    # stray-%% and argument-identifier checks below see final-form expressions
    body = BYTES_MARKER_RE.sub("0", body)

    for tok in ("__HOISTED__", "__NULL__", "__ARR__", "__HINT__", "__W__"):
        if tok in body:
            bad.append("leftover placeholder %s" % tok)

    stripped = body
    for k in KNOWN_MARKERS:
        stripped = stripped.replace(k, "")
    if "%%" in stripped:
        bad.append("stray '%%' after removing legal markers")

    if body.count("{") != body.count("}"):
        bad.append("unbalanced braces (%d vs %d)" % (body.count("{"), body.count("}")))

    for v in re.findall(r"\bpacked(\w+)\b", body):
        if ("std::vector<int> packed%s = " % v) not in body:
            bad.append("packed%s used but never declared" % v)

    # only the flat-list indexing form matters: `index` is also a CFFI parameter name
    first_index_use = re.search(r"packed\w+\[index", body)
    if first_index_use:
        decl = body.find("int index = ")
        if decl < 0 or decl > first_index_use.start():
            bad.append("`index` referenced before declaration")

    first_fill = body.find("outData.push_back")
    decl_at = body.find("std::vector<int> outData;")
    if first_fill >= 0 and (decl_at < 0 or decl_at > first_fill):
        bad.append("outData used before it is declared")

    call = last_call(body)
    if call is None:
        bad.append("no final Vulkan call found")
    else:
        arg_text = call.group(2)
        want = proto_counts.get(name)
        if want is not None:
            got = count_top_level_args(arg_text)
            if got != want:
                bad.append("final call passes %d argument(s); %s takes %d"
                           % (got, call.group(1), want))
        declared = declared_names(body)
        declared |= {p[1] for p in fn["params"]} | {p[2] for p in fn["params"]}
        for m in re.finditer(r"(?<![\w.>])([A-Za-z_]\w*)", arg_text):
            ident = m.group(1)
            if ident in PROLOGUE or ident in declared or ident in ("VK_NULL_HANDLE", "nullptr"):
                continue
            if re.match(r"^(Vk|VK_|uint|int|bool|char|void|size_t|float|double|const|std|vector"
                        r"|HANDLE|DWORD|LONG|HWND|HINSTANCE|ANativeWindow)", ident):
                continue
            bad.append("call argument `%s` is not declared in the body" % ident)
        args = [a.strip() for a in arg_text.split(",") if a.strip()]
        dups = sorted({a for a in args if args.count(a) > 1})
        if dups:
            bad.append("duplicate call argument(s): %s" % dups)

    for local in set(re.findall(r"(\w+Clamped) =", body)):
        decls = body.count("uint32_t %s =" % local)
        if decls > 1:
            bad.append("uint32_t %s declared %d times" % (local, decls))

    seen = [p[1] for p in fn["params"]]
    if len(set(seen)) != len(seen):
        bad.append("duplicate CFFI parameter names: %s" % seen)
    if len(seen) > PARAM_LIMIT:
        bad.append("%d CFFI parameters (limit %d)" % (len(seen), PARAM_LIMIT))
    for t, pname, _ in fn["params"]:
        if t not in LOGICAL_TYPES:
            bad.append("unknown logical parameter type %s" % t)
        # a `p` + capital parameter is a pointer in every Vulkan prototype; passing it
        # as an `int` hands the driver a value where it wants an address (C2664).
        # vkCmdSetSampleMaskEXT did exactly that until the plan stopped collapsing
        # pointers without a sibling count into scalars.
        if t == "int" and re.match(r"^p[A-Z]", pname):
            bad.append("pointer-shaped parameter %s is declared as int" % pname)
    if fn["kind"] not in ("obj", "array", "bool", "void"):
        bad.append("unknown kind %s" % fn["kind"])
    if fn["hdr"] not in ("inst", "dev", "inst_dev", "instance", "window"):
        bad.append("unknown hdr %s" % fn["hdr"])

    if fn["kind"] == "array":
        # two legal array returns: a flat int vector (out scalars) or a typed
        # object array helper (struct arrays, e.g. the tool-properties batch)
        if "VulkanIntVectorValue (outData)" not in body \
                and not re.search(r"%%H%%CreateVulkan\w+Array \(", body):
            bad.append("kind=array but the body does not return an array")

    return ["%s: %s" % (name, b) for b in bad]


def load_proto_counts(xml_path):
    """snake(command) -> number of parameters in the Vulkan prototype."""
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("gx", os.path.join(here, "vk_gen_from_xml.py"))
    gx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gx)
    if not xml_path or not os.path.exists(xml_path):
        print("SKIP: argument-count check (%s not found)" % xml_path)
        return {}
    reg = gx.Registry(xml_path)
    return {gx.snake(cn): len(c["params"]) for cn, c in reg.commands.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("batch", nargs="?", default="vk_batch18.py")
    ap.add_argument("--xml", default=os.path.join(os.environ.get("VULKAN_SDK", ""),
                                                  "share", "vulkan", "registry", "vk.xml"))
    args = ap.parse_args()

    funcs = load(args.batch)
    proto_counts = load_proto_counts(args.xml)

    problems = []
    kinds = {}
    for fn in funcs:
        kinds[fn["kind"]] = kinds.get(fn["kind"], 0) + 1
        problems += check(fn, proto_counts)

    print("batch                  : %s" % os.path.basename(args.batch))
    print("functions              : %d" % len(funcs))
    print("kinds                  : %s" % dict(sorted(kinds.items())))
    print("prototype arity checked: %d / %d" % (sum(1 for f in funcs if f["name"] in proto_counts),
                                                len(funcs)))
    print("structural problems    : %d" % len(problems))
    for p in problems[:40]:
        print("   !! %s" % p)
    if len(problems) > 40:
        print("   ... and %d more" % (len(problems) - 40))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
