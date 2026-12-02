#!/usr/bin/env python3
"""Batch 8 — 设备特性开启（解锁 1.1/1.2 的可选特性）。

**背景**：`CreateManagedVulkanDevice` 里

```cpp
VkPhysicalDeviceFeatures deviceFeatures;
memset (&deviceFeatures, 0, sizeof (deviceFeatures));
createInfo.pEnabledFeatures = &deviceFeatures;
// createInfo.pNext 从未设置
```

即**所有可选特性都是关闭的**。于是 1.1/1.2 的一大批函数虽然 CFFI 齐了，实际调用
要么返回 `VK_ERROR_FEATURE_NOT_PRESENT`，要么是无效使用：

| 受影响 API | 需要开启的特性 |
|---|---|
| `VKDevice.createTimelineSemaphore` | `timelineSemaphore` (1.2) |
| `VKDevice.getBufferDeviceAddress` | `bufferDeviceAddress` (1.2) |
| `VKCommandBuffer.drawIndexedIndirectCount` | `drawIndirectCount` (1.2) |
| 描述符索引 / bindless 布局 | `descriptorIndexing` + 其 20 个子位 (1.2) |
| `VKDevice.resetQueryPool` | `hostQueryReset` (1.2) |
| `VKDevice.createSamplerYcbcrConversion` | `samplerYcbcrConversion` (1.1) |
| `VKQueue.bindSparse` | `sparseBinding` (1.0 可选) |
| `VKDevice.createSampler(anisotropy)` | `samplerAnisotropy` (1.0 可选) |
| `commandBuffer.dynamicState`(lineWidth 等) | `wideLines` / `depthClamp` / `fillModeNonSolid` (1.0 可选) |

**做法**：新增 `lime_vk_create_device_with_features`，**不动**既有的 `lime_vk_create_device`
（后者仍在旧式逐函数守卫区，改动面大）。特性请求用扁平 `int` 数组表达，C++ 侧一个 switch
把每个 id 映射到对应结构体的位。

**平台策略**：1.1/1.2 特性只在 `apiVersion >= 1.2` 时经
`VkPhysicalDeviceVulkan11Features` / `Vulkan12Features` 的 pNext 链启用（这两个结构体
按规范要求 1.2）；1.1 设备上请求它们会**明确失败**并给出原因，而不是静默失效。
1.0 的可选特性任何版本都能开。

**校验**：先用 `vkGetPhysicalDeviceFeatures2` 查设备支持情况，再逐 id 比对；
不支持的请求直接失败并报出特性名（不静默丢弃）。
"""


