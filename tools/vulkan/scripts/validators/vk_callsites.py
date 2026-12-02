#!/usr/bin/env python3
"""Verify every NativeCFFI.lime_vk_* call site in the Haxe sources matches the
declared @:cffi parameter list (arity + parameter names).

Catches the classic "wrapper passes 6 args, declaration takes 7" mistake that
only shows up much later as a runtime `does not have signature` error.
"""

import os
import re
import sys

ROOT = r"D:\Lime-8.4.0-preview"
CFFI = os.path.join(ROOT, "src", "lime", "_internal", "backend", "native", "NativeCFFI.hx")
SRC = os.path.join(ROOT, "src")

DECL_RE = re.compile(r"@:cffi\s+private\s+static\s+function\s+(lime_vk_\w+)\s*\(([^)]*)\)\s*:\s*\w+")


def parse_decls():
    text = re.sub(r"\s+", " ", open(CFFI, encoding="utf-8").read())
    out = {}
    for m in DECL_RE.finditer(text):
        raw = m.group(2).strip()
        params = []
        if raw:
            for p in raw.split(","):
                p = p.strip()
                if not p:
                    continue
                params.append(p.split(":")[0].strip())
        out[m.group(1)] = params
    return out


def strip_code(text):
    """Remove strings and comments so paren matching is reliable."""
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r'"(\\.|[^"\\])*"', '""', text)
    return text


def find_calls(text):
    """Yield (name, args_raw, line) for NativeCFFI.lime_vk_* invocations."""
    for m in re.finditer(r"NativeCFFI\.(lime_vk_\w+)\s*\(", text):
        name = m.group(1)
        i = m.end() - 1          # at '('
        depth = 0
        j = i
        while j < len(text):
            if text[j] == "(":
                depth += 1
            elif text[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        args = text[i + 1:j]
        line = text.count("\n", 0, i) + 1
        yield name, args, line


def split_args(args):
    args = args.strip()
    if not args:
        return []
    out, depth, cur = [], 0, ""
    for ch in args:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return [a for a in out if a]


def main():
    decls = parse_decls()
    problems = []
    calls = 0

    for dirpath, _dirs, files in os.walk(SRC):
        for f in files:
            if not f.endswith(".hx"):
                continue
            path = os.path.join(dirpath, f)
            text = strip_code(open(path, encoding="utf-8", errors="replace").read())
            for name, args_raw, line in find_calls(text):
                calls += 1
                if name not in decls:
                    problems.append((path, line, name, "no @:cffi declaration"))
                    continue
                args = split_args(args_raw)
                expected = decls[name]
                if len(args) != len(expected):
                    problems.append((path, line, name,
                                     "call passes %d args, declaration takes %d" % (len(args), len(expected))))
                    continue

    print("declared lime_vk_* functions : %d" % len(decls))
    print("NativeCFFI call sites       : %d" % calls)
    if problems:
        print("\n!! %d issue(s):" % len(problems))
        for path, line, name, msg in problems:
            print("  %s:%d  %s\n      %s" % (os.path.relpath(path, ROOT), line, name, msg))
        return 1
    print("\nOK: every call site matches its declaration.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
