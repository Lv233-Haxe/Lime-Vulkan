# -*- coding: utf-8 -*-
"""批 25 修正:helper 改名脱前缀 + neko 入口返回 value→bool + haxe 签名修正。"""
import io, re

p = r"D:\Lime-8.4.0-preview\project\src\ExternalInterface.cpp"
src = io.open(p, encoding="utf-8").read()

# 1) common helper 去掉 lime_vk_ 前缀(避免被当 prim 对账),返回 value→bool
src = src.replace(
    "static value lime_vk_cmd_draw_mesh_tasks_indirect_count_common (",
    "static bool draw_mesh_tasks_indirect_count_common (")
src = src.replace(
    '''	PFN_vkCmdDrawMeshTasksIndirectCountEXT vkCmdDrawMeshTasksIndirectCountEXT =
		(PFN_vkCmdDrawMeshTasksIndirectCountEXT)GetManagedVulkanDeviceProc (targetWindow, instance, device, name);
	if (!vkCmdDrawMeshTasksIndirectCountEXT) {

		lastVKError = std::string (name) + " is unavailable";
		return alloc_null ();

	}''',
    '''	PFN_vkCmdDrawMeshTasksIndirectCountEXT vkCmdDrawMeshTasksIndirectCountEXT =
		(PFN_vkCmdDrawMeshTasksIndirectCountEXT)GetManagedVulkanDeviceProc (targetWindow, instance, device, name);
	if (!vkCmdDrawMeshTasksIndirectCountEXT) {

		lastVKError = std::string (name) + " is unavailable";
		return false;

	}''')
src = src.replace(
    '''	if (p.size () < 10) {

		lastVKError = std::string (name) + ": packed list too short (need 10 ints)";
		return alloc_null ();

	}

	VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[0], p[1]);
	VkDeviceSize offset = (VkDeviceSize)CombineVulkanHandle (p[2], p[3]);
	VkBuffer countBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[4], p[5]);
	VkDeviceSize countBufferOffset = (VkDeviceSize)CombineVulkanHandle (p[6], p[7]);

	vkCmdDrawMeshTasksIndirectCountEXT (commandBuffer, buffer, offset, countBuffer, countBufferOffset, (uint32_t)p[8], (uint32_t)p[9]);
	lastVKError.clear ();
	return alloc_true ();''',
    '''	if (p.size () < 10) {

		lastVKError = std::string (name) + ": packed list too short (need 10 ints)";
		return false;

	}

	VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[0], p[1]);
	VkDeviceSize offset = (VkDeviceSize)CombineVulkanHandle (p[2], p[3]);
	VkBuffer countBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[4], p[5]);
	VkDeviceSize countBufferOffset = (VkDeviceSize)CombineVulkanHandle (p[6], p[7]);

	vkCmdDrawMeshTasksIndirectCountEXT (commandBuffer, buffer, offset, countBuffer, countBufferOffset, (uint32_t)p[8], (uint32_t)p[9]);
	lastVKError.clear ();
	return true;''')

# 2) neko 入口:value→bool(trace_rays / build_acceleration_structure_nv / mesh ext,nv)
src = src.replace(
    "	value lime_vk_cmd_draw_mesh_tasks_indirect_count_ext (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,\n\t\tint commandBufferHigh, int commandBufferLow, value packed) {",
    "	bool lime_vk_cmd_draw_mesh_tasks_indirect_count_ext (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,\n\t\tint commandBufferHigh, int commandBufferLow, value packed) {")
src = src.replace(
    "	value lime_vk_cmd_draw_mesh_tasks_indirect_count_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,\n\t\tint commandBufferHigh, int commandBufferLow, value packed) {",
    "	bool lime_vk_cmd_draw_mesh_tasks_indirect_count_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,\n\t\tint commandBufferHigh, int commandBufferLow, value packed) {")
src = src.replace(
    "	value lime_vk_cmd_trace_rays_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,\n\t\tint commandBufferHigh, int commandBufferLow, value packed) {",
    "	bool lime_vk_cmd_trace_rays_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,\n\t\tint commandBufferHigh, int commandBufferLow, value packed) {")
src = src.replace(
    "	value lime_vk_cmd_build_acceleration_structure_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,\n\t\tint commandBufferHigh, int commandBufferLow, value info, int instanceBufferHigh, int instanceBufferLow,\n\t\tint instanceOffsetHigh, int instanceOffsetLow, int dstHigh, int dstLow, int srcHigh, int srcLow) {",
    "	bool lime_vk_cmd_build_acceleration_structure_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,\n\t\tint commandBufferHigh, int commandBufferLow, value info, int instanceBufferHigh, int instanceBufferLow,\n\t\tint instanceOffsetHigh, int instanceOffsetLow, int dstHigh, int dstLow, int srcHigh, int srcLow) {")

# 这些入口里的 alloc_null()/alloc_true() → false/true(限定在批 25 段内:全局替换会误伤——逐函数局部处理)
def flip_bools(text, fn_head):
    i = text.find(fn_head)
    assert i >= 0, fn_head[:60]
    j = text.find("\n\t}\n", i)
    seg = text[i:j]
    seg2 = seg.replace("return alloc_null ();", "return false;").replace("return alloc_true ();", "return true;")
    return text[:i] + seg2 + text[j:]

src = flip_bools(src, "	bool lime_vk_cmd_draw_mesh_tasks_indirect_count_ext (value window")
src = flip_bools(src, "	bool lime_vk_cmd_draw_mesh_tasks_indirect_count_nv (value window")
src = flip_bools(src, "	bool lime_vk_cmd_trace_rays_nv (value window")
src = flip_bools(src, "	bool lime_vk_cmd_build_acceleration_structure_nv (value window")

io.open(p, "w", encoding="utf-8", newline="\n").write(src)
print("ExternalInterface.cpp fixed")

# 3) NativeCFFI:haxe 签名修正
p2 = r"D:\Lime-8.4.0-preview\src\lime\_internal\backend\native\NativeCFFI.hx"
nc = io.open(p2, encoding="utf-8").read()
nc = nc.replace('"lime_vk_cmd_draw_mesh_tasks_indirect_count_ext", "oiiiiiibo", false',
                '"lime_vk_cmd_draw_mesh_tasks_indirect_count_ext", "oiiiiiiob", false')
nc = nc.replace('"lime_vk_cmd_draw_mesh_tasks_indirect_count_nv", "oiiiiiibo", false',
                '"lime_vk_cmd_draw_mesh_tasks_indirect_count_nv", "oiiiiiiob", false')
io.open(p2, "w", encoding="utf-8", newline="\n").write(nc)
print("NativeCFFI.hx sigs fixed")
