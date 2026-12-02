#!/usr/bin/env python3
"""Lime Vulkan CFFI consistency validator.

Checks that every lime_vk_* function is complete across all four NativeCFFI.hx
sections plus the three C++ spots (neko decl, HL_PRIM decl, registrations), and
that the _loadPrime signature string matches the C++ neko-style function exactly.

Usage:
    python vk_validate.py [--root D:/Lime-8.4.0-preview] [--json out.json]
"""

import argparse
import json
import os
import re
import sys

# ---------- helpers ----------

def read(path):
    # utf-8-sig, not utf-8: ExternalInterface.cpp starts with a UTF-8 BOM (needed
    # by MSVC when the file holds non-ASCII comments). Stripping it keeps line 1
    # anchors such as `#ifndef STATIC_LINK` matchable.
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def collapse(text):
    """Collapse all whitespace so multi-line statements become single-line."""
    return re.sub(r"\s+", " ", text)


# ---------- Haxe: @:cffi declarations ----------

CFFI_DECL_RE = re.compile(
    r"@:cffi\s+private\s+static\s+function\s+(lime_vk_\w+)\s*\(([^)]*)\)\s*:\s*(\w+)"
)


def parse_cffi_decls(text):
    """name -> (params, ret). Params kept as raw type list."""
    out = {}
    for m in CFFI_DECL_RE.finditer(text):
        name = m.group(1)
        raw = m.group(2).strip()
        params = []
        if raw:
            for p in raw.split(","):
                p = p.strip()
                if not p:
                    continue
                params.append(p.split(":")[-1].strip() if ":" in p else p)
        out[name] = (params, m.group(3))
    return out


# ---------- Haxe: cpp.Callable + _loadPrime ----------

CALLABLE_RE = re.compile(
    r"private\s+static\s+var\s+(lime_vk_\w+)\s*=\s*new\s+cpp\.Callable<([^;]+?)>"
    r"\(\s*cpp\.Prime\._loadPrime\(\s*\"lime\"\s*,\s*\"(\w+)\"\s*,\s*\"([^\"]*)\"",
    re.S,
)

HAXE_TYPE_MAP = {
    "cpp.Object": "o",
    "cpp.Void": "v",
    "Void": "",  # Void as a *parameter* type means "no arguments" (Void->T)
    "Int": "i",
    "Bool": "b",
    "Float": "d",
    "String": "s",
    "Dynamic": "o",
}


def decode_callable_type(t):
    """cpp.Object->Int->Bool  ->  ('oib', 'i') i.e. (full sig, param part)"""
    parts = [p.strip() for p in t.split("->")]
    if not parts:
        return "", ""
    chars = []
    for p in parts:
        chars.append(HAXE_TYPE_MAP.get(p, "?"))
    full = "".join(chars)
    # last element is the return char
    ret = chars[-1] if chars else ""
    params = "".join(chars[:-1])
    return params, ret, full


def parse_callables(text):
    out = {}
    for m in CALLABLE_RE.finditer(text):
        var, ctype, prime_name, sig = m.group(1), m.group(2).strip(), m.group(3), m.group(4)
        params, ret, full = decode_callable_type(ctype)
        out[var] = {
            "type": ctype,
            "prime_name": prime_name,
            "sig": sig,
            "derived": full,
            "params": params,
            "ret": ret,
        }
    return out


# ---------- Haxe: @:hlNative placeholders ----------

HLNATIVE_RE = re.compile(
    r'@:hlNative\("lime"\s*,\s*"(hl_vk_\w+)"\)\s+private\s+static\s+function\s+(\w+)\s*\(([^)]*)\)\s*:\s*(\w+)'
)


def parse_hlnative(text):
    return {m.group(2): m.group(1) for m in HLNATIVE_RE.finditer(text)}


# ---------- C++: neko-style + HL_PRIM ----------

CPP_SCALAR = {
    "value": "o",
    "int": "i",
    "bool": "b",
    "double": "d",
    "float": "d",
    "HxString": "s",
    "vbyte *": "o",
    "void": "v",
    "vdynamic*": "o",
}

