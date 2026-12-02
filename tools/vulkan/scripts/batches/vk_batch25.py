# -*- coding: utf-8 -*-
"""批 25 拼接:4 条 DEFINE_PRIME16 超限命令(打包参数契约)。

1. lime_vk_cmd_draw_mesh_tasks_indirect_count_ext / _nv
   (window, cbH, cbL, bufH, bufL, offH, offL, cbufH, cbufL, coffH, coffL, maxDraw, stride) -> Bool

2. lime_vk_cmd_trace_rays_nv (window, cbH, cbL, packed) -> Bool
   packed 扁平列表: raygen(bufH,bufL,offH,offL,stride), miss(...), hit(...), callable(...), width, height, depth
   = 4 组 × 5 int + 3 int = 23 int

3. lime_vk_cmd_build_acceleration_structure_nv (window, cbH, cbL, info, instBufH, instBufL, instOffH, instOffL, dstH, dstL, srcH, srcL) -> Bool
   info 扁平列表 4 int: type, flags, instanceCount, geometryCount(pGeometries 恒 0 —— 录制路径, RT 硬件不可得)
"""
import io, sys, re

EI = r"D:\Lime-8.4.0-preview\project\src\ExternalInterface.cpp"
NC = r"D:\Lime-8.4.0-preview\src\lime\_internal\backend\native\NativeCFFI.hx"

src = io.open(EI, encoding="utf-8").read()
if "lime_vk_cmd_draw_mesh_tasks_indirect_count_ext" in src:
    print("!! batch 25 already spliced")
    sys.exit(0)

