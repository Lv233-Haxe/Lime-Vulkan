# -*- coding: utf-8 -*-
"""批 24 拼接:vkCreateShadersEXT + vkGetShaderBinaryDataEXT (neko + HL)。

契约:
  lime_vk_create_shaders_ext(window, iH, iL, dH, dL,
      infos,      # 扁平 6 int/条: flags, stage, nextStage, codeType, setLayoutCount, pushConstantRangeCount
      codes,      # 每条 shader 一个 haxe.io.Bytes (SPIR-V)
      names,      # 每条 shader 一个入口点名
      setLayouts, # 拼接的 (low, high) 句柄对, 按每条的 setLayoutCount 顺序消费
      pushRanges) # 拼接的 VkPushConstantRange 三元组 (offset, size, stageFlags)
  -> [count, low0, high0, low1, high1, ...]   (低字在前, 与 swapchain 出参契约一致)

  lime_vk_get_shader_binary_data_ext(window, iH, iL, dH, dL, sH, sL)
  -> [byteCount, b0, b1, ...]
"""
import io, re, sys

EI = r"D:\Lime-8.4.0-preview\project\src\ExternalInterface.cpp"
NC = r"D:\Lime-8.4.0-preview\src\lime\_internal\backend\native\NativeCFFI.hx"

src = io.open(EI, encoding="utf-8").read()
if "lime_vk_create_shaders_ext" in src:
    print("!! batch 24 already spliced")
    sys.exit(0)