NEKO_DEF_RE = re.compile(
    r"(?:^|\n)\t(?!HL_)(\w[\w\s\*]*?)\s+(lime_vk_\w+)\s*\(([^)]*)\)\s*\{"
)


def parse_neko_defs(text):
    """name -> (cpp_ret, [cpp_param_types], derived_sig) for neko-style functions."""
    out = {}
    for m in NEKO_DEF_RE.finditer(text):
        ret_cpp = m.group(1).strip()
        name = m.group(2)
        raw = m.group(3).strip()
        ptypes = []
        if raw:
            for p in raw.split(","):
                p = p.strip()
                if not p:
                    continue
                # drop the parameter name (last token), keep the type
                toks = p.split()
                ptype = " ".join(toks[:-1]) if len(toks) > 1 else toks[0]
                ptypes.append(ptype)
        out[name] = {
            "ret_cpp": ret_cpp,
            "param_cpp": ptypes,
            "sig": "".join(CPP_SCALAR.get(t, "?") for t in ptypes)
            + CPP_SCALAR.get(ret_cpp, "?"),
        }
    return out


HL_PRIM_RE = re.compile(
    r"HL_PRIM\s+([\w\*\s]+?)\s+HL_NAME\((hl_vk_\w+)\)\s*\(([^)]*)\)\s*\{"
)


def parse_hl_prims(text):
    out = {}
    for m in HL_PRIM_RE.finditer(text):
        name = m.group(2)
        # derive Haxe-side name
        haxe_name = "lime_" + name[len("hl_"):] if name.startswith("hl_vk_") else name
        out[haxe_name] = {"ret_cpp": m.group(1).strip()}
    return out


PRIME_REG_RE = re.compile(r"DEFINE_PRIME(\d+)(v?)\s*\(\s*(lime_vk_\w+)\s*\)\s*;")


def parse_prime_regs(text):
    out = {}
    for m in PRIME_REG_RE.finditer(text):
        out[m.group(3)] = {"argc": int(m.group(1)), "ret_void": m.group(2) == "v"}
    return out


HLPRIM_REG_RE = re.compile(r"DEFINE_HL_PRIM\s*\(([^)]*)\)\s*;")


def parse_hlprim_regs(text):
    out = {}
    for m in HLPRIM_REG_RE.finditer(text):
        body = m.group(1)
        mm = re.search(r"\bhl_vk_\w+", body)
        if not mm:
            continue
        out["lime_" + mm.group(0)[len("hl_"):]] = body.strip()
    return out


# ---------- C++: local PFN resolution (link-safety) ----------

FUNC_DEF_RE = re.compile(
    r"^\t(?:(?:value|bool|void|double|int)\s+lime_vk_\w+|HL_PRIM\s+[\w\*\s]+?HL_NAME\(hl_vk_\w+\))"
)


def strip_cpp_literals(text):
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r'"(\\.|[^"\\])*"', '""', text)
    return text


def check_local_pfn_decls(cpp_text):
    """Every `vkXxx(...)` call inside a lime_vk_*/hl_vk_* body must be backed by a
    local `PFN_vkXxx vkXxx = ...` declaration.

    Lime never links libvulkan statically, so a bare global call such as
    `vkGetInstanceProcAddr (instance, ...)` becomes an unresolved external at
    link time (LNK2019 / undefined reference). This check catches that class of
    bug without compiling.
    """
    src = strip_cpp_literals(cpp_text)
    lines = src.split("\n")
    issues = []

    i = 0
    while i < len(lines):
        if not FUNC_DEF_RE.match(lines[i]):
            i += 1
            continue
        # brace-match the body
        depth, j, body = 0, i, []
        while j < len(lines):
            depth += lines[j].count("{") - lines[j].count("}")
            body.append(lines[j])
            if depth == 0 and j > i:
                break
            j += 1
        text = "\n".join(body)
        declared = set(re.findall(r"PFN_vk\w+\s+(vk\w+)\s*=", text))
        called = set(re.findall(r"(?<![\w>.])(vk[A-Z]\w*)\s*\(", text))
        undeclared = called - declared
        if undeclared:
            issues.append((i + 1, lines[i].strip()[:70], sorted(undeclared)))
        i = j + 1
    return issues