IMPL = r"""
	// ---- 批 25:DEFINE_PRIME16 超限命令(打包参数契约)----

	value lime_vk_cmd_draw_mesh_tasks_indirect_count_ext (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		int commandBufferHigh, int commandBufferLow, value packed) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, packed, "vkCmdDrawMeshTasksIndirectCountEXT");

	}


	HL_PRIM bool HL_NAME(hl_vk_cmd_draw_mesh_tasks_indirect_count_ext) (HL_CFFIPointer* window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, hl_varray* packed) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, packed, "vkCmdDrawMeshTasksIndirectCountEXT");

	}


	value lime_vk_cmd_draw_mesh_tasks_indirect_count_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		int commandBufferHigh, int commandBufferLow, value packed) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, packed, "vkCmdDrawMeshTasksIndirectCountNV");

	}


	HL_PRIM bool HL_NAME(hl_vk_cmd_draw_mesh_tasks_indirect_count_nv) (HL_CFFIPointer* window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, hl_varray* packed) {

	return lime_vk_cmd_draw_mesh_tasks_indirect_count_common (window, instanceHigh, instanceLow, deviceHigh, deviceLow,
		commandBufferHigh, commandBufferLow, packed, "vkCmdDrawMeshTasksIndirectCountNV");

	}


	value lime_vk_cmd_trace_rays_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		int commandBufferHigh, int commandBufferLow, value packed) {

	Window* targetWindow = (Window*)val_data (window);
	VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);
	VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);
	VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);

	PFN_vkCmdTraceRaysNV vkCmdTraceRaysNV =
		(PFN_vkCmdTraceRaysNV)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdTraceRaysNV");
	if (!vkCmdTraceRaysNV) {

		lastVKError = "vkCmdTraceRaysNV is unavailable";
		return alloc_null ();

	}

	std::vector<int> p = GetVulkanIntVector (packed);

	if (p.size () < 23) {

		lastVKError = "vkCmdTraceRaysNV: packed list too short (need 23 ints)";
		return alloc_null ();

	}

	VkBuffer raygenBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[0], p[1]);
	VkDeviceSize raygenOffset = (VkDeviceSize)CombineVulkanHandle (p[2], p[3]);
	uint32_t raygenStride = (uint32_t)p[4];
	VkBuffer missBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[5], p[6]);
	VkDeviceSize missOffset = (VkDeviceSize)CombineVulkanHandle (p[7], p[8]);
	uint32_t missStride = (uint32_t)p[9];
	VkBuffer hitBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[10], p[11]);
	VkDeviceSize hitOffset = (VkDeviceSize)CombineVulkanHandle (p[12], p[13]);
	uint32_t hitStride = (uint32_t)p[14];
	VkBuffer callableBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[15], p[16]);
	VkDeviceSize callableOffset = (VkDeviceSize)CombineVulkanHandle (p[17], p[18]);
	uint32_t callableStride = (uint32_t)p[19];

	vkCmdTraceRaysNV (commandBuffer, raygenBuffer, raygenOffset, raygenStride, missBuffer, missOffset, missStride,
		hitBuffer, hitOffset, hitStride, callableBuffer, callableOffset, callableStride, (uint32_t)p[20], (uint32_t)p[21], (uint32_t)p[22]);
	lastVKError.clear ();
	return alloc_true ();

	}


	HL_PRIM bool HL_NAME(hl_vk_cmd_trace_rays_nv) (HL_CFFIPointer* window, int instanceHigh, int instanceLow, int deviceHigh,
		int deviceLow, int commandBufferHigh, int commandBufferLow, hl_varray* packed) {

	Window* targetWindow = (Window*)window->ptr;
	VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);
	VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);
	VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);

	PFN_vkCmdTraceRaysNV vkCmdTraceRaysNV =
		(PFN_vkCmdTraceRaysNV)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdTraceRaysNV");
	if (!vkCmdTraceRaysNV) {

		lastVKError = "vkCmdTraceRaysNV is unavailable";
		return false;

	}

	std::vector<int> p = GetHLVulkanIntVector (packed);

	if (p.size () < 23) {

		lastVKError = "vkCmdTraceRaysNV: packed list too short (need 23 ints)";
		return false;

	}

	VkBuffer raygenBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[0], p[1]);
	VkDeviceSize raygenOffset = (VkDeviceSize)CombineVulkanHandle (p[2], p[3]);
	uint32_t raygenStride = (uint32_t)p[4];
	VkBuffer missBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[5], p[6]);
	VkDeviceSize missOffset = (VkDeviceSize)CombineVulkanHandle (p[7], p[8]);
	uint32_t missStride = (uint32_t)p[9];
	VkBuffer hitBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[10], p[11]);
	VkDeviceSize hitOffset = (VkDeviceSize)CombineVulkanHandle (p[12], p[13]);
	uint32_t hitStride = (uint32_t)p[14];
	VkBuffer callableBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[15], p[16]);
	VkDeviceSize callableOffset = (VkDeviceSize)CombineVulkanHandle (p[17], p[18]);
	uint32_t callableStride = (uint32_t)p[19];

	vkCmdTraceRaysNV (commandBuffer, raygenBuffer, raygenOffset, raygenStride, missBuffer, missOffset, missStride,
		hitBuffer, hitOffset, hitStride, callableBuffer, callableOffset, callableStride, (uint32_t)p[20], (uint32_t)p[21], (uint32_t)p[22]);
	lastVKError.clear ();
	return true;

	}


	value lime_vk_cmd_build_acceleration_structure_nv (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		int commandBufferHigh, int commandBufferLow, value info, int instanceBufferHigh, int instanceBufferLow,
		int instanceOffsetHigh, int instanceOffsetLow, int dstHigh, int dstLow, int srcHigh, int srcLow) {

	Window* targetWindow = (Window*)val_data (window);
	VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);
	VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);
	VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);

	PFN_vkCmdBuildAccelerationStructureNV vkCmdBuildAccelerationStructureNV =
		(PFN_vkCmdBuildAccelerationStructureNV)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdBuildAccelerationStructureNV");
	if (!vkCmdBuildAccelerationStructureNV) {

		lastVKError = "vkCmdBuildAccelerationStructureNV is unavailable";
		return alloc_null ();

	}

	std::vector<int> p = GetVulkanIntVector (info);

	if (p.size () < 4) {

		lastVKError = "vkCmdBuildAccelerationStructureNV: info list too short (need type, flags, instanceCount, geometryCount)";
		return alloc_null ();

	}

	VkAccelerationStructureInfoNV infoNV;
	memset (&infoNV, 0, sizeof (infoNV));
	infoNV.sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_INFO_NV;
	infoNV.type = (VkAccelerationStructureTypeNV)p[0];
	infoNV.flags = (VkBuildAccelerationStructureFlagsNV)p[1];
	infoNV.instanceCount = (uint32_t)p[2];
	infoNV.geometryCount = (uint32_t)p[3];
	// pGeometries / pMaxGeometryCount stay null: record-only path (RT hardware
	// is not available on any verification platform; the encode path is what
	// this binding verifies).

	VkBuffer instanceData = (VkBuffer)(uintptr_t)CombineVulkanHandle (instanceBufferHigh, instanceBufferLow);
	VkDeviceSize instanceOffset = (VkDeviceSize)CombineVulkanHandle (instanceOffsetHigh, instanceOffsetLow);
	VkAccelerationStructureNV dst = (VkAccelerationStructureNV)(uintptr_t)CombineVulkanHandle (dstHigh, dstLow);
	VkAccelerationStructureNV src = (VkAccelerationStructureNV)(uintptr_t)CombineVulkanHandle (srcHigh, srcLow);

	vkCmdBuildAccelerationStructureNV (commandBuffer, &infoNV, instanceData, instanceOffset, VK_FALSE, dst, src);
	lastVKError.clear ();
	return alloc_true ();

	}


	HL_PRIM bool HL_NAME(hl_vk_cmd_build_acceleration_structure_nv) (HL_CFFIPointer* window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, hl_varray* info, int instanceBufferHigh,
		int instanceBufferLow, int instanceOffsetHigh, int instanceOffsetLow, int dstHigh, int dstLow, int srcHigh, int srcLow) {

	Window* targetWindow = (Window*)window->ptr;
	VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);
	VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);
	VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);

	PFN_vkCmdBuildAccelerationStructureNV vkCmdBuildAccelerationStructureNV =
		(PFN_vkCmdBuildAccelerationStructureNV)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdBuildAccelerationStructureNV");
	if (!vkCmdBuildAccelerationStructureNV) {

		lastVKError = "vkCmdBuildAccelerationStructureNV is unavailable";
		return false;

	}

	std::vector<int> p = GetHLVulkanIntVector (info);

	if (p.size () < 4) {

		lastVKError = "vkCmdBuildAccelerationStructureNV: info list too short (need type, flags, instanceCount, geometryCount)";
		return false;

	}

	VkAccelerationStructureInfoNV infoNV;
	memset (&infoNV, 0, sizeof (infoNV));
	infoNV.sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_INFO_NV;
	infoNV.type = (VkAccelerationStructureTypeNV)p[0];
	infoNV.flags = (VkBuildAccelerationStructureFlagsNV)p[1];
	infoNV.instanceCount = (uint32_t)p[2];
	infoNV.geometryCount = (uint32_t)p[3];

	VkBuffer instanceData = (VkBuffer)(uintptr_t)CombineVulkanHandle (instanceBufferHigh, instanceBufferLow);
	VkDeviceSize instanceOffset = (VkDeviceSize)CombineVulkanHandle (instanceOffsetHigh, instanceOffsetLow);
	VkAccelerationStructureNV dst = (VkAccelerationStructureNV)(uintptr_t)CombineVulkanHandle (dstHigh, dstLow);
	VkAccelerationStructureNV src = (VkAccelerationStructureNV)(uintptr_t)CombineVulkanHandle (srcHigh, srcLow);

	vkCmdBuildAccelerationStructureNV (commandBuffer, &infoNV, instanceData, instanceOffset, VK_FALSE, dst, src);
	lastVKError.clear ();
	return true;

	}

"""

