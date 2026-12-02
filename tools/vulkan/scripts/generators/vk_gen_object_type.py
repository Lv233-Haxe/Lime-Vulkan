#!/usr/bin/env python3
"""Regenerate src\\lime\\graphics\\vulkan\\VKObjectType.hx from the Vulkan SDK header.

`vkSetPrivateData` / `vkGetPrivateData` key their payload by `VkObjectType`, so a
caller needs the numeric values; transcribing them by hand is exactly the kind of
thing this project refuses to do, so they are extracted straight from
`vulkan_core.h` instead.

Usage:
    python vk_gen_object_type.py [path-to-vulkan_core.h]
"""

import os
import re
import sys

ROOT = r"D:\Lime-8.4.0-preview"
OUT = os.path.join(ROOT, "src", "lime", "graphics", "vulkan", "VKObjectType.hx")
DEFAULT_HEADER = r"C:\VulkanSDK\1.4.357.0\Include\vulkan\vulkan_core.h"


def parse(header):
    with open(header, encoding="utf-8-sig") as f:
        text = f.read()
    start = text.index("typedef enum VkObjectType {")
    end = text.index("} VkObjectType;", start)
    block = text[start:end]
    entries = []
    # MAX_ENUM carries the 0x7FFFFFFF sentinel; *_BEGIN/END_RANGE alias real members
    for name, value in re.findall(r"(VK_OBJECT_TYPE_[A-Z0-9_]+)\s*=\s*(0x[0-9A-Fa-f]+|[0-9]+)\s*,?", block):
        if name.endswith(("_MAX_ENUM", "_BEGIN_RANGE", "_END_RANGE")):
            continue
        entries.append((name[len("VK_OBJECT_TYPE_"):], int(value, 0)))
    if not entries:
        raise SystemExit("no VK_OBJECT_TYPE_* entries found in %s" % header)
    # the 1.4 header lists a few newer values out of numeric order, so only
    # require that every name/value pair is unique
    assert len(set(entries)) == len(entries), "duplicate VK_OBJECT_TYPE_* entries"
    assert len(set(v for _, v in entries)) == len(entries), "duplicate VK_OBJECT_TYPE_* values"
    return entries


def render(entries):
    lines = [
        "package lime.graphics.vulkan;",
        "",
        "/**",
        "\t`VkObjectType` values, extracted verbatim from the Vulkan SDK header.",
        "",
        "\t`VKPrivateDataSlot` uses these to identify the object a private payload is",
        "\tattached to; regenerate with `.workbuddy\\scripts\\vk_gen_object_type.py`",
        "\twhen the SDK is upgraded instead of editing them by hand.",
        "**/",
        "class VKObjectType",
        "{",
    ]
    for name, value in entries:
        lines.append("\tpublic static inline var %s = %d;" % (name, value))
    lines += ["}", ""]
    return "\n".join(lines)


def main():
    header = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_HEADER
    entries = parse(header)
    text = render(entries)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("wrote %s (%d constants, source %s)" % (OUT, len(entries), header))


if __name__ == "__main__":
    main()
