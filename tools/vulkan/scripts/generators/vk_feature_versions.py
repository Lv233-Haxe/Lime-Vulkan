# -*- coding: utf-8 -*-
"""
对比 VK.hx 的 DEVICE_FEATURE_* 常量与 vulkan_core.h 的权威定义，
并建立 feature bit -> 最低 API 版本 的映射（供 smoke 按版本开关特性检测）。
只读。
"""
import io, re, sys, json

VK_HX = r"D:\Lime-8.4.0-preview\src\lime\graphics\vulkan\VK.hx"
CORE_H = r"C:\VulkanSDK\1.4.357.0\Include\vulkan\vulkan_core.h"

STRUCTS = [
    ("VkPhysicalDeviceFeatures", (1, 0)),
    ("VkPhysicalDeviceVulkan11Features", (1, 1)),
    ("VkPhysicalDeviceVulkan12Features", (1, 2)),
    ("VkPhysicalDeviceVulkan13Features", (1, 3)),
    ("VkPhysicalDeviceVulkan14Features", (1, 4)),
]

src = io.open(CORE_H, encoding="utf-8", errors="replace").read()

# 抓结构体定义体
def struct_body(name):
    m = re.search(r"typedef\s+struct\s+" + re.escape(name) + r"\s*\{(.*?)\}\s*" + re.escape(name) + r"\s*;", src, re.S)
    return m.group(1) if m else None

# 抓结构体末尾的 VkFlags xxxBits 数组（注释里给出每 bit 的宏名，可作为第二来源）
bit_to_name = {}   # bit -> (name, version)
name_to_bit = {}   # name -> (bit, version)

for struct, ver in STRUCTS:
    body = struct_body(struct)
    if body is None:
        print("!! struct not found in header:", struct)
        continue
    members = re.findall(r"VkBool32\s+(\w+)\s*;", body)
    if not members:
        print("!! no VkBool32 members parsed in", struct)
        continue
    for i, mem in enumerate(members):
        name = "DEVICE_FEATURE_" + mem.upper()
        bit_to_name[i] = (name, ver)
        name_to_bit[name] = (i, ver)
    print("%-42s %d members (bits 0..%d) version %d.%d" % (struct, len(members), len(members) - 1, ver[0], ver[1]))

# ---- VK.hx 常量 ----
hx = io.open(VK_HX, encoding="utf-8", errors="replace").read()
hx_consts = {}
for m in re.finditer(r"inline\s+var\s+(DEVICE_FEATURE_\w+)\s*=\s*(\d+)", hx):
    hx_consts[m.group(1)] = int(m.group(2))

print("\n== VK.hx 常量 vs vulkan_core.h ==")
mismatch, unknown, missing = [], [], []
for name, val in sorted(hx_consts.items(), key=lambda kv: kv[1]):
    if name not in name_to_bit:
        unknown.append((name, val))
        continue
    bit, ver = name_to_bit[name]
    if bit != val:
        mismatch.append((name, val, bit, ver))

print("VK.hx 常量数: %d ; header 覆盖: %d" % (len(hx_consts), len(name_to_bit)))
if mismatch:
    print("\n!! 值不一致（VK.hx 值 -> header bit / 所属版本）:")
    for name, val, bit, ver in mismatch:
        print("   %-58s hx=%-4d header=%-4d (v%d.%d)" % (name, val, bit, ver[0], ver[1]))
else:
    print("值全部一致")

if unknown:
    print("\n!! VK.hx 有但 header 无对应成员:")
    for name, val in unknown:
        print("   %-58s = %d" % (name, val))

missing_names = [n for n in name_to_bit if n not in hx_consts]
print("\nheader 有但 VK.hx 未声明: %d 个" % len(missing_names))
for n in sorted(missing_names):
    bit, ver = name_to_bit[n]
    print("   + %-58s bit=%-3d (v%d.%d)" % (n, bit, ver[0], ver[1]))

# ---- 版本分组（只保留 VK.hx 已声明的，供 smoke 使用）----
by_version = {}
for name in hx_consts:
    if name in name_to_bit:
        bit, ver = name_to_bit[name]
        by_version.setdefault(ver, []).append((bit, name))

print("\n== 按版本分组（仅 VK.hx 已声明的常量）==")
for ver in sorted(by_version):
    items = sorted(by_version[ver])
    print("v%d.%d : %d 个 -> %s" % (ver[0], ver[1], len(items), ", ".join("VK." + n for _, n in items)))

out = {
    "name_to_bit": {n: {"bit": b, "version": "%d.%d" % v} for n, (b, v) in name_to_bit.items()},
    "hx_declared": sorted(hx_consts),
    "mismatch": [{"name": n, "hx": v, "header": b} for n, v, b, _ in mismatch],
}
io.open(r"D:\Lime-8.4.0-preview\.workbuddy\scripts\vk-feature-versions.json", "w", encoding="utf-8").write(json.dumps(out, indent=1, ensure_ascii=False))
print("\nwrote .workbuddy/scripts/vk-feature-versions.json")