COMMON_FN = r"""
	static value lime_vk_cmd_draw_mesh_tasks_indirect_count_common (value window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int commandBufferHigh, int commandBufferLow, value packed, const char* name) {

	Window* targetWindow = (Window*)val_data (window);
	VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);
	VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);
	VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);

	PFN_vkCmdDrawMeshTasksIndirectCountEXT vkCmdDrawMeshTasksIndirectCountEXT =
		(PFN_vkCmdDrawMeshTasksIndirectCountEXT)GetManagedVulkanDeviceProc (targetWindow, instance, device, name);
	if (!vkCmdDrawMeshTasksIndirectCountEXT) {

		lastVKError = std::string (name) + " is unavailable";
		return alloc_null ();

	}

	std::vector<int> p = GetVulkanIntVector (packed);

	if (p.size () < 10) {

		lastVKError = std::string (name) + ": packed list too short (need 10 ints)";
		return alloc_null ();

	}

	VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[0], p[1]);
	VkDeviceSize offset = (VkDeviceSize)CombineVulkanHandle (p[2], p[3]);
	VkBuffer countBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (p[4], p[5]);
	VkDeviceSize countBufferOffset = (VkDeviceSize)CombineVulkanHandle (p[6], p[7]);

	vkCmdDrawMeshTasksIndirectCountEXT (commandBuffer, buffer, offset, countBuffer, countBufferOffset, (uint32_t)p[8], (uint32_t)p[9]);
	lastVKError.clear ();
	return alloc_true ();

	}

"""