NEKO_HL_IMPL = r"""
	// ---- 批 24:VK_EXT_shader_object 创建/二进制 ----

	value lime_vk_create_shaders_ext (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		value infos, value codes, value names, value setLayouts, value pushRanges) {

	Window* targetWindow = (Window*)val_data (window);
	VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);
	VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);

	if (!targetWindow || !instance || !device) {

		lastVKError = "Missing Vulkan window, instance, or device";
		return alloc_null ();

	}

	PFN_vkCreateShadersEXT vkCreateShadersEXT =
		(PFN_vkCreateShadersEXT)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCreateShadersEXT");
	if (!vkCreateShadersEXT) {

		lastVKError = "vkCreateShadersEXT is unavailable";
		return alloc_null ();

	}

	std::vector<int> packedInfos = GetVulkanIntVector (infos);
	uint32_t shaderCount = (uint32_t)(packedInfos.size () / 6);

	if (shaderCount == 0) {

		lastVKError = "vkCreateShadersEXT: no create infos";
		return alloc_null ();

	}

	// SPIR-V: one haxe.io.Bytes per shader
	std::vector<std::vector<unsigned char>> codeStorage (shaderCount);

	if (codes != 0 && val_is_array (codes) && val_array_size (codes) >= (int)shaderCount) {

		value* codeItems = val_array_ptr (codes);

		for (uint32_t i = 0; i < shaderCount; ++i) {

			value item = codeItems[i];

			if (item != 0 && item != val_null) {

				CffiBytes bytes = getByteData (item);
				codeStorage[i].assign (bytes.data, bytes.data + bytes.length);

			}

		}

	}

	// entry point names: one string per shader
	std::vector<std::string> nameStorage (shaderCount);

	if (names != 0 && val_is_array (names) && val_array_size (names) >= (int)shaderCount) {

		value* nameItems = val_array_ptr (names);

		for (uint32_t i = 0; i < shaderCount; ++i) {

			value item = nameItems[i];

			if (item != 0 && item != val_null) {

				nameStorage[i] = std::string (val_string (item));

			}

		}

	}

	std::vector<int> layoutList = GetVulkanIntVector (setLayouts);
	std::vector<int> rangeList = GetVulkanIntVector (pushRanges);

	size_t layoutNeeded = 0;
	size_t rangeNeeded = 0;

	for (uint32_t i = 0; i < shaderCount; ++i) {

		layoutNeeded += (size_t)packedInfos[i * 6 + 4] * 2;
		rangeNeeded += (size_t)packedInfos[i * 6 + 5] * 3;

	}

	if (layoutList.size () < layoutNeeded || rangeList.size () < rangeNeeded) {

		lastVKError = "vkCreateShadersEXT: setLayouts/pushRanges flat lists too short";
		return alloc_null ();

	}

	std::vector<VkShaderCreateInfoEXT> createInfos (shaderCount);
	size_t layoutPos = 0;
	size_t rangePos = 0;

	for (uint32_t i = 0; i < shaderCount; ++i) {

		VkShaderCreateInfoEXT& info = createInfos[i];
		memset (&info, 0, sizeof (info));
		info.sType = VK_STRUCTURE_TYPE_SHADER_CREATE_INFO_EXT;
		info.flags = (VkShaderCreateFlagsEXT)packedInfos[i * 6 + 0];
		info.stage = (VkShaderStageFlagBits)packedInfos[i * 6 + 1];
		info.nextStage = (VkShaderStageFlags)packedInfos[i * 6 + 2];
		info.codeType = (VkShaderCodeTypeEXT)packedInfos[i * 6 + 3];
		info.codeSize = codeStorage[i].size ();
		info.pCode = codeStorage[i].data ();
		info.pName = nameStorage[i].c_str ();
		info.setLayoutCount = (uint32_t)packedInfos[i * 6 + 4];
		info.pSetLayouts = info.setLayoutCount ? (const VkDescriptorSetLayout*)(layoutList.data () + layoutPos) : 0;
		layoutPos += (size_t)info.setLayoutCount * 2;
		info.pushConstantRangeCount = (uint32_t)packedInfos[i * 6 + 5];
		info.pPushConstantRanges = info.pushConstantRangeCount ? (const VkPushConstantRange*)(rangeList.data () + rangePos) : 0;
		rangePos += (size_t)info.pushConstantRangeCount * 3;

	}

	std::vector<VkShaderEXT> shaders (shaderCount, 0);
	VkResult result = vkCreateShadersEXT (device, shaderCount, createInfos.data (), 0, shaders.data ());

	if (result != VK_SUCCESS) {

		lastVKError = "vkCreateShadersEXT failed with VkResult " + std::to_string ((int)result);
		return alloc_null ();

	}

	std::vector<int> outData;
	outData.push_back ((int)shaderCount);

	for (uint32_t i = 0; i < shaderCount; ++i) {

		outData.push_back ((int)(uint32_t)((uint64_t)(uintptr_t)shaders[i]));
		outData.push_back ((int)(uint32_t)(((uint64_t)(uintptr_t)shaders[i]) >> 32));

	}

	lastVKError.clear ();
	return CreateVulkanIntVectorValue (outData);

	}


	HL_PRIM vdynamic* HL_NAME(hl_vk_create_shaders_ext) (HL_CFFIPointer* window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, hl_varray* infos, hl_varray* codes, hl_varray* names, hl_varray* setLayouts,
		hl_varray* pushRanges) {

	Window* targetWindow = (Window*)window->ptr;
	VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);
	VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);

	if (!targetWindow || !instance || !device) {

		lastVKError = "Missing Vulkan window, instance, or device";
		return 0;

	}

	PFN_vkCreateShadersEXT vkCreateShadersEXT =
		(PFN_vkCreateShadersEXT)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCreateShadersEXT");
	if (!vkCreateShadersEXT) {

		lastVKError = "vkCreateShadersEXT is unavailable";
		return 0;

	}

	std::vector<int> packedInfos = GetHLVulkanIntVector (infos);
	uint32_t shaderCount = (uint32_t)(packedInfos.size () / 6);

	if (shaderCount == 0) {

		lastVKError = "vkCreateShadersEXT: no create infos";
		return 0;

	}

	std::vector<std::vector<unsigned char>> codeStorage (shaderCount);

	if (codes != 0 && codes->size >= (int)shaderCount) {

		Bytes** codeItems = hl_aptr (codes, Bytes*);

		for (uint32_t i = 0; i < shaderCount; ++i) {

			Bytes* item = codeItems[i];

			if (item && item->b) {

				codeStorage[i].assign (item->b, item->b + item->length);

			}

		}

	}

	std::vector<std::string> nameStorage (shaderCount);

	if (names != 0 && names->size >= (int)shaderCount) {

		hl_vstring** nameItems = hl_aptr (names, hl_vstring*);

		for (uint32_t i = 0; i < shaderCount; ++i) {

			hl_vstring* item = nameItems[i];

			if (item) {

				const char* text = GetHLVulkanString (item);
				nameStorage[i] = text ? std::string (text) : std::string ();

			}

		}

	}

	std::vector<int> layoutList = GetHLVulkanIntVector (setLayouts);
	std::vector<int> rangeList = GetHLVulkanIntVector (pushRanges);

	size_t layoutNeeded = 0;
	size_t rangeNeeded = 0;

	for (uint32_t i = 0; i < shaderCount; ++i) {

		layoutNeeded += (size_t)packedInfos[i * 6 + 4] * 2;
		rangeNeeded += (size_t)packedInfos[i * 6 + 5] * 3;

	}

	if (layoutList.size () < layoutNeeded || rangeList.size () < rangeNeeded) {

		lastVKError = "vkCreateShadersEXT: setLayouts/pushRanges flat lists too short";
		return 0;

	}

	std::vector<VkShaderCreateInfoEXT> createInfos (shaderCount);
	size_t layoutPos = 0;
	size_t rangePos = 0;

	for (uint32_t i = 0; i < shaderCount; ++i) {

		VkShaderCreateInfoEXT& info = createInfos[i];
		memset (&info, 0, sizeof (info));
		info.sType = VK_STRUCTURE_TYPE_SHADER_CREATE_INFO_EXT;
		info.flags = (VkShaderCreateFlagsEXT)packedInfos[i * 6 + 0];
		info.stage = (VkShaderStageFlagBits)packedInfos[i * 6 + 1];
		info.nextStage = (VkShaderStageFlags)packedInfos[i * 6 + 2];
		info.codeType = (VkShaderCodeTypeEXT)packedInfos[i * 6 + 3];
		info.codeSize = codeStorage[i].size ();
		info.pCode = codeStorage[i].data ();
		info.pName = nameStorage[i].c_str ();
		info.setLayoutCount = (uint32_t)packedInfos[i * 6 + 4];
		info.pSetLayouts = info.setLayoutCount ? (const VkDescriptorSetLayout*)(layoutList.data () + layoutPos) : 0;
		layoutPos += (size_t)info.setLayoutCount * 2;
		info.pushConstantRangeCount = (uint32_t)packedInfos[i * 6 + 5];
		info.pPushConstantRanges = info.pushConstantRangeCount ? (const VkPushConstantRange*)(rangeList.data () + rangePos) : 0;
		rangePos += (size_t)info.pushConstantRangeCount * 3;

	}

	std::vector<VkShaderEXT> shaders (shaderCount, 0);
	VkResult result = vkCreateShadersEXT (device, shaderCount, createInfos.data (), 0, shaders.data ());

	if (result != VK_SUCCESS) {

		lastVKError = "vkCreateShadersEXT failed with VkResult " + std::to_string ((int)result);
		return 0;

	}

	hl_varray* out = (hl_varray*)hl_alloc_array (&hlt_i32, 1 + (int)shaderCount * 2);
	int* outData = hl_aptr (out, int);
	outData[0] = (int)shaderCount;

	for (uint32_t i = 0; i < shaderCount; ++i) {

		outData[1 + i * 2] = (int)(uint32_t)((uint64_t)(uintptr_t)shaders[i]);
		outData[2 + i * 2] = (int)(uint32_t)(((uint64_t)(uintptr_t)shaders[i]) >> 32);

	}

	lastVKError.clear ();
	return out;

	}


	value lime_vk_get_shader_binary_data_ext (value window, int instanceHigh, int instanceLow, int deviceHigh, int deviceLow,
		int shaderHigh, int shaderLow) {

	Window* targetWindow = (Window*)val_data (window);
	VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);
	VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);

	if (!targetWindow || !instance || !device) {

		lastVKError = "Missing Vulkan window, instance, or device";
		return alloc_null ();

	}

	PFN_vkGetShaderBinaryDataEXT vkGetShaderBinaryDataEXT =
		(PFN_vkGetShaderBinaryDataEXT)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetShaderBinaryDataEXT");
	if (!vkGetShaderBinaryDataEXT) {

		lastVKError = "vkGetShaderBinaryDataEXT is unavailable";
		return alloc_null ();

	}

	VkShaderEXT shader = (VkShaderEXT)(uintptr_t)CombineVulkanHandle (shaderHigh, shaderLow);

	size_t dataSize = 0;
	VkResult result = vkGetShaderBinaryDataEXT (device, shader, &dataSize, 0);

	if (result != VK_SUCCESS) {

		lastVKError = "vkGetShaderBinaryDataEXT (size query) failed with VkResult " + std::to_string ((int)result);
		return alloc_null ();

	}

	std::vector<int> outData;
	outData.push_back ((int)dataSize);

	if (dataSize > 0) {

		std::vector<unsigned char> data (dataSize);
		result = vkGetShaderBinaryDataEXT (device, shader, &dataSize, data.data ());

		if (result != VK_SUCCESS) {

			lastVKError = "vkGetShaderBinaryDataEXT (fetch) failed with VkResult " + std::to_string ((int)result);
			return alloc_null ();

		}

		for (size_t i = 0; i < dataSize; ++i) {

			outData.push_back ((int)data[i]);

		}

	}

	lastVKError.clear ();
	return CreateVulkanIntVectorValue (outData);

	}


	HL_PRIM vdynamic* HL_NAME(hl_vk_get_shader_binary_data_ext) (HL_CFFIPointer* window, int instanceHigh, int instanceLow,
		int deviceHigh, int deviceLow, int shaderHigh, int shaderLow) {

	Window* targetWindow = (Window*)window->ptr;
	VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);
	VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);

	if (!targetWindow || !instance || !device) {

		lastVKError = "Missing Vulkan window, instance, or device";
		return 0;

	}

	PFN_vkGetShaderBinaryDataEXT vkGetShaderBinaryDataEXT =
		(PFN_vkGetShaderBinaryDataEXT)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetShaderBinaryDataEXT");
	if (!vkGetShaderBinaryDataEXT) {

		lastVKError = "vkGetShaderBinaryDataEXT is unavailable";
		return 0;

	}

	VkShaderEXT shader = (VkShaderEXT)(uintptr_t)CombineVulkanHandle (shaderHigh, shaderLow);

	size_t dataSize = 0;
	VkResult result = vkGetShaderBinaryDataEXT (device, shader, &dataSize, 0);

	if (result != VK_SUCCESS) {

		lastVKError = "vkGetShaderBinaryDataEXT (size query) failed with VkResult " + std::to_string ((int)result);
		return 0;

	}

	hl_varray* out = (hl_varray*)hl_alloc_array (&hlt_i32, 1 + (int)dataSize);
	int* outData = hl_aptr (out, int);
	outData[0] = (int)dataSize;

	if (dataSize > 0) {

		std::vector<unsigned char> data (dataSize);
		result = vkGetShaderBinaryDataEXT (device, shader, &dataSize, data.data ());

		if (result != VK_SUCCESS) {

			lastVKError = "vkGetShaderBinaryDataEXT (fetch) failed with VkResult " + std::to_string ((int)result);
			return 0;

		}

		for (size_t i = 0; i < dataSize; ++i) {

			outData[1 + i] = (int)data[i];

		}

	}

	lastVKError.clear ();
	return out;

	}

"""