FEATURE_TABLE = """
	struct LimeVulkanFeatureState {
		VkPhysicalDeviceFeatures core;
		VkPhysicalDeviceVulkan11Features features11;
		VkPhysicalDeviceVulkan12Features features12;
		bool uses11;
		bool uses12;
	};


	static const char* VulkanDeviceFeatureName (int id) {

		switch (id) {

			case 1: return "sparseBinding";
			case 2: return "samplerAnisotropy";
			case 3: return "depthClamp";
			case 4: return "fillModeNonSolid";
			case 5: return "wideLines";
			case 6: return "depthBounds";
			case 7: return "multiViewport";
			case 8: return "independentBlend";
			case 9: return "dualSrcBlend";
			case 10: return "logicOp";
			case 11: return "geometryShader";
			case 12: return "tessellationShader";
			case 13: return "occlusionQueryPrecise";
			case 14: return "pipelineStatisticsQuery";
			case 15: return "shaderTessellationAndGeometryPointSize";
			case 16: return "alphaToOne";
			case 17: return "variablePointers";
			case 18: return "multiview";
			case 19: return "protectedMemory";
			case 20: return "samplerYcbcrConversion";
			case 21: return "shaderDrawParameters";
			case 22: return "storageBuffer16BitAccess";
			case 23: return "timelineSemaphore";
			case 24: return "bufferDeviceAddress";
			case 25: return "bufferDeviceAddressCaptureReplay";
			case 26: return "drawIndirectCount";
			case 27: return "descriptorIndexing";
			case 28: return "hostQueryReset";
			case 29: return "imagelessFramebuffer";
			case 30: return "separateDepthStencilLayouts";
			case 31: return "scalarBlockLayout";
			case 32: return "uniformBufferStandardLayout";
			case 33: return "shaderSubgroupExtendedTypes";
			case 34: return "samplerFilterMinmax";
			case 35: return "storageBuffer8BitAccess";
			case 36: return "shaderFloat16";
			case 37: return "shaderInt8";
			case 38: return "vulkanMemoryModel";
			case 39: return "shaderOutputViewportIndex";
			case 40: return "shaderOutputLayer";
			default: return "<unknown>";

		}

	}


	static bool ApplyVulkanDeviceFeature (int id, LimeVulkanFeatureState& state) {

		switch (id) {

			// ---- Vulkan 1.0 optional features ----
			case 1: state.core.sparseBinding = VK_TRUE; return true;
			case 2: state.core.samplerAnisotropy = VK_TRUE; return true;
			case 3: state.core.depthClamp = VK_TRUE; return true;
			case 4: state.core.fillModeNonSolid = VK_TRUE; return true;
			case 5: state.core.wideLines = VK_TRUE; return true;
			case 6: state.core.depthBounds = VK_TRUE; return true;
			case 7: state.core.multiViewport = VK_TRUE; return true;
			case 8: state.core.independentBlend = VK_TRUE; return true;
			case 9: state.core.dualSrcBlend = VK_TRUE; return true;
			case 10: state.core.logicOp = VK_TRUE; return true;
			case 11: state.core.geometryShader = VK_TRUE; return true;
			case 12: state.core.tessellationShader = VK_TRUE; return true;
			case 13: state.core.occlusionQueryPrecise = VK_TRUE; return true;
			case 14: state.core.pipelineStatisticsQuery = VK_TRUE; return true;
			case 15: state.core.shaderTessellationAndGeometryPointSize = VK_TRUE; return true;
			case 16: state.core.alphaToOne = VK_TRUE; return true;

			// ---- Vulkan 1.1 (promoted struct, requires 1.2) ----
			case 17:
				state.features11.variablePointersStorageBuffer = VK_TRUE;
				state.features11.variablePointers = VK_TRUE;
				state.uses11 = true;
				return true;
			case 18:
				state.features11.multiview = VK_TRUE;
				state.features11.multiviewGeometryShader = VK_TRUE;
				state.features11.multiviewTessellationShader = VK_TRUE;
				state.uses11 = true;
				return true;
			case 19: state.features11.protectedMemory = VK_TRUE; state.uses11 = true; return true;
			case 20: state.features11.samplerYcbcrConversion = VK_TRUE; state.uses11 = true; return true;
			case 21: state.features11.shaderDrawParameters = VK_TRUE; state.uses11 = true; return true;
			case 22:
				state.features11.storageBuffer16BitAccess = VK_TRUE;
				state.features11.uniformAndStorageBuffer16BitAccess = VK_TRUE;
				state.uses11 = true;
				return true;

			// ---- Vulkan 1.2 (promoted struct, requires 1.2) ----
			case 23: state.features12.timelineSemaphore = VK_TRUE; state.uses12 = true; return true;
			case 24:
				state.features12.bufferDeviceAddress = VK_TRUE;
				state.features12.bufferDeviceAddressMultiDevice = VK_TRUE;
				state.uses12 = true;
				return true;
			case 25: state.features12.bufferDeviceAddressCaptureReplay = VK_TRUE; state.uses12 = true; return true;
			case 26: state.features12.drawIndirectCount = VK_TRUE; state.uses12 = true; return true;
			case 27:
				// 整个描述符索引块（bindless 需要）
				state.features12.descriptorIndexing = VK_TRUE;
				state.features12.shaderInputAttachmentArrayDynamicIndexing = VK_TRUE;
				state.features12.shaderUniformTexelBufferArrayDynamicIndexing = VK_TRUE;
				state.features12.shaderStorageTexelBufferArrayDynamicIndexing = VK_TRUE;
				state.features12.shaderUniformBufferArrayNonUniformIndexing = VK_TRUE;
				state.features12.shaderSampledImageArrayNonUniformIndexing = VK_TRUE;
				state.features12.shaderStorageBufferArrayNonUniformIndexing = VK_TRUE;
				state.features12.shaderStorageImageArrayNonUniformIndexing = VK_TRUE;
				state.features12.shaderInputAttachmentArrayNonUniformIndexing = VK_TRUE;
				state.features12.shaderUniformTexelBufferArrayNonUniformIndexing = VK_TRUE;
				state.features12.shaderStorageTexelBufferArrayNonUniformIndexing = VK_TRUE;
				state.features12.descriptorBindingUniformBufferUpdateAfterBind = VK_TRUE;
				state.features12.descriptorBindingSampledImageUpdateAfterBind = VK_TRUE;
				state.features12.descriptorBindingStorageImageUpdateAfterBind = VK_TRUE;
				state.features12.descriptorBindingStorageBufferUpdateAfterBind = VK_TRUE;
				state.features12.descriptorBindingUniformTexelBufferUpdateAfterBind = VK_TRUE;
				state.features12.descriptorBindingStorageTexelBufferUpdateAfterBind = VK_TRUE;
				state.features12.descriptorBindingUpdateUnusedWhilePending = VK_TRUE;
				state.features12.descriptorBindingPartiallyBound = VK_TRUE;
				state.features12.descriptorBindingVariableDescriptorCount = VK_TRUE;
				state.features12.runtimeDescriptorArray = VK_TRUE;
				state.uses12 = true;
				return true;
			case 28: state.features12.hostQueryReset = VK_TRUE; state.uses12 = true; return true;
			case 29: state.features12.imagelessFramebuffer = VK_TRUE; state.uses12 = true; return true;
			case 30: state.features12.separateDepthStencilLayouts = VK_TRUE; state.uses12 = true; return true;
			case 31: state.features12.scalarBlockLayout = VK_TRUE; state.uses12 = true; return true;
			case 32: state.features12.uniformBufferStandardLayout = VK_TRUE; state.uses12 = true; return true;
			case 33: state.features12.shaderSubgroupExtendedTypes = VK_TRUE; state.uses12 = true; return true;
			case 34: state.features12.samplerFilterMinmax = VK_TRUE; state.uses12 = true; return true;
			case 35:
				state.features12.storageBuffer8BitAccess = VK_TRUE;
				state.features12.uniformAndStorageBuffer8BitAccess = VK_TRUE;
				state.uses12 = true;
				return true;
			case 36: state.features12.shaderFloat16 = VK_TRUE; state.uses12 = true; return true;
			case 37: state.features12.shaderInt8 = VK_TRUE; state.uses12 = true; return true;
			case 38: state.features12.vulkanMemoryModel = VK_TRUE; state.uses12 = true; return true;
			case 39: state.features12.shaderOutputViewportIndex = VK_TRUE; state.uses12 = true; return true;
			case 40: state.features12.shaderOutputLayer = VK_TRUE; state.uses12 = true; return true;

			default: return false;

		}

	}


	// 逐位比较：requested 中置位的项，supported 中必须也置位。
	// 所有 *Features* 结构体在 sType/pNext 之后都是连续 VkBool32，
	// 因此可以直接按字比较（复用 vulkanFeatureDataOffset）。
	static const VkBool32* VulkanFeatureBits (const void* structure) {

		return (const VkBool32*)((const char*)structure + vulkanFeatureDataOffset);

	}


	static bool VulkanFeatureBitsSatisfied (const void* requested, const void* supported, size_t structureSize) {

		const VkBool32* want = VulkanFeatureBits (requested);
		const VkBool32* have = VulkanFeatureBits (supported);
		size_t words = (structureSize - vulkanFeatureDataOffset) / sizeof (VkBool32);

		for (size_t i = 0; i < words; ++i) {

			if (want[i] != VK_FALSE && have[i] == VK_FALSE) return false;

		}

		return true;

	}
"""