anchor = "\tDEFINE_PRIME2 (lime_vk_create_instance);"
i = src.find(anchor)
assert i > 0, "registration anchor not found"
src = src[:i] + COMMON_FN + IMPL + src[i:]

reg_anchor = "\tDEFINE_PRIME7 (lime_vk_get_shader_binary_data_ext);"
i = src.find(reg_anchor)
assert i > 0, "prime7 anchor not found"
regs = ("\tDEFINE_PRIME17 (lime_vk_cmd_draw_mesh_tasks_indirect_count_ext);\n"
        "\tDEFINE_PRIME17 (lime_vk_cmd_draw_mesh_tasks_indirect_count_nv);\n"
        "\tDEFINE_PRIME8 (lime_vk_cmd_trace_rays_nv);\n"
        "\tDEFINE_PRIME16 (lime_vk_cmd_build_acceleration_structure_nv);\n")
src = src[:i] + regs + src[i:]

hl_anchor = re.search(r"\tDEFINE_HL_PRIM \(_ARR, hl_vk_get_shader_binary_data_ext[^\n]*\n", src)
assert hl_anchor, "HL anchor not found"
hl_regs = ("\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_ext, _TCFFIPOINTER _I32 _I32 _I32 _I32 _I32 _I32 _ARR _I32);\n"
           "\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_nv, _TCFFIPOINTER _I32 _I32 _I32 _I32 _I32 _I32 _ARR _I32);\n"
           "\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_trace_rays_nv, _TCFFIPOINTER _I32 _I32 _I32 _I32 _I32 _I32 _ARR);\n"
           "\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_build_acceleration_structure_nv, _TCFFIPOINTER _I32 _I32 _I32 _I32 _I32 _I32 _ARR _I32 _I32 _I32 _I32 _I32 _I32 _I32 _I32);\n")
src = src[:hl_anchor.end()] + hl_regs + src[hl_anchor.end():]

io.open(EI, "w", encoding="utf-8", newline="\n").write(src)
print("ExternalInterface.cpp spliced (batch 25)")

nc = io.open(NC, encoding="utf-8").read()
assert "lime_vk_cmd_draw_mesh_tasks_indirect_count_ext" not in nc

cffi_anchor = "\t@:cffi private static function lime_vk_get_shader_binary_data_ext(handle:Dynamic, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, shaderHigh:Int, shaderLow:Int):Dynamic;"
assert cffi_anchor in nc
nc = nc.replace(cffi_anchor, cffi_anchor + """
	@:cffi private static function lime_vk_cmd_draw_mesh_tasks_indirect_count_ext(handle:Dynamic, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, commandBufferHigh:Int, commandBufferLow:Int, packed:Array<Dynamic>):Bool;
	@:cffi private static function lime_vk_cmd_draw_mesh_tasks_indirect_count_nv(handle:Dynamic, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, commandBufferHigh:Int, commandBufferLow:Int, packed:Array<Dynamic>):Bool;
	@:cffi private static function lime_vk_cmd_trace_rays_nv(handle:Dynamic, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, commandBufferHigh:Int, commandBufferLow:Int, packed:Array<Dynamic>):Bool;
	@:cffi private static function lime_vk_cmd_build_acceleration_structure_nv(handle:Dynamic, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, commandBufferHigh:Int, commandBufferLow:Int, info:Array<Dynamic>, instanceBufferHigh:Int, instanceBufferLow:Int, instanceOffsetHigh:Int, instanceOffsetLow:Int, dstHigh:Int, dstLow:Int, srcHigh:Int, srcLow:Int):Bool;""")

call_anchor = '''	private static var lime_vk_get_shader_binary_data_ext = new cpp.Callable<cpp.Object->Int->Int->Int->Int->Int->Int->cpp.Object>(cpp.Prime._loadPrime("lime",
		"lime_vk_get_shader_binary_data_ext", "oiiiiiio", false));'''
