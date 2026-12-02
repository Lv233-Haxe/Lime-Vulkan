"""Apply the count-clamping fix to the stored vk_batch17.py module.

The generator was later improved in other ways too (array value buffers are sized from
the clamped count), and re-emitting the module from the current generator would make it
diverge from what is already spliced into ExternalInterface.cpp. So instead of
regenerating, apply exactly the one transform that was applied to the cpp - then the
module and the cpp stay line-for-line identical.
"""

import importlib.util
import io
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

DECL = re.compile(r"^(\t*)uint32_t (\w+Clamped) = \(uint32_t\)\(packed(\w+)\.size \(\) / (\d+)\);$")
TIGHTEN = re.compile(r"^\t*if \(\(uint32_t\)(\w+)In < \1Clamped\) \1Clamped = \(uint32_t\)\1In;$")


def fix_body(body):
    lines = body.split("\n")
    out = []
    seen = set()
    changed = 0
    i = 0
    while i < len(lines):
        m = DECL.match(lines[i])
        if m and i + 1 < len(lines):
            t = TIGHTEN.match(lines[i + 1])
            if t and t.group(1) == m.group(2)[:-len("Clamped")]:
                indent, local, var, slots = m.group(1), m.group(2), m.group(3), m.group(4)
                size_expr = "packed%s.size () / %s" % (var, slots)
                if local in seen:
                    out.append("%sif (%s > (%s)) %s = (uint32_t)(%s);"
                               % (indent, local, size_expr, local, size_expr))
                else:
                    seen.add(local)
                    out.append("%suint32_t %s = (uint32_t)%sIn;" % (indent, local, t.group(1)))
                    out.append("%sif (%s > (%s)) %s = (uint32_t)(%s);"
                               % (indent, local, size_expr, local, size_expr))
                changed += 1
                i += 2
                continue
        out.append(lines[i])
        i += 1
    return "\n".join(out), changed


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


if os.path.exists("_b17_old.py"):
    mod = load("b17old", "_b17_old.py")
else:
    mod = load("b17", "vk_batch17.py")

total = 0
funcs = []
for f in mod.FUNCS:
    body, n = fix_body(f["body"])
    total += n
    funcs.append(dict(f, body=body))

with io.open("vk_batch17.py", "w", encoding="utf-8", newline="\n") as fh:
    fh.write('"""Batch generated from vk.xml by vk_gen_from_xml.py - do not hand-edit."""\n\n')
    fh.write("FUNCS = [\n")
    for m in funcs:
        fh.write("    dict(\n        name=%r,\n        kind=%r,\n        hdr=%r,\n        params=%r,\n        body=%r,\n    ),\n"
                 % (m["name"], m["kind"], m["hdr"], m["params"], m["body"]))
    fh.write(']\n\nEXTRA_HELPERS = ""\n')
print("vk_batch17.py rewritten: %d functions, %d count blocks fixed" % (len(funcs), total))