# A definition is "<type> NAME (" at the start of a line. Two gotchas:
#   * `\s+` would happily swallow newlines and let `return Foo (` masquerade as a
#     declaration, so only [ \t]+ is allowed between type and name;
#   * statement keywords ("return", "if", ...) are rejected as the type, for the
#     same reason.
_DEFN_LEAD = (r"(?:^|\n)[ \t]*(?:static[ \t]+|inline[ \t]+)?"
              r"(?!(?:return|if|for|while|switch|else|do|case|sizeof|throw|new|delete|using|namespace|typedef)[ \t])"
              r"[A-Za-z_][\w:<>, \*&]*?[ \t]+%s[ \t]*\(")
DEFN_RE_TMPL = _DEFN_LEAD

# helper families owned by this file - a call to one of these that has no
# definition anywhere in ExternalInterface.cpp is a typo, not a missing include
HELPER_CALL_RE = re.compile(
    r"(?<![\w.:>])((?:HL)?(?:Create|Get|Read|Make|Fill|Combine|Normalize|Encode|Decode|Copy|Alloc)"
    r"[A-Za-z0-9_]*)\s*\("
)

# platform / CRT / std calls that share those prefixes but live outside this file
HELPER_EXTERN_OK = {
    "GetProcAddress", "GetModuleHandle", "CopyMemory", "FillMemory",
}


def check_helper_calls(cpp_text):
    """Every Lime helper called from a lime_vk_*/hl_vk_* body must be defined here.

    The helper naming is NOT uniform, which is exactly how this bug class happens:

        GetHLVulkanIntVector        <- "HL" is an infix after "Get"
        HLCreateVulkanHandleValue   <- "HL" is a prefix before "Create"

    Get the pattern wrong and you write `CreateHLVulkanHandleValue`, which does
    not exist; MSVC reports it as C3861. This check catches it without compiling.
    """
    src = strip_cpp_literals(cpp_text)
    lines = src.split("\n")
    issues = []

    i = 0
    while i < len(lines):
        if not FUNC_DEF_RE.match(lines[i]):
            i += 1
            continue
        depth, j, body = 0, i, []
        while j < len(lines):
            depth += lines[j].count("{") - lines[j].count("}")
            body.append(lines[j])
            if depth == 0 and j > i:
                break
            j += 1
        text = "\n".join(body)
        called = set(HELPER_CALL_RE.findall(text)) - HELPER_EXTERN_OK
        if called:
            whole = strip_cpp_literals(cpp_text)
            missing = sorted(n for n in called
                             if not re.search(DEFN_RE_TMPL % re.escape(n), whole))
            if missing:
                issues.append((i + 1, lines[i].strip()[:70], missing))
        i = j + 1
    return issues


# ---------- pointer-shaped parameters must not travel by value ----------

POINTER_NAME_RE = re.compile(r"^p[A-Z]")
NEKO_SIG_RE = re.compile(
    r"\n\t(?:bool|value|void|int|double|hl_varray\*) lime_vk_(\w+) \(value window([^)]*)\)", re.S)


def check_pointer_named_scalars(cpp_text):
    """A parameter named `pFoo` is a pointer in every Vulkan prototype.

    If it arrives as a plain `int`, the generated call hands the driver an integer
    where it expects an address: MSVC C2664 "cannot convert from 'VkSampleMask' to
    'const VkSampleMask *'". The rule is a naming convention, but a very reliable one -
    965 generated definitions contain zero counter-examples - and it is independent of
    the registry, so it also guards hand-written batches.
    """
    src = strip_cpp_literals(cpp_text)
    out = []
    for m in NEKO_SIG_RE.finditer(src):
        name, params = m.group(1), m.group(2)
        for p in params.split(","):
            bits = p.split()
            if len(bits) >= 2 and bits[0] == "int" and POINTER_NAME_RE.match(bits[-1]):
                # real offset, so the neko and HL definitions report their own lines
                line = src.count("\n", 0, m.start()) + 1
                out.append((line, name, bits[-1]))
    return out


# ---------- header-derived PFN return types ----------