anchor = "\tDEFINE_PRIME2 (lime_vk_create_instance);"
i = src.find(anchor)
assert i > 0, "registration anchor not found"
# 插入实现到注册区之前(缩进对齐:实现块在 namespace 内,带一个 tab)
src = src[:i] + NEKO_HL_IMPL + src[i:]

reg_anchor = "\tDEFINE_PRIME9 (lime_vk_cmd_set_sample_mask_ext);"
i = src.find(reg_anchor)
assert i > 0, "prime9 anchor not found"
regs = "\tDEFINE_PRIME10 (lime_vk_create_shaders_ext);\n\tDEFINE_PRIME7 (lime_vk_get_shader_binary_data_ext);\n"
src = src[:i] + regs + src[i:]

hl_anchor = re.search(r"\tDEFINE_HL_PRIM \(_DYN, hl_vk_create_device_with_features[^\n]*\n", src)
assert hl_anchor, "HL registration anchor not found"
hl_regs = ("\tDEFINE_HL_PRIM (_ARR, hl_vk_create_shaders_ext, _TCFFIPOINTER _I32 _I32 _I32 _I32 _ARR _ARR _ARR _ARR _ARR);\n"
           "\tDEFINE_HL_PRIM (_ARR, hl_vk_get_shader_binary_data_ext, _TCFFIPOINTER _I32 _I32 _I32 _I32 _I32 _I32);\n")
