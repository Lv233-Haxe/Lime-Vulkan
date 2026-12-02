#!/usr/bin/env python3
"""Fix / detect unqualified instance-field access inside `static function`.

A Haxe `static function` has no `this`, so an instance field must be written
with an explicit object prefix:

    obj.field = ...;          // valid
    field = ...;              // "Cannot access field in static function"

The same expression is perfectly legal inside an *instance* method, where
`this` is implicit. So this pass is scope-aware: it tracks brace depth and the
enclosing function declaration, and only rewrites lines that sit directly in a
`static function` body. `private function __load(data)` style helpers are left
alone.

Rewrite performed:

    var vKPhysicalDeviceVulkan11Features = new VKPhysicalDeviceVulkan11Features();
    storageBuffer16BitAccess = VKFeatureWords.flag (words, 0);
    ->
    vKPhysicalDeviceVulkan11Features.storageBuffer16BitAccess = VKFeatureWords.flag (words, 0);

Usage:
    python vk_fix_static_field_access.py                 # dry run
    python vk_fix_static_field_access.py --apply         # rewrite in place
    python vk_fix_static_field_access.py --apply --dirs  # also scan extra roots
"""

import os
import re
import sys

ROOT = r"D:\Lime-8.4.0-preview"
SCAN_DIRS = [
    os.path.join(ROOT, "src", "lime", "graphics", "vulkan"),
    os.path.join(ROOT, "src", "lime", "graphics"),
]
EXTRA_DIRS = [
    os.path.join(ROOT, "tests", "vulkan-smoke", "Source"),
]

APPLY = "--apply" in sys.argv

FUNC_RE = re.compile(r"^\t(?:public\s+|private\s+)?(static\s+)?(?:inline\s+)?function\s+(\w+)")
FIELD_DECL_RE = re.compile(r"^\t(?:@:isVar\s+)?public\s+var\s+([A-Za-z_]\w*)", re.M)
ASSIGN_RE = re.compile(r"^\t\t([A-Za-z_]\w*) = (.+)$")
LOCAL_NEW_RE = re.compile(r"^\t\tvar (\w+) = new ([\w.]+)\(\);")


def enclosing_functions(lines):
    """Yield `(line_index, (name, is_static, body_open_depth, body_open_line))`.

    Tracks brace depth and keeps a stack of open function bodies tagged with
    the depth at which the body opened, so a closing brace knows which entry it
    terminates. `body_open_line` makes the entry a unique per-function key,
    which callers use to scope their own per-function symbol tables.
    """
    depth = 0
    stack = []          # [(name, is_static, body_open_depth, body_open_line)]
    pending = None

    for i, line in enumerate(lines):
        m = FUNC_RE.match(line)
        if m:
            pending = (m.group(2), bool(m.group(1)))

        for ch in line:
            if ch == "{":
                if pending is not None:
                    stack.append((pending[0], pending[1], depth, i))
                    pending = None
                depth += 1
            elif ch == "}":
                depth -= 1
                if stack and stack[-1][2] == depth:
                    stack.pop()

        yield i, (stack[-1] if stack else (None, False, -1, -1))


def fix_file(path, apply):
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    lines = src.split("\n")

    fields = set(FIELD_DECL_RE.findall(src))
    if not fields:
        return 0, []

    # Which local holds the freshly constructed object inside the static body?
    varnames = {}
    for i, (name, is_static, _d, _l) in enclosing_functions(lines):
        if not is_static:
            continue
        m = LOCAL_NEW_RE.match(lines[i])
        if m:
            varnames.setdefault(name, m.group(1))

    changes = []
    out = list(lines)
    for i, (name, is_static, _d, _l) in enclosing_functions(lines):
        if not is_static or name is None:
            continue
        m = ASSIGN_RE.match(lines[i])
        if not m or m.group(1) not in fields:
            continue
        var = varnames.get(name)
        if var is None:
            changes.append((i + 1, lines[i], "<no local `new` found - needs manual fix>"))
            continue
        new = "\t\t%s.%s = %s" % (var, m.group(1), m.group(2))
        out[i] = new
        changes.append((i + 1, lines[i], new))

    if changes and apply:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(out))

    return len(changes), changes


def main():
    dirs = list(SCAN_DIRS)
    if "--dirs" in sys.argv:
        dirs += EXTRA_DIRS

    seen = set()
    total_files = 0
    total_lines = 0

    for d in dirs:
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            path = os.path.join(d, f)
            if not f.endswith(".hx") or os.path.normcase(path) in seen:
                continue
            seen.add(os.path.normcase(path))

            n, changes = fix_file(path, APPLY)
            if not n:
                continue
            total_files += 1
            total_lines += n
            print("%s  (%d line%s)" % (os.path.relpath(path, ROOT), n, "" if n == 1 else "s"))
            for ln, old, new in changes[:3]:
                print("    %-5d %s" % (ln, new.strip()[:110]))
            if n > 3:
                print("    ... %d more" % (n - 3))

    print("")
    print("scanned %d .hx files" % len(seen))
    print("TOTAL: %d file(s) / %d line(s) %s"
          % (total_files, total_lines, "" if APPLY else "(dry run - pass --apply to rewrite)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
