# -*- coding: utf-8 -*-
"""vk_batch25.py 的打包契约修正:mesh-count 从 17 参改为 8 参(window+句柄+10int 打包列表)。"""
import io

p = r"D:\Lime-8.4.0-preview\.workbuddy\scripts\vk_batch25.py"
src = io.open(p, encoding="utf-8").read()

reps = []

# 公共函数签名
reps.append((
    '''	static value lime_vk_cmd_draw_mesh_tasks_indirect_count_common (value window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, int bufferHigh, int bufferLow,
		int offsetHigh, int offsetLow, int countBufferHigh, int countBufferLow, int countOffsetHigh, int countOffsetLow,
		int maxDrawCount, int stride, const char* name) {''',
    '''	static value lime_vk_cmd_draw_mesh_tasks_indirect_count_common (value window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, value packed, const char* name) {'''))

# 公共函数体调用段(改从 packed 解包)
reps.append((
    '''	VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (bufferHigh, bufferLow);
	VkDeviceSize offset = (VkDeviceSize)CombineVulkanHandle (offsetHigh, offsetLow);
	VkBuffer countBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (countBufferHigh, countBufferLow);
	VkDeviceSize countBufferOffset = (VkDeviceSize)CombineVulkanHandle (countOffsetHigh, countOffsetLow);

	vkCmdDrawMeshTasksIndirectCountEXT (commandBuffer, buffer, offset, countBuffer, countBufferOffset, (uint32_t)maxDrawCount, (uint32_t)stride);''',
    '''	std::vector<int> p = GetVulkanIntVector (packed);

	if (p.size () < 10) {

		lastVKError = std::string (name) + ": packed list too short (need 10 ints)";
		return alloc_null ();

	}

	VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[0], p[1]);
	VkDeviceSize offset = (VkDeviceSize)CombineVulkanHandle (p[2], p[3]);
	VkBuffer countBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[4], p[5]);
	VkDeviceSize countBufferOffset = (VkDeviceSize)CombineVulkanHandle (p[6], p[7]);

	vkCmdDrawMeshTasksIndirectCountEXT (commandBuffer, buffer, offset, countBuffer, countBufferOffset, (uint32_t)p[8], (uint32_t)p[9]);'''))

# 4 个入口:ext/nv × neko/HL → 8 参打包
reps.append((
    '''	value lime_vk_cmd_draw_mesh_tasks_indirect_count_ext (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		int commandBufferHigh, int commandBufferLow, int bufferHigh, int bufferLow, int offsetHigh, int offsetLow,
		int countBufferHigh, int countBufferLow, int countOffsetHigh, int countOffsetLow, int maxDrawCount, int stride) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, bufferHigh, bufferLow, offsetHigh, offsetLow, countBufferHigh, countBufferLow,
		countOffsetHigh, countOffsetLow, maxDrawCount, stride, "vkCmdDrawMeshTasksIndirectCountEXT");

	}''',
    '''	value lime_vk_cmd_draw_mesh_tasks_indirect_count_ext (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		int commandBufferHigh, int commandBufferLow, value packed) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, packed, "vkCmdDrawMeshTasksIndirectCountEXT");

	}'''))

reps.append((
    '''	HL_PRIM bool HL_NAME(hl_vk_cmd_draw_mesh_tasks_indirect_count_ext) (HL_CFFIPointer* window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, int bufferHigh, int bufferLow,
		int offsetHigh, int offsetLow, int countBufferHigh, int countBufferLow, int countOffsetHigh, int countOffsetLow,
		int maxDrawCount, int stride) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, bufferHigh, bufferLow, offsetHigh, offsetLow, countBufferHigh, countBufferLow,
		countOffsetHigh, countOffsetLow, maxDrawCount, stride, "vkCmdDrawMeshTasksIndirectCountEXT");

	}''',
    '''	HL_PRIM bool HL_NAME(hl_vk_cmd_draw_mesh_tasks_indirect_count_ext) (HL_CFFIPointer* window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, hl_varray* packed) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, packed, "vkCmdDrawMeshTasksIndirectCountEXT");

	}'''))

reps.append((
    '''	value lime_vk_cmd_draw_mesh_tasks_indirect_count_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		int commandBufferHigh, int commandBufferLow, int bufferHigh, int bufferLow, int offsetHigh, int offsetLow,
		int countBufferHigh, int countBufferLow, int countOffsetHigh, int countOffsetLow, int maxDrawCount, int stride) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, bufferHigh, bufferLow, offsetHigh, offsetLow, countBufferHigh, countBufferLow,
		countOffsetHigh, countOffsetLow, maxDrawCount, stride, "vkCmdDrawMeshTasksIndirectCountNV");

	}''',
    '''	value lime_vk_cmd_draw_mesh_tasks_indirect_count_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		int commandBufferHigh, int commandBufferLow, value packed) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, packed, "vkCmdDrawMeshTasksIndirectCountNV");

	}'''))

reps.append((
    '''	HL_PRIM bool HL_NAME(hl_vk_cmd_draw_mesh_tasks_indirect_count_nv) (HL_CFFIPointer* window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, int bufferHigh, int bufferLow,
		int offsetHigh, int offsetLow, int countBufferHigh, int countBufferLow, int countOffsetHigh, int countOffsetLow,
		int maxDrawCount, int stride) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, bufferHigh, bufferLow, offsetHigh, offsetLow, countBufferHigh, countBufferLow,
		countOffsetHigh, countOffsetLow, maxDrawCount, stride, "vkCmdDrawMeshTasksIndirectCountNV");

	}''',
    '''	HL_PRIM bool HL_NAME(hl_vk_cmd_draw_mesh_tasks_indirect_count_nv) (HL_CFFIPointer* window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, hl_varray* packed) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, packed, "vkCmdDrawMeshTasksIndirectCountNV");

	}'''))

# 注册宏
reps.append((
    '''	DEFINE_PRIME17 (lime_vk_cmd_draw_mesh_tasks_indirect_count_ext);
	DEFINE_PRIME17 (lime_vk_cmd_draw_mesh_tasks_indirect_count_nv);''',
    '''	DEFINE_PRIME8 (lime_vk_cmd_draw_mesh_tasks_indirect_count_ext);
	DEFINE_HL_PRIM_DUMMY (lime_vk_cmd_draw_mesh_tasks_indirect_count_nv);'''))
reps.append((
    "\tDEFINE_HL_PRIM_DUMMY (lime_vk_cmd_draw_mesh_tasks_indirect_count_nv);",
    "\tDEFINE_PRIME8 (lime_vk_cmd_draw_mesh_tasks_indirect_count_nv);"))

# HL 注册
reps.append((
    "\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_ext, _TCFFIPOINTER _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32);",
    "\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_ext, _TCFFIPOINTER _I32 _I32 _I32 _I32 _I32 _I32 _ARR);"))
reps.append((
    "\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_nv, _TCFFIPOINTER _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32);",
    "\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_nv, _TCFFIPOINTER _I32 _I32 _I32 _I32 _I32 _I32 _ARR);"))

applied = 0
for old, new in reps:
    if old in src:
        src = src.replace(old, new)
        applied += 1
    else:
        print("MISS:", old[:80].replace("\n", "\\n"))
io.open(p, "w", encoding="utf-8", newline="\n").write(src)
print("applied %d/%d replacements" % (applied, len(reps)))
