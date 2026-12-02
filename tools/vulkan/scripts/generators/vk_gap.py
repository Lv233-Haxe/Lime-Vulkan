#!/usr/bin/env python3
"""Gap analysis: which Vulkan 1.0 core commands are not yet wired into Lime.

Reads vk.xml from the Vulkan SDK for the authoritative VK_VERSION_1_0 command
list, converts each vkCamelCase name to Lime's lime_vk_snake_case convention,
then diffs against the live inventory produced by vk_validate.py.
"""

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Commands Lime implements under a different (usually better) name.
# vkCommand -> lime name
NAME_ALIASES = {
    "vkAllocateCommandBuffers": "lime_vk_allocate_command_buffer",
    "vkFreeCommandBuffers": "lime_vk_free_command_buffer",
    "vkResetCommandBuffer": "lime_vk_reset_command_buffer",
    "vkResetFences": "lime_vk_reset_fence",
    "vkAllocateDescriptorSets": "lime_vk_allocate_descriptor_set",
    "vkFreeDescriptorSets": "lime_vk_free_descriptor_set",
    "vkUpdateDescriptorSets": "lime_vk_update_descriptor_sets",
    "vkFlushMappedMemoryRanges": "lime_vk_flush_mapped_memory",
    "vkInvalidateMappedMemoryRanges": "lime_vk_invalidate_mapped_memory",
    "vkCmdCopyBufferToImage": "lime_vk_cmd_copy_buffer_to_image_region",
    "vkCmdCopyImageToBuffer": "lime_vk_cmd_copy_image_to_buffer_region",
    "vkCmdPipelineBarrier": "lime_vk_cmd_pipeline_barrier_image",
    "vkCmdBindDescriptorSets": "lime_vk_cmd_bind_descriptor_set",
    "vkCmdBindVertexBuffers": "lime_vk_cmd_bind_vertex_buffer",
    "vkCreateGraphicsPipelines": "lime_vk_create_graphics_pipeline",
    "vkCreateComputePipelines": "lime_vk_create_compute_pipeline",
    "vkCreateWin32SurfaceKHR": "lime_window_create_vulkan_surface",
    "vkGetInstanceProcAddr": "lime_window_get_vulkan_instance_proc_addr",
}

# Commands whose data Lime already surfaces through a broader wrapper, so they
# intentionally have no dedicated lime_vk_* entry point.
FOLDED = {
    "vkEnumeratePhysicalDevices": "folded into lime_vk_get_physical_devices",
    "vkGetPhysicalDeviceProperties": "surfaced as VKPhysicalDevice fields",
    "vkGetPhysicalDeviceQueueFamilyProperties": "surfaced as VKPhysicalDevice.queueFamilies",
}

# Handled by Lime's window layer / bootstrap, not by lime_vk_*.
WINDOW_LAYER = {
    "vkCreateXlibSurfaceKHR",
    "vkCreateXcbSurfaceKHR",
    "vkCreateWaylandSurfaceKHR",
    "vkCreateAndroidSurfaceKHR",
    "vkCreateMacOSSurfaceMVK",
    "vkCreateMetalSurfaceEXT",
    "vkGetPhysicalDeviceWin32PresentationSupportKHR",
    "vkGetPhysicalDeviceXlibPresentationSupportKHR",
    "vkGetPhysicalDeviceXcbPresentationSupportKHR",
    "vkGetPhysicalDeviceWaylandPresentationSupportKHR",
    "vkGetPhysicalDeviceAndroidPresentationSupportKHR",
    "vkGetInstanceProcAddr",
    "vkGetDeviceProcAddr",
}

# Commands Lime deliberately does not wrap: layer/extension enumeration is
# expected to be driven by the app through the explicit entry points, and the
# 1.1+ variants live in later feature levels.
DEVICE_LAYER = set()


def to_lime_name(cmd):
    """vkCmdDrawIndexedIndirect -> lime_vk_cmd_draw_indexed_indirect"""
    if cmd in NAME_ALIASES:
        return NAME_ALIASES[cmd]
    base = cmd
    for suffix in ("KHR", "EXT", "NV", "AMD", "GOOGLE", "INTEL", "ARM", "IMG", "QCOM", "ANDROID", "MVK", "FUCHSIA", "GGP", "SEC", "VALVE"):
        if base.endswith(suffix) and len(base) > len(suffix) + 2:
            trimmed = base[: -len(suffix)]
            if trimmed[-1].islower():
                base = trimmed
    base = base[2:]  # strip leading "vk"
    snake = re.sub(r"(?<!^)(?=[A-Z0-9])", "_", base)
    snake = snake.replace("_K_H_R", "")
    return "lime_vk_" + snake.lower()