src = src[:hl_anchor.end()] + hl_regs + src[hl_anchor.end():]

io.open(EI, "w", encoding="utf-8", newline="\n").write(src)
print("ExternalInterface.cpp spliced")

# ---- NativeCFFI.hx 4 sites x 2 ----
nc = io.open(NC, encoding="utf-8").read()
assert "lime_vk_create_shaders_ext" not in nc, "NativeCFFI already has batch 24"

# @:cffi declarations(插到 lime_vk_create_device_with_features 声明后)
cffi_anchor = '@:cffi private static function lime_vk_create_device_with_features(handle:Dynamic, instanceHigh:Int, instanceLow:Int, physicalDeviceHigh:Int, physicalDeviceLow:Int, queueFamilyIndex:Int, extensions:Array<Dynamic>, features:Array<Dynamic>, extFeatureSTypes:Array<Dynamic>, extFeatureWords:Array<Dynamic>):Dynamic;'
assert cffi_anchor in nc
nc = nc.replace(cffi_anchor, cffi_anchor + """
	@:cffi private static function lime_vk_create_shaders_ext(handle:Dynamic, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, infos:Array<Dynamic>, codes:Array<Dynamic>, names:Array<Dynamic>, setLayouts:Array<Dynamic>, pushRanges:Array<Dynamic>):Dynamic;
	@:cffi private static function lime_vk_get_shader_binary_data_ext(handle:Dynamic, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, shaderHigh:Int, shaderLow:Int):Dynamic;""")

