#!/usr/bin/env python3
"""Report the preprocessor nesting structure of ExternalInterface.cpp."""
import re
import sys

PATH = r"D:\Lime-8.4.0-preview\project\src\ExternalInterface.cpp"

# utf-8-sig: ExternalInterface.cpp carries a UTF-8 BOM (required so MSVC parses
# its non-ASCII comments under a cp936/cp1252 default codepage). The BOM would
# otherwise prefix line 1 and hide the file's opening `#ifndef` from the pairing
# scan below.
lines = open(PATH, encoding="utf-8-sig", errors="replace").read().split("\n")

DIRECTIVE = re.compile(r"^(\s*)#\s*(ifdef|ifndef|if|elif|else|endif)\b(.*)$")

stack = []
print(f"{'line':>7}  {'depth':>5}  directive")
for i, line in enumerate(lines, 1):
    m = DIRECTIVE.match(line)
    if not m:
        continue
    indent, kind, rest = m.group(1), m.group(2), m.group(3).strip()
    col = len(indent)
    if kind in ("ifdef", "ifndef", "if"):
        stack.append((i, col, kind, rest))
        if col == 0:
            print(f"{i:>7}  {len(stack):>5}  {kind} {rest}   [col0 OPEN]")
    elif kind == "elif":
        if col == 0:
            print(f"{i:>7}  {len(stack):>5}  elif {rest}")
    elif kind == "else":
        if col == 0:
            opener = stack[-1][0] if stack else -1
            print(f"{i:>7}  {len(stack):>5}  else                    -> pairs with #{opener} ({stack[-1][3] if stack else '?'})")
    elif kind == "endif":
        if stack:
            o = stack.pop()
            if col == 0:
                print(f"{i:>7}  {len(stack):>5}  endif                   -> closes #{o[0]}")
        else:
            print(f"{i:>7}  ???  UNMATCHED endif")

print()
print(f"unclosed at EOF: {len(stack)} -> {stack}")