def lime_candidates(cmd):
    """All plausible Lime names for a vkCmd.

    Vulkan's trailing version digit has no separator (vkBindBufferMemory2), so
    also try the de-underscored form (lime_vk_bind_buffer_memory2).
    """
    n = to_lime_name(cmd)
    return [n, re.sub(r"_(\d)", r"\1", n)]


def is_implemented(cmd, implemented):
    return any(c in implemented for c in lime_candidates(cmd))


def feature_commands(xml_path, feature_name):
    """Resolve <feature> by name, following its `depends` chain, and collect
    every <command> it requires. Newer vk.xml splits VK_VERSION_1_0 across
    VK_BASE/COMPUTE/GRAPHICS_VERSION_1_0 internal blocks."""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    features = {}
    for feature in root.findall("feature"):
        n = feature.get("name")
        if n:
            features[n] = feature

    if feature_name not in features:
        return []

    seen, order = set(), []

    def walk(name):
        if name in seen or name not in features:
            return
        seen.add(name)
        f = features[name]
        for dep in (f.get("depends") or "").split(","):
            dep = dep.strip()
            if dep:
                walk(dep)
        for req in f.findall("require"):
            for c in req.findall("command"):
                order.append(c.get("name"))

    walk(feature_name)

    # dedupe preserving order
    out, s = [], set()
    for c in order:
        if c not in s:
            s.add(c)
            out.append(c)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xml", default=os.path.join(os.environ.get("VULKAN_SDK", ""), "share", "vulkan", "registry", "vk.xml"))
    ap.add_argument("--inventory", default=os.path.join(ROOT, ".workbuddy", "scripts", "vk-inventory.json"))
    ap.add_argument("--version", default="VK_VERSION_1_0")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    if not os.path.exists(args.xml):
        args.xml = args.xml.replace("Share", "share")
    if not os.path.exists(args.xml):
        print(f"vk.xml not found: {args.xml}", file=sys.stderr)
        return 2

    inv = json.load(open(args.inventory, encoding="utf-8"))
    implemented = set(inv["neko_sigs"].keys())

    cmds = feature_commands(args.xml, args.version)
    cmds = sorted(set(cmds))

    missing, present, window, device, folded = [], [], [], [], []
    for c in cmds:
        if c in WINDOW_LAYER:
            window.append(c)
            continue
        if c in FOLDED:
            folded.append((c, FOLDED[c]))
            continue
        if c in DEVICE_LAYER:
            device.append(c)
            continue
        lime = to_lime_name(c)
        if is_implemented(c, implemented):
            present.append(c)
        else:
            missing.append((c, lime))

    print(f"Feature          : {args.version}")
    print(f"Core commands    : {len(cmds)}")
    print(f"  implemented    : {len(present)}")
    print(f"  folded         : {len(folded)}")
    print(f"  window layer   : {len(window)}")
    print(f"  MISSING        : {len(missing)}")
    covered = len(present) + len(folded) + len(window)
    print(f"  => coverage    : {covered}/{len(cmds)} = {100.0 * covered / len(cmds):.1f}%")
    print()
    if missing:
        print("--- MISSING ---")
        for c, lime in missing:
            print(f"  {c:52s} -> {lime}")
    if folded:
        print("\n--- folded into a broader wrapper ---")
        for c, why in folded:
            print(f"  {c:52s} {why}")
    if window:
        print("\n--- handled by window layer (verify) ---")
        for c in window:
            print(f"  {c}")
    if device:
        print("\n--- device/extension enumeration (verify) ---")
        for c in device:
            print(f"  {c}")

    if args.json:
        json.dump(
            {
                "feature": args.version,
                "total": len(cmds),
                "implemented": present,
                "folded": {c: w for c, w in folded},
                "missing": [{"cmd": c, "lime": l} for c, l in missing],
                "window_layer": window,
            },
            open(args.json, "w", encoding="utf-8"),
            indent=1,
        )
        print(f"\nJSON -> {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