PFN_TYPEDEF_RE = re.compile(r"typedef\s+([A-Za-z_][\w\* ]*?)\s*\(\s*VKAPI_PTR\s*\*\s*(PFN_vk\w+)\s*\)")


def load_pfn_return_types(header_path):
    """name -> declared return type, from the Vulkan header's PFN typedefs."""
    if not header_path or not os.path.exists(header_path):
        return None
    with open(header_path, "r", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    return {m.group(2): m.group(1).strip() for m in PFN_TYPEDEF_RE.finditer(text)}


def default_header_path():
    sdk = os.environ.get("VULKAN_SDK")
    if sdk:
        return os.path.join(sdk, "Include", "vulkan", "vulkan_core.h")
    return r"C://VulkanSDK//1.4.357.0//Include//vulkan//vulkan_core.h"


def check_pfn_return_usage(cpp_text, header_path):
    """A void-returning command must not be used as a value.

    MSVC reports the mismatch as C2440 ("cannot convert from 'void' to 'VkResult'"),
    which is why this check exists: `VkResult r = vkGetDeviceImageSparseMemoryRequirements (...)`
    looks completely reasonable until the compiler disagrees - the maintenance4
    queries are void, the *count/list* queries of the 1.0 family are VkResult, and
    nothing about the call site hints which is which.
    """
    returns = load_pfn_return_types(header_path)
    if not returns:
        return None  # header unavailable -> caller reports it as skipped

    void_names = {n[len("PFN_"):] for n, r in returns.items() if r == "void"}
    src = strip_cpp_literals(cpp_text)
    lines = src.split("\n")
    issues = []

    i = 0
    while i < len(lines):
        if not FUNC_DEF_RE.match(lines[i]):
            i += 1
            continue
        depth, j, body = 0, i, []
        while j < len(lines):
            depth += lines[j].count("{") - lines[j].count("}")
            body.append(lines[j])
            if depth == 0 and j > i:
                break
            j += 1
        text = "\n".join(body)
        hits = []
        for m in re.finditer(r"(?<![\w.])(vk[A-Z]\w*)\s*\(", text):
            name = m.group(1)
            if name not in void_names:
                continue
            before = text[max(0, m.start() - 24):m.start()]
            if re.search(r"(=|return|!|&&|\|\|)\s*$", before):
                line = i + text.count("\n", 0, m.start()) + 1
                hits.append((line, name))
        if hits:
            issues.append((i + 1, lines[i].strip()[:70], hits))
        i = j + 1
    return issues


# ---------- duplicate definitions ----------

DEF_ANY_RE = re.compile(
    r"(?:^|\n)[ \t]*(?:static[ \t]+)?(?:inline[ \t]+)?"
    r"(?!(?:return|if|for|while|switch|else|do|case|sizeof|throw|new|delete|using|"
    r"namespace|typedef|define|ifdef|ifndef|endif|else)[ \t])"
    r"[A-Za-z_][\w:<>, \*&]*?[ \t]+(\w+)[ \t]*\(([^;{]*)\)[ \t]*\{")


def branch_paths(src):
    """per-line branch path, from #if / #else / #endif nesting.

    Two copies of a function in mutually exclusive branches (the real body under
    `#ifdef LIME_VULKAN` and the reserved stub under `#else`) are perfectly legal, so
    the definition check compares paths instead of just counting names.
    """
    stack = []
    counter = 0
    paths = []
    for ln in src.split("\n"):
        st = ln.strip()
        if st.startswith("#if"):
            counter += 1
            stack.append("A%d" % counter)
        elif st.startswith("#elif") and stack:
            stack[-1] = "E" + stack[-1][1:]
        elif st.startswith("#else") and stack:
            stack[-1] = "B" + stack[-1][1:]
        elif st.startswith("#endif") and stack:
            stack.pop()
        paths.append(tuple(stack))
    return paths


def check_duplicate_definitions(cpp_text):
    """Same function name defined twice on the same branch path."""
    src = strip_cpp_literals(cpp_text)
    paths = branch_paths(src)
    seen = {}
    for m in DEF_ANY_RE.finditer(src):
        name = m.group(1)
        params = re.sub(r"\s+", " ", m.group(2)).strip()
        line = src.count("\n", 0, m.start()) + 1
        path = paths[line - 1] if line - 1 < len(paths) else ()
        # identical name + identical parameters + same branch = a redefinition.
        # Differing parameters are ordinary overloading; differing branches are the
        # #ifdef LIME_VULKAN / #else pairs.
        seen.setdefault((name, params, path), []).append(line)
    out = {}
    for (name, _params, _path), lines in seen.items():
        if len(lines) > 1:
            out.setdefault(name, []).extend(sorted(lines))
    return out


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    ap.add_argument("--json", default=None)
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--vulkan-header", default=default_header_path(),
                    help="vulkan_core.h used to derive PFN return types")
    args = ap.parse_args()

    root = args.root
    cffi_path = os.path.join(root, "src", "lime", "_internal", "backend", "native", "NativeCFFI.hx")
    cpp_path = os.path.join(root, "project", "src", "ExternalInterface.cpp")

    cffi_text = read(cffi_path)
    cpp_text = read(cpp_path)

    decls = parse_cffi_decls(cffi_text)
    callables = parse_callables(collapse(cffi_text))
    hlnative = parse_hlnative(cffi_text)
    neko = parse_neko_defs(cpp_text)
    hlprims = parse_hl_prims(cpp_text)
    primeregs = parse_prime_regs(cpp_text)
    hlprimregs = parse_hlprim_regs(cpp_text)

    all_names = sorted(set(decls) | set(callables) | set(neko) | set(hlprims))

    problems = []
    rows = []

    for name in all_names:
        issues = []
        if name not in decls:
            issues.append("MISSING @:cffi decl")
        if name not in callables:
            issues.append("MISSING _loadPrime/Callable")
        if name not in neko:
            issues.append("MISSING neko C++ def")
        if name not in hlprims:
            issues.append("MISSING HL_PRIM def")
        if name not in primeregs:
            issues.append("MISSING DEFINE_PRIME*n reg")
        if name not in hlprimregs:
            issues.append("MISSING DEFINE_HL_PRIM reg")
        if name not in hlnative:
            issues.append("MISSING @:hlNative placeholder")

        sig_cpp = neko.get(name, {}).get("sig")
        sig_hx = callables.get(name, {}).get("sig")

        if sig_cpp is not None and sig_hx is not None and sig_cpp != sig_hx:
            issues.append(f"SIG MISMATCH (cpp={sig_cpp!r} haxe={sig_hx!r})")

        # self-consistency: Callable generic type vs signature string
        if name in callables:
            cv = callables[name]
            if cv["derived"] != cv["sig"]:
                issues.append(
                    f"TYPE/SIG MISMATCH (decoded={cv['derived']!r} loadPrime={cv['sig']!r})"
                )
            if cv["prime_name"] != name:
                issues.append(f"prime_name mismatch ({cv['prime_name']} != {name})")

        # DEFINE_PRIME argc vs neko param count (+1 for the window value)
        if name in primeregs and name in neko:
            cpp_argc = len(neko[name]["param_cpp"])
            if primeregs[name]["argc"] != cpp_argc:
                issues.append(
                    f"DEFINE_PRIME argc={primeregs[name]['argc']} but C++ has {cpp_argc} params"
                )
            want_void = neko[name]["ret_cpp"] == "void"
            if primeregs[name]["ret_void"] != want_void:
                issues.append(
                    f"DEFINE_PRIME {'v' if primeregs[name]['ret_void'] else ''} vs C++ ret {neko[name]['ret_cpp']}"
                )

        if issues:
            problems.append((name, issues))
        rows.append({"name": name, "issues": issues, "sig": sig_hx})

    total = len(all_names)
    bad = len(problems)

    pfn_issues = check_local_pfn_decls(cpp_text)
    ret_issues = check_pfn_return_usage(cpp_text, args.vulkan_header)
    dup_defs = check_duplicate_definitions(cpp_text)
    ptr_issues = check_pointer_named_scalars(cpp_text)

    print(f"NativeCFFI.hx : {cffi_path}")
    print(f"ExternalInterface.cpp : {cpp_path}")
    print()
    print(f"lime_vk_* functions found : {total}")
    print(f"  @:cffi decls            : {len(decls)}")
    print(f"  _loadPrime/Callable     : {len(callables)}")
    print(f"  @:hlNative placeholders : {len(hlnative)}")
    print(f"  C++ neko defs           : {len(neko)}")
    print(f"  C++ HL_PRIM defs        : {len(hlprims)}")
    print(f"  DEFINE_PRIME regs       : {len(primeregs)}")
    print(f"  DEFINE_HL_PRIM regs     : {len(hlprimregs)}")
    print()

    if problems:
        print(f"!! {bad} function(s) with problems:")
        for name, issues in problems:
            print(f"  {name}")
            for i in issues:
                print(f"      - {i}")
    else:
        print("OK: all functions complete across every section, signatures consistent.")

    print()
    if pfn_issues:
        print(f"!! {len(pfn_issues)} C++ body/bodies call a Vulkan symbol with no local PFN declaration")
        print("   (these become unresolved externals at link time: LNK2019 / undefined reference):")
        for line, sig, syms in pfn_issues:
            print(f"  line {line}: {sig}")
            for s in syms:
                print(f"      - {s}()")
    else:
        print("OK: every Vk* call inside a lime_vk_*/hl_vk_* body resolves to a local PFN variable.")

    print()
    helper_issues = check_helper_calls(cpp_text)
    if helper_issues:
        print(f"!! {len(helper_issues)} C++ body/bodies call a Lime helper that is not defined in this file")
        print("   (MSVC reports these as C3861 'identifier not found'; the helper naming",
              "is asymmetric: GetHLVulkan* vs HLCreateVulkan*)")
        for line, sig, names in helper_issues:
            print(f"  line {line}: {sig}")
            for n in names:
                print(f"      - {n}()")
    else:
        print("OK: every Lime helper called from a lime_vk_*/hl_vk_* body is defined here.")

    print()
    if ret_issues is None:
        print("SKIP: PFN return-type usage (vulkan_core.h not found at %s)" % args.vulkan_header)
    elif ret_issues:
        print(f"!! {len(ret_issues)} body/bodies use a void-returning Vulkan command as a value")
        print("   (MSVC: C2440 'cannot convert from void to VkResult')")
        for line, sig, hits in ret_issues:
            print(f"  line {line}: {sig}")
            for hline, name in hits:
                print(f"      - line {hline}: {name}() returns void")
    else:
        print("OK: no void-returning Vulkan command is used as a value.")

    print()
    print()
    if ptr_issues:
        print(f"!! {len(ptr_issues)} pointer-shaped parameter(s) declared as a plain int")
        print("   (the call passes a value where the driver wants an address: C2664)")
        for line, name, param in ptr_issues:
            print(f"  line {line}: {name}: {param}")
    else:
        print("OK: no pointer-shaped parameter is declared as a plain int.")

    print()
    if dup_defs:
        print(f"!! {len(dup_defs)} name(s) defined more than once in this file")
        print("   (MSVC: C2084 'function already has a body')")
        for name, lines in sorted(dup_defs.items()):
            print(f"  {name}: lines {', '.join(str(x) for x in lines)}")
    else:
        print("OK: every function name is defined exactly once.")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "total": total,
                    "problems": {n: i for n, i in problems},
                    "unresolved_pfn_calls": [
                        {"line": ln, "signature": sig, "symbols": syms} for ln, sig, syms in pfn_issues
                    ],
                    "rows": rows,
                    "neko_sigs": {k: v["sig"] for k, v in neko.items()},
                    "haxe_sigs": {k: v["sig"] for k, v in callables.items()},
                    "hlprim_regs": hlprimregs,
                },
                f,
                indent=1,
            )
        print(f"\nJSON written to {args.json}")

    # every actionable face has to reach the status: reporting a problem and still
    # exiting 0 is how a "gate" becomes decoration
    return 1 if (problems or pfn_issues or helper_issues or ret_issues
                  or dup_defs or ptr_issues) else 0


if __name__ == "__main__":
    sys.exit(main())