# cpp.Callable(插到同一条 cpp.Callable 定义之后)
call_anchor = '''	private static var lime_vk_create_device_with_features = new cpp.Callable<cpp.Object->Int->Int->Int->Int->Int->cpp.Object->cpp.Object->cpp.Object->cpp.Object->cpp.Object>(cpp.Prime._loadPrime("lime",
		"lime_vk_create_device_with_features", "oiiiiiooooo", false));'''
assert call_anchor in nc
nc = nc.replace(call_anchor, call_anchor + """
	private static var lime_vk_create_shaders_ext = new cpp.Callable<cpp.Object->Int->Int->Int->Int->cpp.Object->cpp.Object->cpp.Object->cpp.Object->cpp.Object->cpp.Object>(cpp.Prime._loadPrime("lime",
		"lime_vk_create_shaders_ext", "oiiiioooooo", false));
	private static var lime_vk_get_shader_binary_data_ext = new cpp.Callable<cpp.Object->Int->Int->Int->Int->Int->Int->cpp.Object>(cpp.Prime._loadPrime("lime",
		"lime_vk_get_shader_binary_data_ext", "oiiiiiio", false));""")

# CFFI.load(HL neko 目标,插到同一条 load 之后)
load_anchor = '	private static var lime_vk_create_device_with_features = CFFI.load("lime", "lime_vk_create_device_with_features", 10);'
assert load_anchor in nc
nc = nc.replace(load_anchor, load_anchor + """
	private static var lime_vk_create_shaders_ext = CFFI.load("lime", "lime_vk_create_shaders_ext", 10);
	private static var lime_vk_get_shader_binary_data_ext = CFFI.load("lime", "lime_vk_get_shader_binary_data_ext", 7);""")

# @:hlNative(插到同一条 hlNative 声明后)
hl_anchor2 = '@:hlNative("lime", "hl_vk_create_device_with_features") private static function lime_vk_create_device_with_features(handle:CFFIPointer, instanceHigh:Int, instanceLow:Int, physicalDeviceHigh:Int, physicalDeviceLow:Int, queueFamilyIndex:Int, extensions:hl.NativeArray<Dynamic>, features:hl.NativeArray<Dynamic>, extFeatureSTypes:hl.NativeArray<Dynamic>, extFeatureWords:hl.NativeArray<Dynamic>):Dynamic'
assert hl_anchor2 in nc
nc = nc.replace(hl_anchor2, hl_anchor2 + """
	@:hlNative("lime", "hl_vk_create_shaders_ext") private static function lime_vk_create_shaders_ext(handle:CFFIPointer, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, infos:hl.NativeArray<Dynamic>, codes:hl.NativeArray<Dynamic>, names:hl.NativeArray<Dynamic>, setLayouts:hl.NativeArray<Dynamic>, pushRanges:hl.NativeArray<Dynamic>):Dynamic
	{
		return null;
	}
	@:hlNative("lime", "hl_vk_get_shader_binary_data_ext") private static function lime_vk_get_shader_binary_data_ext(handle:CFFIPointer, instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, shaderHigh:Int, shaderLow:Int):Dynamic
	{
		return null;
	}""")

io.open(NC, "w", encoding="utf-8", newline="\n").write(nc)
print("NativeCFFI.hx spliced")