EXTRA_HELPERS = FEATURE_TABLE


FUNCS = [
    dict(
        name="create_device_with_features",
        kind="obj",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "queueFamilyIndex", "queueFamilyIndex"),
                ("value", "extensions", "extensions"), ("value", "features", "features")],
        body="""
LogVulkanNativeBootstrap ("lime_vk_create_device_with_features: begin");

std::vector<std::string> deviceExtensions = Get%%H%%VulkanDeviceExtensions (extensions);
std::vector<int> featureRequests = Get%%H%%VulkanIntVector (features);

LimeVulkanFeatureState requestedState;
memset (&requestedState, 0, sizeof (requestedState));

for (size_t i = 0; i < featureRequests.size (); ++i) {

    if (!ApplyVulkanDeviceFeature (featureRequests[i], requestedState)) {

        lastVKError = std::string ("Unknown Vulkan device feature id ") + std::to_string (featureRequests[i]);
        return %%N%%;

    }

}

// 1.1/1.2 的合并特性结构体按规范要求设备 API 版本 >= 1.2
if (requestedState.uses11 || requestedState.uses12) {

    PFN_vkGetPhysicalDeviceProperties vkGetPhysicalDeviceProperties =
        (PFN_vkGetPhysicalDeviceProperties)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceProperties");
    if (!vkGetPhysicalDeviceProperties) {

        lastVKError = "vkGetPhysicalDeviceProperties is unavailable";
        return %%N%%;

    }

    VkPhysicalDeviceProperties properties;
    memset (&properties, 0, sizeof (properties));
    vkGetPhysicalDeviceProperties (physicalDevice, &properties);

    if (VK_VERSION_MAJOR (properties.apiVersion) < 1
        || (VK_VERSION_MAJOR (properties.apiVersion) == 1 && VK_VERSION_MINOR (properties.apiVersion) < 2)) {

        lastVKError = "Vulkan 1.1/1.2 features require a 1.2 device; use the extension feature structs on 1.1 hardware";
        return %%N%%;

    }

}

// 查询设备实际支持情况（用同一套链，逐位比对），不支持的请求直接报错而不是静默丢弃
LimeVulkanFeatureState supportedState;
memset (&supportedState, 0, sizeof (supportedState));

if (!featureRequests.empty ()) {

    PFN_vkGetPhysicalDeviceFeatures2 vkGetPhysicalDeviceFeatures2 =
        (PFN_vkGetPhysicalDeviceFeatures2)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceFeatures2");
    if (!vkGetPhysicalDeviceFeatures2) {

        lastVKError = "vkGetPhysicalDeviceFeatures2 is unavailable; cannot validate device features";
        return %%N%%;

    }

    void* queryChain = 0;
    if (requestedState.uses12) {

        supportedState.features12.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES;
        supportedState.features12.pNext = queryChain;
        queryChain = &supportedState.features12;

    }
    if (requestedState.uses11) {

        supportedState.features11.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES;
        supportedState.features11.pNext = queryChain;
        queryChain = &supportedState.features11;

    }

    VkPhysicalDeviceFeatures2 queryFeatures;
    memset (&queryFeatures, 0, sizeof (queryFeatures));
    queryFeatures.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2;
    queryFeatures.pNext = queryChain;
    vkGetPhysicalDeviceFeatures2 (physicalDevice, &queryFeatures);
    supportedState.core = queryFeatures.features;

    for (size_t i = 0; i < featureRequests.size (); ++i) {

        LimeVulkanFeatureState single;
        memset (&single, 0, sizeof (single));
        if (!ApplyVulkanDeviceFeature (featureRequests[i], single)) continue;

        bool satisfied = VulkanFeatureBitsSatisfied (&single.core, &supportedState.core, sizeof (VkPhysicalDeviceFeatures));

        if (satisfied && single.uses11) {

            satisfied = VulkanFeatureBitsSatisfied (&single.features11, &supportedState.features11,
                sizeof (VkPhysicalDeviceVulkan11Features));

        }
        if (satisfied && single.uses12) {

            satisfied = VulkanFeatureBitsSatisfied (&single.features12, &supportedState.features12,
                sizeof (VkPhysicalDeviceVulkan12Features));

        }

        if (!satisfied) {

            lastVKError = std::string ("Vulkan physical device does not support the requested feature: ")
                + VulkanDeviceFeatureName (featureRequests[i]);
            return %%N%%;

        }

    }

}

void* enabledChain = 0;
if (requestedState.uses12) {

    requestedState.features12.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES;
    requestedState.features12.pNext = enabledChain;
    enabledChain = &requestedState.features12;

}
if (requestedState.uses11) {

    requestedState.features11.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES;
    requestedState.features11.pNext = enabledChain;
    enabledChain = &requestedState.features11;

}

VkDevice device = VK_NULL_HANDLE;
VkQueue queue = VK_NULL_HANDLE;

if (!CreateManagedVulkanDevice (targetWindow, instance, physicalDevice, queueFamilyIndex, deviceExtensions,
    &requestedState.core, enabledChain, &device, &queue)) {

    LogVulkanNativeBootstrap ("lime_vk_create_device_with_features: device creation failed");
    return %%N%%;

}

LogVulkanNativeBootstrap ("lime_vk_create_device_with_features: success");

value result = alloc_empty_object ();
alloc_field (result, val_id ("handle"), %%H%%CreateVulkanHandleValue ((uint64_t)(uintptr_t)device));
alloc_field (result, val_id ("queue"), %%H%%CreateVulkanHandleValue ((uint64_t)(uintptr_t)queue));
alloc_field (result, val_id ("queueFamilyIndex"), alloc_int (queueFamilyIndex));
alloc_field (result, val_id ("featureCount"), alloc_int ((int)featureRequests.size ()));
return result;
""",
    ),
]

