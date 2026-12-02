#!/usr/bin/env python3
"""Generate typed Haxe classes for the property structs exposed by batch 5.

Field names/types come straight from vulkan_core.h, and the C++ side uses the
same order, so `vk_fieldcheck.py` can cross-verify the two.
"""

import os
import re

HEADER = r"C:\VulkanSDK\1.4.357.0\Include\vulkan\vulkan_core.h"
OUT = r"D:\Lime-8.4.0-preview\src\lime\graphics\vulkan"

# Haxe type per C type
TYPE_MAP = {
    "VkBool32": "Bool",
    "uint32_t": "Int",
    "uint64_t": "Int64",
    "VkDeviceSize": "Int64",
    "VkDriverId": "Int",
    "VkShaderFloatControlsIndependence": "Int",
    "VkResolveModeFlags": "Int",
    "VkSampleCountFlags": "Int",
}

TARGETS = [
    ("VkPhysicalDeviceDescriptorIndexingProperties", "VKDescriptorIndexingProperties", "DescriptorIndexing"),
    ("VkPhysicalDeviceVulkan12Properties", "VKVulkan12Properties", "Vulkan 1.2"),
]


def main():
    h = open(HEADER, encoding="utf-8", errors="replace").read()

    for cname, hxname, label in TARGETS:
        m = re.search(r"typedef struct %s \{(.*?)\n\} %s;" % (cname, cname), h, re.S)
        assert m, cname
        fields = re.findall(r"^\s*([\w\s\*]+?)\s+(\w+)\s*(\[[^\]]*\])?\s*;", m.group(1), re.M)
        fields = fields[2:]                      # drop sType / pNext

        entries = []                             # (haxeName, haxeType, sourceField)
        for ctype, fname, arr in fields:
            ctype = ctype.strip()
            if ctype == "char" and arr:
                entries.append((fname, "String", fname))
            elif ctype == "VkConformanceVersion":
                for part in ("major", "minor", "subminor", "patch"):
                    entries.append(("conformanceVersion" + part[0].upper() + part[1:], "Int",
                                    "conformanceVersion." + part))
            else:
                ht = TYPE_MAP.get(ctype)
                assert ht, "unmapped C type %r in %s" % (ctype, cname)
                entries.append((fname, ht, fname))

        decl = "\n".join("\tpublic var %s(default, null):%s;" % (n, t) for n, t, _ in entries)
        load = []
        for n, t, src in entries:
            if t == "Bool":
                load.append("\t\t%s = (data.%s == true);" % (n, src))
            elif t == "Int64":
                # Value classes must not depend on VK's private __makeHandle; keep them
                # self-contained the same way VKMemoryRequirements / VKSparseImageMemoryRequirements do.
                load.append("\t\t%s = Int64.make (data.%s.high, data.%s.low);" % (n, src, src))
            else:
                load.append("\t\t%s = data.%s;" % (n, src))

        needs_int64 = any(t == "Int64" for _, t, _ in entries)
        src_text = (
            "package lime.graphics.vulkan;\n"
            "\n"
            + ("import haxe.Int64;\n\n" if needs_int64 else "")
            + "/**\n"
            "\t`%s` — %s properties.\n"
            "\n"
            "\tObtained from `VKPhysicalDevice`; decode the object returned by the\n"
            "\tcorresponding query with `fromDynamic`.\n"
            "\n"
            "\t@see docs/vulkan-progress.md\n"
            "**/\n"
            "class %s\n"
            "{\n"
            "%s\n"
            "\n"
            "\tpublic function new()\n"
            "\t{\n"
            "\t}\n"
            "\n"
            "\tpublic static function fromDynamic(data:Dynamic):%s\n"
            "\t{\n"
            "\t\tif (data == null)\n"
            "\t\t{\n"
            "\t\t\treturn null;\n"
            "\t\t}\n"
            "\n"
            "\t\tvar result = new %s();\n"
            "\t\tresult.__load (data);\n"
            "\t\treturn result;\n"
            "\t}\n"
            "\n"
            "\tprivate function __load(data:Dynamic):Void\n"
            "\t{\n"
            "%s\n"
            "\t}\n"
            "}\n"
            % (cname, label, hxname, decl, hxname, hxname, "\n".join(load))
        )

        path = os.path.join(OUT, hxname + ".hx")
        open(path, "w", encoding="utf-8", newline="\n").write(src_text)
        print("%-32s %2d fields  (ctor already defaults; see fromDynamic)" % (hxname + ".hx", len(entries)))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
