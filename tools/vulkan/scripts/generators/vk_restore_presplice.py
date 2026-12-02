"""Restore the pre-splice baseline.

The first batch-18 splice duplicated all 154 functions that batch 17 already provides
(batch 18 was generated from the whole extension set, not the remainder). The
pre-splice snapshot taken by vk_splice.py is exactly the state before that mistake -
392 functions, one stub, the count fix in place - so it is the clean baseline to
rebuild from.
"""

import io
import os
import shutil

ROOT = r"D:\Lime-8.4.0-preview"
PRE = os.path.join(ROOT, ".workbuddy", "backup", "pre-splice")

targets = [os.path.join(ROOT, "project", "src", "ExternalInterface.cpp"),
           os.path.join(ROOT, "src", "lime", "_internal", "backend", "native", "NativeCFFI.hx")]

for t in targets:
    src = os.path.join(PRE, os.path.basename(t))
    if not os.path.exists(src):
        raise SystemExit("missing snapshot: %s" % src)
    shutil.copy2(src, t)
    print("restored %s (%d bytes)" % (t, os.path.getsize(t)))

cpp = io.open(targets[0], encoding="utf-8-sig", errors="replace").read()
assert io.open(targets[0], "rb").read(3) == b"\xef\xbb\xbf", "BOM lost"
print("restored baseline has %d count-clamp lines, stub copies: %d"
      % (cpp.count("Clamped = (uint32_t)"), cpp.count("HLLimeVulkanUnavailableArray () {")))