FUNCS.append(
    dict(
        name="allocate_memory_ex",
        kind="obj",
        hdr="inst_dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "sizeHigh", "sizeHigh"), ("int", "sizeLow", "sizeLow"),
                ("int", "memoryTypeBits", "memoryTypeBits"), ("int", "properties", "properties"),
                ("int", "allocateFlags", "allocateFlags")],
        body="""
// 与 lime_vk_allocate_memory 相同，但可以链 VkMemoryAllocateFlagsInfo ——
// buffer device address 要求显存以 VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT 分配。
uint64_t size = CombineVulkanHandle (sizeHigh, sizeLow);
uint32_t memoryTypeIndex = 0;
if (!FindManagedVulkanMemoryType (targetWindow, instance, physicalDevice, (uint32_t)memoryTypeBits,
    (VkMemoryPropertyFlags)properties, &memoryTypeIndex)) {

    return %%N%%;

}

PFN_vkAllocateMemory vkAllocateMemory = (PFN_vkAllocateMemory)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkAllocateMemory");
if (!vkAllocateMemory) return %%N%%;

VkMemoryAllocateFlagsInfo allocateFlagsInfo;
memset (&allocateFlagsInfo, 0, sizeof (allocateFlagsInfo));

VkMemoryAllocateInfo allocateInfo;
memset (&allocateInfo, 0, sizeof (allocateInfo));
allocateInfo.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
allocateInfo.allocationSize = (VkDeviceSize)size;
allocateInfo.memoryTypeIndex = memoryTypeIndex;

if (allocateFlags != 0) {

    allocateFlagsInfo.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO;
    allocateFlagsInfo.flags = (VkMemoryAllocateFlags)allocateFlags;
    allocateInfo.pNext = &allocateFlagsInfo;

}

VkDeviceMemory memory = VK_NULL_HANDLE;
VkResult result = vkAllocateMemory (device, &allocateInfo, 0, &memory);
if (result != VK_SUCCESS) {

    lastVKError = "vkAllocateMemory failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanMemoryValue (memory, memoryTypeIndex);
""",
    ),
)