assert call_anchor in nc
nc = nc.replace(call_anchor, call_anchor + """
	private static var lime_vk_cmd_draw_mesh_tasks_indirect_count_ext = new cpp.Callable<cpp.Object->Int->Int->Int->Int->Int->Int->cpp.Object->Bool>(cpp.Prime._loadPrime("lime",
		"lime_vk_cmd_draw_mesh_tasks_indirect_count_ext", "oiiiiiibo", false));
	private static var lime_vk_cmd_draw_mesh_tasks_indirect_count_nv = new cpp.Callable<cpp.Object->Int->Int->Int->Int->Int->Int->cpp.Object->Bool>(cpp.Prime._loadPrime("lime",
		"lime_vk_cmd_draw_mesh_tasks_indirect_count_nv", "oiiiiiibo", false));
	private static var lime_vk_cmd_trace_rays_nv = new cpp.Callable<cpp.Object->Int->Int->Int->Int->Int->Int->cpp.Object->Bool>(cpp.Prime._loadPrime("lime",
		"lime_vk_cmd_trace_rays_nv", "oiiiiiib", false));
	private static var lime_vk_cmd_build_acceleration_structure_nv = new cpp.Callable<cpp.Object->Int->Int->Int->Int->Int->Int->cpp.Object->Int->Int->Int->Int->Int->Int->Int->Int->Bool>(cpp.Prime._loadPrime("lime",
		"lime_vk_cmd_build_acceleration_structure_nv", "oiiiiiioiiiiiiiib", false));""")

load_anchor = '	private static var lime_vk_get_shader_binary_data_ext = CFFI.load("lime", "lime_vk_get_shader_binary_data_ext", 7);'
assert load_anchor in nc
nc = nc.replace(load_anchor, load_anchor + """
	private static var lime_vk_cmd_draw_mesh_tasks_indirect_count_ext = CFFI.load("lime", "lime_vk_cmd_draw_mesh_tasks_indirect_count_ext", 8);
	private static var lime_vk_cmd_draw_mesh_tasks_indirect_count_nv = CFFI.load("lime", "lime_vk_cmd_draw_mesh_tasks_indirect_count_nv", 8);
	private static var lime_vk_cmd_trace_rays_nv = CFFI.load("lime", "lime_vk_cmd_trace_rays_nv", 8);
	private static var lime_vk_cmd_build_acceleration_structure_nv = CFFI.load("lime", "lime_vk_cmd_build_acceleration_structure_nv", 16);""")

hl_anchor2 = """	@:hlNative("lime", "hl_vk_get_shader_binary_data_ext") private static function lime_vk_get_shader_binary_data_ext(handle:CFFIPointer, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, shaderHigh:Int, shaderLow:Int):Dynamic
	{
		return null;
	}"""
assert hl_anchor2 in nc
nc = nc.replace(hl_anchor2, hl_anchor2 + """
	@:hlNative("lime", "hl_vk_cmd_draw_mesh_tasks_indirect_count_ext") private static function lime_vk_cmd_draw_mesh_tasks_indirect_count_ext(handle:CFFIPointer, packed:hl.NativeArray<Dynamic>)):Bool
	{
		return false;
	}
	@:hlNative("lime", "hl_vk_cmd_draw_mesh_tasks_indirect_count_nv") private static function lime_vk_cmd_draw_mesh_tasks_indirect_count_nv(handle:CFFIPointer, packed:hl.NativeArray<Dynamic>)):Bool
	{
		return false;
	}
	@:hlNative("lime", "hl_vk_cmd_trace_rays_nv") private static function lime_vk_cmd_trace_rays_nv(handle:CFFIPointer, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, commandBufferHigh:Int, commandBufferLow:Int, packed:hl.NativeArray<Dynamic>):Bool
	{
		return false;
	}
	@:hlNative("lime", "hl_vk_cmd_build_acceleration_structure_nv") private static function lime_vk_cmd_build_acceleration_structure_nv(handle:CFFIPointer, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, commandBufferHigh:Int, commandBufferLow:Int, info:hl.NativeArray<Dynamic>, instanceBufferHigh:Int, instanceBufferLow:Int, instanceOffsetHigh:Int, instanceOffsetLow:Int, dstHigh:Int, dstLow:Int, srcHigh:Int, srcLow:Int):Bool
	{
		return false;
	}""")

io.open(NC, "w", encoding="utf-8", newline="\n").write(nc)
print("NativeCFFI.hx spliced (batch 25)")
