#!/usr/bin/env python3
"""Re-emit an existing vk_batchN.py from its own command list, with the current generator.

Why this exists: a batch module is the source of truth for a future re-splice, so when
the generator learns something new (a filter, a fixed failure literal, a corrected
argument list) the module has to be replayed - otherwise the spliced code and the
module drift apart and the next regeneration reintroduces the old bug.

Commands that are no longer eligible (platform / provisional extensions, see
`vk_gen_from_xml.py`) are dropped, and the drop is reported.

Usage: python vk_regen_batch.py vk_batch17.py
"""

import importlib.util
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

# helper calls a generated body can make; the names come from the generator's own
# EXTRA_HELPERS block plus the hand-written ones that already live in the cpp
HELPER_CALL_RE = re.compile(
    r"\b((?:HL)?(?:Create|Get|Read|Fill|Combine|Normalize|Encode|Decode|Copy|Alloc|Build)"
    r"[A-Za-z0-9_]*)\s*\(")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ineligible_commands(reg):
    """Commands whose declarations this build cannot see.

    A `platform="win32"` extension lives behind `VK_USE_PLATFORM_WIN32_KHR` and a
    `provisional="true"` one behind `VK_ENABLE_BETA_EXTENSIONS`; neither macro is set,
    so `PFN_vkXxx` and the struct types do not exist (C2065 / C2923).
    """
    drop = {}
    for e in reg.root.findall("extensions/extension"):
        name = e.get("name")
        if "vulkan" not in (e.get("supported") or "").split(",") or e.get("obsoletedby"):
            continue
        if not (e.get("platform") or (e.get("provisional") or "").lower() == "true"):
            continue
        for req in e.findall("require"):
            if req.get("api") not in (None, "vulkan"):
                continue
            for c in req.findall("command"):
                drop[c.get("name")] = name
    return drop


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "vk_batch17.py"
    gx = load("gx", "vk_gen_from_xml.py")
    old = load("old", target)
    reg = gx.Registry(os.path.join(os.environ["VULKAN_SDK"], "share", "vulkan",
                                   "registry", "vk.xml"))
    inv = {gx.snake(cn): cn for cn in reg.commands}
    drop = ineligible_commands(reg)

    mods, skipped = [], []
    for f in old.FUNCS:
        cn = inv.get(f["name"])
        if cn is None:
            skipped.append((f["name"], "no matching command"))
            continue
        if cn in drop:
            skipped.append((f["name"], drop[cn]))
            continue
        ok, why, meta = gx.plan_command(reg, cn)
        if not ok:
            skipped.append((f["name"], why))
            continue
        mods.append(gx.build(cn, meta, reg))

    # Helper text is part of the batch: the out-parameter / string / float rules call
    # into it. Writing an empty literal here removed the definitions from the spliced
    # file while keeping every call ("151 -> 151 function(s)" and 194 dangling calls).
    gen_defined = set(re.findall(r"static[ \t]+[\w:<>, \*&]*?[ \t]+(\w+)[ \t]*\(", gx.EXTRA_HELPERS))
    needed = {n for m in mods for n in HELPER_CALL_RE.findall(m["body"])}
    want_gen = needed & gen_defined
    if want_gen and not gx.EXTRA_HELPERS.strip():
        sys.exit("%s calls %s but the generator no longer defines them"
                 % (target, ", ".join(sorted(want_gen))))
    if want_gen and not old.EXTRA_HELPERS.strip():
        print("   note: %s had lost its helper text - restoring it from the generator" % target)
    helpers = gx.EXTRA_HELPERS if (old.EXTRA_HELPERS.strip() or want_gen) else ""

    with io.open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write('"""Batch generated from vk.xml by vk_gen_from_xml.py - do not hand-edit."""\n\n')
        fh.write("FUNCS = [\n")
        for m in mods:
            fh.write("    dict(\n        name=%r,\n        kind=%r,\n        hdr=%r,\n"
                     "        params=%r,\n        body=%r,\n    ),\n"
                     % (m["name"], m["kind"], m["hdr"], m["params"], m["body"]))
        fh.write("]\n\nEXTRA_HELPERS = %s\n" % repr(helpers))

    print("%s: %d -> %d function(s)" % (target, len(old.FUNCS), len(mods)))
    for name, why in skipped:
        print("   dropped %-46s (%s)" % (name, why))


if __name__ == "__main__":
    main()
