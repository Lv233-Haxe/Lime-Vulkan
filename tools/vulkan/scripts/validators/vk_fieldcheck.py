#!/usr/bin/env python3
"""Cross-check the object keys produced by C++ value helpers against the field
names of the Haxe classes that decode them.

A mismatch is silent at compile time and shows up at runtime as a missing or
zero-valued field, so it is worth catching without building.

Pairs `CreateVulkanXxxValue` (neko) with `VKXxx`.
"""

import os
import re
import sys

ROOT = r"D:\Lime-8.4.0-preview"
CPP = os.path.join(ROOT, "project", "src", "ExternalInterface.cpp")
HX_DIR = os.path.join(ROOT, "src", "lime", "graphics", "vulkan")

# C++ helper -> Haxe class. Array helpers list the element class.
PAIRS = [
    ("CreateVulkanFeaturesValue", "VKPhysicalDeviceFeatures"),
    ("CreateVulkanFormatPropertiesValue", "VKFormatProperties"),
    ("CreateVulkanImageFormatPropertiesValue", "VKImageFormatProperties"),
    ("CreateVulkanMemoryPropertiesValue", "VKPhysicalDeviceMemoryProperties"),
    ("CreateVulkanApiVersionValue", "VKApiVersion"),
    ("CreateVulkanDescriptorSetLayoutSupportValue", "VKDescriptorSetLayoutSupport"),
    ("CreateVulkanMemoryRequirements2Value", "VKMemoryRequirements2"),
    ("CreateVulkanDescriptorIndexingPropertiesValue", "VKDescriptorIndexingProperties"),
    ("CreateVulkan12PropertiesValue", "VKVulkan12Properties"),
    ("CreateVulkanQueueValue", None),
    ("CreateVulkanProperties2Value", "VKPhysicalDeviceProperties2"),
    ("CreateVulkanExternalPropertiesValue", "VKExternalProperties"),
]

ARRAY_PAIRS = [
    ("CreateVulkanSparseImageFormatPropertiesArray", "VKSparseImageFormatProperties"),
    ("CreateVulkanSparseMemoryRequirementsArray", "VKSparseImageMemoryRequirements"),
    ("CreateVulkanExtensionPropertiesArray", "VKExtensionProperties"),
    ("CreateVulkanLayerPropertiesArray", "VKLayerProperties"),
    ("CreateVulkanQueueFamilyProperties2Array", "VKQueueFamilyInfo"),
    ("CreateVulkanPhysicalDeviceGroupPropertiesArray", "VKPhysicalDeviceGroupProperties"),
]

# Helpers that also build nested element objects: the listed keys belong to the
# nested class, not to the top-level one.
NESTED = {
    "CreateVulkanMemoryPropertiesValue": [
        ("VKMemoryType", ["propertyFlags", "heapIndex"]),
        ("VKMemoryHeap", ["size", "flags"]),
    ],
    "CreateVulkanProperties2Value": [
        ("VKMaintenance3Properties", ["maxPerSetDescriptors", "maxMemoryAllocationSize"]),
        ("VKMultiviewProperties", ["maxMultiviewViewCount", "maxMultiviewInstanceIndex"]),
    ],
}


def cpp_helper_keys(text, helper):
    """Collect val_id ("...") keys and nested helper field names for one helper."""
    m = re.search(r"static (?:value|vdynamic\*)\s+%s\s*\(" % re.escape(helper), text)
    if not m:
        return None
    i = text.index("{", m.end())
    depth, j = 0, i
    while j < len(text):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                break
        j += 1
    body = text[i:j]
    return set(re.findall(r'val_id \("([^"]+)"\)', body))


def haxe_fields(cls):
    path = os.path.join(HX_DIR, cls + ".hx")
    if not os.path.exists(path):
        return None
    src = open(path, encoding="utf-8").read()
    return set(re.findall(r"public var (\w+)\(", src))


def main():
    # utf-8-sig: the CPP file carries a UTF-8 BOM (MSVC needs it for non-ASCII comments)
    text = open(CPP, encoding="utf-8-sig", errors="replace").read()
    problems = []
    checked = 0

    for helper, cls in PAIRS:
        keys = cpp_helper_keys(text, helper)
        if keys is None:
            problems.append((helper, "helper not found in ExternalInterface.cpp"))
            continue
        if not keys:
            continue                                   # e.g. array-only helpers
        if cls is None:
            continue
        fields = haxe_fields(cls)
        if fields is None:
            problems.append((helper, "Haxe class %s.hx not found" % cls))
            continue
        checked += 1
        for nested_cls, nested_keys in NESTED.get(helper, []):
            nested_fields = haxe_fields(nested_cls)
            if nested_fields is None:
                problems.append((helper, "Haxe class %s.hx not found" % nested_cls))
                continue
            nested_missing = sorted(set(nested_keys) - nested_fields)
            if nested_missing:
                problems.append((helper, "%s.hx is missing field(s): %s" % (nested_cls, ", ".join(nested_missing))))
            keys = keys - set(nested_keys)
        missing = sorted(keys - fields)
        if missing:
            problems.append((helper, "%s.hx is missing field(s): %s" % (cls, ", ".join(missing))))

    # array helpers: field names live on the element object built inside
    for helper, cls in ARRAY_PAIRS:
        keys = cpp_helper_keys(text, helper)
        if keys is None:
            problems.append((helper, "helper not found in ExternalInterface.cpp"))
            continue
        fields = haxe_fields(cls)
        if fields is None:
            problems.append((helper, "Haxe class %s.hx not found" % cls))
            continue
        checked += 1
        missing = sorted(keys - fields)
        if missing:
            problems.append((helper, "%s.hx is missing field(s): %s" % (cls, ", ".join(missing))))

    print("C++ value helpers cross-checked : %d" % checked)
    if problems:
        print("\n!! %d problem(s):" % len(problems))
        for h, msg in problems:
            print("  %s\n      %s" % (h, msg))
        return 1
    print("OK: every C++ object key has a matching Haxe field.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
