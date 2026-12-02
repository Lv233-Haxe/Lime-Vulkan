#!/usr/bin/env python3
"""Generate Vulkan structure-type / feature-struct artefacts from vulkan_core.h.

Outputs (into .workbuddy/scripts/gen/):
  VKStructureType.hx     - all VkStructureType constants (new Haxe class)
  cpp_feature_table.txt  - C++ table {sType, sizeof} for every all-Bool32
                           *Features* struct, used by the generic
                           lime_vk_get_physical_device_features2 chain walker
  hx_feature_classes.txt - typed Haxe accessor class per feature struct we expose

Every feature struct in Vulkan is `{ VkStructureType sType; void* pNext;
VkBool32 ...; }`, so a u32 word array read back from C++ is an exact, lossless
representation. Only the C++ side needs to know struct sizes.
"""

import os
import re

SDK = os.environ.get("VULKAN_SDK", r"C:\VulkanSDK\1.4.357.0")
HEADER = os.path.join(SDK, "Include", "vulkan", "vulkan_core.h")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gen")
os.makedirs(OUT, exist_ok=True)

# Structs we expose as typed Haxe classes (2D-relevant first).
TYPED = [
    "VkPhysicalDeviceDescriptorIndexingFeatures",
    "VkPhysicalDeviceBufferDeviceAddressFeatures",
    "VkPhysicalDeviceTimelineSemaphoreFeatures",
    "VkPhysicalDeviceHostQueryResetFeatures",
    "VkPhysicalDeviceImagelessFramebufferFeatures",
    "VkPhysicalDeviceSeparateDepthStencilLayoutsFeatures",
    "VkPhysicalDeviceVulkan11Features",
    "VkPhysicalDeviceVulkan12Features",
]


def camel_to_snake(name):
    name = name[2:] if name.startswith("Vk") else name
    out = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    out = re.sub(r"(?<=[A-Z0-9])(?=[A-Z][a-z])", "_", out)
    out = re.sub(r"(?<=[A-Za-z])(?=\d)", "_", out)
    out = re.sub(r"(?<=\d)(?=[A-Za-z])", "_", out)
    return out.upper()


# filled in main() from the real VkStructureType enum
_STYPE_BY_NORMALISED = {}


def s_type_name(struct_name):
    """VkPhysicalDeviceVulkan11Features -> VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES

    Resolved by normalised (underscore-stripped) lookup against the real
    VkStructureType enum, so awkward digit boundaries resolve correctly:
    16BitStorage, 8BitStorage, IndexTypeUint8, RGBA10X6, Image2DViewOf3D.
    """
    base = camel_to_snake(struct_name)
    hit = _STYPE_BY_NORMALISED.get(base.replace("_", ""))
    if hit:
        return hit
    base = re.sub(r"VULKAN_1(\d)", lambda m: "VULKAN_1_%s" % m.group(1), base)
    return "VK_STRUCTURE_TYPE_" + base


def main():
    h = open(HEADER, encoding="utf-8", errors="replace").read()

    # ---- 1. sType constants -------------------------------------------------
    m = re.search(r"typedef enum VkStructureType \{(.*?)\} VkStructureType;", h, re.S)
    entries = re.findall(r"(VK_STRUCTURE_TYPE_\w+)\s*=\s*(\d+)", m.group(1))
    s_types = dict(entries)

    _STYPE_BY_NORMALISED.clear()
    for _n in s_types:
        _STYPE_BY_NORMALISED[_n[len("VK_STRUCTURE_TYPE_"):].replace("_", "")] = _n

    lines = [
        "package lime.graphics.vulkan;",
        "",
        "/**",
        "\tVulkan `VkStructureType` values.",
        "",
        "\tGenerated from `vulkan_core.h`. Needed whenever an API takes a",
        "\t`pNext` chain (feature queries, extended create-info, format queries).",
        "\t@see docs/vulkan-progress.md",
        "**/",
        "class VKStructureType",
        "{",
    ]
    # The class is already named VKStructureType, so drop the C prefix:
    # VKStructureType.PHYSICAL_DEVICE_VULKAN_1_2_FEATURES reads better than
    # VKStructureType.VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES.
    prefix = "VK_STRUCTURE_TYPE_"
    for name, value in entries:
        if not name.startswith(prefix):
            raise SystemExit("unexpected sType name: " + name)
        lines.append("\tpublic static inline var %s = %s;" % (name[len(prefix):], value))
    lines.append("}")
    with open(os.path.join(OUT, "VKStructureType.hx"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("VKStructureType.hx      : %d constants" % len(entries))

    # ---- 2. C++ feature-struct table ---------------------------------------
    structs = {}
    for mm in re.finditer(r"typedef struct (\w*Features\w*) \{(.*?)\n\} \1;", h, re.S):
        structs[mm.group(1)] = mm.group(2)

    usable, skipped, fields_by_struct = [], [], {}
    for name, body in sorted(structs.items()):
        fields = re.findall(r"^\s*([\w\s\*]+?)\s+(\w+)\s*;", body, re.M)
        if len(fields) < 2:
            continue
        if [t.strip() for t, _ in fields[:2]] != ["VkStructureType", "void*"]:
            continue
        rest = fields[2:]
        if not rest or not all(t.strip() == "VkBool32" for t, _ in rest):
            continue
        st = s_type_name(name)
        if st not in s_types:
            skipped.append((name, st))
            continue
        usable.append((name, st, [n for _, n in rest]))
        fields_by_struct[name] = [n for _, n in rest]

    cpp = [
        "",
        "// Feature struct table for the generic pNext chain walker.",
        "// Every Vulkan *Features* struct is { sType, pNext, VkBool32... }, so only",
        "// the size matters on the C++ side; field naming lives in Haxe.",
        "struct VulkanFeatureStructInfo {",
        "",
        "    VkStructureType sType;",
        "    uint32_t size;",
        "",
        "};",
        "",
        "",
        "static const VulkanFeatureStructInfo vulkanFeatureStructInfos[] = {",
    ]
    for name, st, _fields in usable:
        cpp.append("    { %s, (uint32_t)sizeof (%s) }," % (st, name))
    cpp += [
        "};",
        "",
        "",
        "static const int vulkanFeatureStructCount = sizeof (vulkanFeatureStructInfos) / sizeof (vulkanFeatureStructInfos[0]);",
        "",
        "",
        "static const VulkanFeatureStructInfo* FindVulkanFeatureStructInfo (VkStructureType sType) {",
        "",
        "    for (int i = 0; i < vulkanFeatureStructCount; ++i) {",
        "",
        "        if (vulkanFeatureStructInfos[i].sType == sType) return &vulkanFeatureStructInfos[i];",
        "",
        "    }",
        "",
        "    return 0;",
        "",
        "}",
        "",
        "",
        "// Offset of the first VkBool32 in any feature struct: sType (4 bytes) plus an",
        "// 8/4-byte pointer, rounded up to the pointer alignment.",
        "static const uint32_t vulkanFeatureDataOffset = (uint32_t)(sizeof (void*) == 8 ? 16 : 8);",
        "",
    ]
    with open(os.path.join(OUT, "cpp_feature_table.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(cpp))
    print("cpp_feature_table.txt   : %d structs (%d skipped: sType name not derivable)" % (len(usable), len(skipped)))
    for n, st in skipped[:8]:
        print("    skipped %s -> %s" % (n, st))

    # ---- 3. typed Haxe accessor classes ------------------------------------
    chunks = []
    for name in TYPED:
        fields = fields_by_struct.get(name)
        if not fields:
            print("!! %s not found among usable feature structs" % name)
            continue
        cls = "VK" + name[2:]                # VKPhysicalDeviceXxxFeatures (Lime convention)
        varname = cls[0].lower() + cls[1:]
        decl = "\n".join("\tpublic var %s(default, null):Bool;" % f for f in fields)
        # `fromWords` is a static function, so every field write needs the
        # explicit object prefix - a bare `field = ...` is a hard Haxe error
        # ("Cannot access <field> in static function").
        load = "\n".join("\t\t%s.%s = VKFeatureWords.flag (words, %d);" % (varname, f, i) for i, f in enumerate(fields))
        chunks.append(
            "package lime.graphics.vulkan;\n"
            "\n"
            "/**\n"
            "\t`%s` — %d boolean features.\n"
            "\n"
            "\tObtained by asking `VK.getPhysicalDeviceFeatures2` for\n"
            "\t`VKStructureType.%s` and decoding the returned word array.\n"
            "**/\n"
            "class %s\n"
            "{\n"
            "%s\n"
            "\n"
            "\tpublic function new()\n"
            "\t{\n"
            "\t}\n"
            "\n"
            "\tpublic static function fromWords(words:Array<Int>):%s\n"
            "\t{\n"
            "\t\tif (words == null)\n"
            "\t\t{\n"
            "\t\t\treturn null;\n"
            "\t\t}\n"
            "\n"
            "\t\tvar %s = new %s();\n"
            "%s\n"
            "\t\treturn %s;\n"
            "\t}\n"
            "\n"
            "\tpublic static inline function structType():Int\n"
            "\t{\n"
            "\t\treturn VKStructureType.%s;\n"
            "\t}\n"
            "}\n"
            % (name, len(fields), s_type_name(name)[len('VK_STRUCTURE_TYPE_'):], cls, decl, cls, varname, cls, load, varname, s_type_name(name)[len('VK_STRUCTURE_TYPE_'):])
        )
    with open(os.path.join(OUT, "hx_feature_classes.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(chunks))
    print("hx_feature_classes.txt  : %d classes" % len(chunks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
