#!/usr/bin/env python3
"""Batch 6 — Vulkan 1.1/1.2 收尾：RenderPass2 全家、DescriptorUpdateTemplate、
Properties2 家族、外部互操作、YCbCr、Device Groups。

导入方式与 vk_batch5.py 相同（vk_gen.py 自动加载所有 vk_batch*.py）。
"""


EXTRA_HELPERS = r"""

// Bytes 参数访问：neko 侧是包装类 Bytes(value)，HL 侧直接是 Bytes*。
static int GetVulkanBytesLength (value bytes) {

    Bytes data (bytes);
    return data.length;

}


static int HLGetVulkanBytesLength (Bytes* bytes) {

    return bytes ? bytes->length : 0;

}


static vbyte* GetVulkanBytesPointer (value bytes, int byteOffset) {

    Bytes data (bytes);
    if (!data.b) return 0;
    return data.b + byteOffset;

}


static vbyte* HLGetVulkanBytesPointer (Bytes* bytes, int byteOffset) {

    if (!bytes || !bytes->b) return 0;
    return bytes->b + byteOffset;

}


// hxcpp 的 NEKO_COMPATIBLE CFFI 没有 alloc_double / alloc_float，
// 因此浮点值以十进制文本传出，由 Haxe 侧 Std.parseFloat 还原。
static const char* VulkanFloatCString (double value) {

    static std::string buffer;
    buffer = std::to_string (value);
    return buffer.c_str ();

}


static value CreateVulkanProperties2Value (const VkPhysicalDeviceProperties2& properties2,
    const VkPhysicalDeviceMaintenance3Properties& maintenance3, const VkPhysicalDeviceMultiviewProperties& multiview) {

    const VkPhysicalDeviceProperties& p = properties2.properties;
    const VkPhysicalDeviceLimits& l = p.limits;
    const VkPhysicalDeviceSparseProperties& s = p.sparseProperties;

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("deviceName"), alloc_string (p.deviceName));
    alloc_field (result, val_id ("apiVersion"), alloc_int ((int)p.apiVersion));
    alloc_field (result, val_id ("driverVersion"), alloc_int ((int)p.driverVersion));
    alloc_field (result, val_id ("vendorID"), alloc_int ((int)p.vendorID));
    alloc_field (result, val_id ("deviceID"), alloc_int ((int)p.deviceID));
    alloc_field (result, val_id ("deviceType"), alloc_int ((int)p.deviceType));

    alloc_field (result, val_id ("maxImageDimension1D"), alloc_int ((int)l.maxImageDimension1D));
    alloc_field (result, val_id ("maxImageDimension2D"), alloc_int ((int)l.maxImageDimension2D));
    alloc_field (result, val_id ("maxImageDimension3D"), alloc_int ((int)l.maxImageDimension3D));
    alloc_field (result, val_id ("maxImageArrayLayers"), alloc_int ((int)l.maxImageArrayLayers));
    alloc_field (result, val_id ("maxUniformBufferRange"), alloc_int ((int)l.maxUniformBufferRange));
    alloc_field (result, val_id ("maxStorageBufferRange"), alloc_int ((int)l.maxStorageBufferRange));
    alloc_field (result, val_id ("maxPushConstantsSize"), alloc_int ((int)l.maxPushConstantsSize));
    alloc_field (result, val_id ("bufferImageGranularity"), CreateVulkanHandleValue ((uint64_t)l.bufferImageGranularity));
    alloc_field (result, val_id ("maxBoundDescriptorSets"), alloc_int ((int)l.maxBoundDescriptorSets));
    alloc_field (result, val_id ("maxPerStageDescriptorSamplers"), alloc_int ((int)l.maxPerStageDescriptorSamplers));
    alloc_field (result, val_id ("maxPerStageDescriptorSampledImages"), alloc_int ((int)l.maxPerStageDescriptorSampledImages));
    alloc_field (result, val_id ("maxDescriptorSetSamplers"), alloc_int ((int)l.maxDescriptorSetSamplers));
    alloc_field (result, val_id ("maxDescriptorSetSampledImages"), alloc_int ((int)l.maxDescriptorSetSampledImages));
    alloc_field (result, val_id ("maxVertexInputAttributes"), alloc_int ((int)l.maxVertexInputAttributes));
    alloc_field (result, val_id ("maxVertexInputBindings"), alloc_int ((int)l.maxVertexInputBindings));
    alloc_field (result, val_id ("maxFragmentOutputAttachments"), alloc_int ((int)l.maxFragmentOutputAttachments));
    alloc_field (result, val_id ("maxComputeSharedMemorySize"), alloc_int ((int)l.maxComputeSharedMemorySize));
    alloc_field (result, val_id ("maxComputeWorkGroupCount0"), alloc_int ((int)l.maxComputeWorkGroupCount[0]));
    alloc_field (result, val_id ("maxComputeWorkGroupCount1"), alloc_int ((int)l.maxComputeWorkGroupCount[1]));
    alloc_field (result, val_id ("maxComputeWorkGroupCount2"), alloc_int ((int)l.maxComputeWorkGroupCount[2]));
    alloc_field (result, val_id ("maxComputeWorkGroupInvocations"), alloc_int ((int)l.maxComputeWorkGroupInvocations));
    alloc_field (result, val_id ("maxComputeWorkGroupSize0"), alloc_int ((int)l.maxComputeWorkGroupSize[0]));
    alloc_field (result, val_id ("maxComputeWorkGroupSize1"), alloc_int ((int)l.maxComputeWorkGroupSize[1]));
    alloc_field (result, val_id ("maxComputeWorkGroupSize2"), alloc_int ((int)l.maxComputeWorkGroupSize[2]));
    alloc_field (result, val_id ("maxFramebufferWidth"), alloc_int ((int)l.maxFramebufferWidth));
    alloc_field (result, val_id ("maxFramebufferHeight"), alloc_int ((int)l.maxFramebufferHeight));
    alloc_field (result, val_id ("maxFramebufferLayers"), alloc_int ((int)l.maxFramebufferLayers));
    alloc_field (result, val_id ("maxColorAttachments"), alloc_int ((int)l.maxColorAttachments));
    alloc_field (result, val_id ("maxViewportWidth"), alloc_int ((int)l.maxViewportDimensions[0]));
    alloc_field (result, val_id ("maxViewportHeight"), alloc_int ((int)l.maxViewportDimensions[1]));
    alloc_field (result, val_id ("maxSamplerAnisotropy"), alloc_string (VulkanFloatCString ((double)l.maxSamplerAnisotropy)));
    alloc_field (result, val_id ("timestampPeriod"), alloc_string (VulkanFloatCString ((double)l.timestampPeriod)));
    alloc_field (result, val_id ("minMemoryMapAlignment"), CreateVulkanHandleValue ((uint64_t)l.minMemoryMapAlignment));
    alloc_field (result, val_id ("nonCoherentAtomSize"), CreateVulkanHandleValue ((uint64_t)l.nonCoherentAtomSize));
    alloc_field (result, val_id ("optimalBufferCopyOffsetAlignment"), CreateVulkanHandleValue ((uint64_t)l.optimalBufferCopyOffsetAlignment));
    alloc_field (result, val_id ("minUniformBufferOffsetAlignment"), CreateVulkanHandleValue ((uint64_t)l.minUniformBufferOffsetAlignment));
    alloc_field (result, val_id ("minStorageBufferOffsetAlignment"), CreateVulkanHandleValue ((uint64_t)l.minStorageBufferOffsetAlignment));

    alloc_field (result, val_id ("framebufferColorSampleCounts"), alloc_int ((int)l.framebufferColorSampleCounts));
    alloc_field (result, val_id ("framebufferDepthSampleCounts"), alloc_int ((int)l.framebufferDepthSampleCounts));
    alloc_field (result, val_id ("framebufferStencilSampleCounts"), alloc_int ((int)l.framebufferStencilSampleCounts));
    alloc_field (result, val_id ("framebufferNoAttachmentsSampleCounts"), alloc_int ((int)l.framebufferNoAttachmentsSampleCounts));

    alloc_field (result, val_id ("residencyStandard2DBlockShape"), alloc_bool (s.residencyStandard2DBlockShape != VK_FALSE));
    alloc_field (result, val_id ("residencyAlignedMipSize"), alloc_bool (s.residencyAlignedMipSize != VK_FALSE));
    alloc_field (result, val_id ("residencyNonResidentStrict"), alloc_bool (s.residencyNonResidentStrict != VK_FALSE));

    value maintenance3Value = alloc_empty_object ();
    alloc_field (maintenance3Value, val_id ("maxPerSetDescriptors"), alloc_int ((int)maintenance3.maxPerSetDescriptors));
    alloc_field (maintenance3Value, val_id ("maxMemoryAllocationSize"), CreateVulkanHandleValue ((uint64_t)maintenance3.maxMemoryAllocationSize));
    alloc_field (result, val_id ("maintenance3"), maintenance3Value);

    value multiviewValue = alloc_empty_object ();
    alloc_field (multiviewValue, val_id ("maxMultiviewViewCount"), alloc_int ((int)multiview.maxMultiviewViewCount));
    alloc_field (multiviewValue, val_id ("maxMultiviewInstanceIndex"), alloc_int ((int)multiview.maxMultiviewInstanceIndex));
    alloc_field (result, val_id ("multiview"), multiviewValue);

    return result;

}


static vdynamic* HLCreateVulkanProperties2Value (const VkPhysicalDeviceProperties2& properties2,
    const VkPhysicalDeviceMaintenance3Properties& maintenance3, const VkPhysicalDeviceMultiviewProperties& multiview) {

    const VkPhysicalDeviceProperties& p = properties2.properties;
    const VkPhysicalDeviceLimits& l = p.limits;
    const VkPhysicalDeviceSparseProperties& s = p.sparseProperties;

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_setp (result, hl_hash_utf8 ("deviceName"), &hlt_bytes,
        hl_copy_bytes ((const vbyte*)p.deviceName, (int)std::strlen (p.deviceName) + 1));
    hl_dyn_seti (result, hl_hash_utf8 ("apiVersion"), &hlt_i32, (int)p.apiVersion);
    hl_dyn_seti (result, hl_hash_utf8 ("driverVersion"), &hlt_i32, (int)p.driverVersion);
    hl_dyn_seti (result, hl_hash_utf8 ("vendorID"), &hlt_i32, (int)p.vendorID);
    hl_dyn_seti (result, hl_hash_utf8 ("deviceID"), &hlt_i32, (int)p.deviceID);
    hl_dyn_seti (result, hl_hash_utf8 ("deviceType"), &hlt_i32, (int)p.deviceType);

    hl_dyn_seti (result, hl_hash_utf8 ("maxImageDimension1D"), &hlt_i32, (int)l.maxImageDimension1D);
    hl_dyn_seti (result, hl_hash_utf8 ("maxImageDimension2D"), &hlt_i32, (int)l.maxImageDimension2D);
    hl_dyn_seti (result, hl_hash_utf8 ("maxImageDimension3D"), &hlt_i32, (int)l.maxImageDimension3D);
    hl_dyn_seti (result, hl_hash_utf8 ("maxImageArrayLayers"), &hlt_i32, (int)l.maxImageArrayLayers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxUniformBufferRange"), &hlt_i32, (int)l.maxUniformBufferRange);
    hl_dyn_seti (result, hl_hash_utf8 ("maxStorageBufferRange"), &hlt_i32, (int)l.maxStorageBufferRange);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPushConstantsSize"), &hlt_i32, (int)l.maxPushConstantsSize);
    hl_dyn_setp (result, hl_hash_utf8 ("bufferImageGranularity"), &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)l.bufferImageGranularity));
    hl_dyn_seti (result, hl_hash_utf8 ("maxBoundDescriptorSets"), &hlt_i32, (int)l.maxBoundDescriptorSets);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorSamplers"), &hlt_i32, (int)l.maxPerStageDescriptorSamplers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorSampledImages"), &hlt_i32, (int)l.maxPerStageDescriptorSampledImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetSamplers"), &hlt_i32, (int)l.maxDescriptorSetSamplers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetSampledImages"), &hlt_i32, (int)l.maxDescriptorSetSampledImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxVertexInputAttributes"), &hlt_i32, (int)l.maxVertexInputAttributes);
    hl_dyn_seti (result, hl_hash_utf8 ("maxVertexInputBindings"), &hlt_i32, (int)l.maxVertexInputBindings);
    hl_dyn_seti (result, hl_hash_utf8 ("maxFragmentOutputAttachments"), &hlt_i32, (int)l.maxFragmentOutputAttachments);
    hl_dyn_seti (result, hl_hash_utf8 ("maxComputeSharedMemorySize"), &hlt_i32, (int)l.maxComputeSharedMemorySize);
    hl_dyn_seti (result, hl_hash_utf8 ("maxComputeWorkGroupCount0"), &hlt_i32, (int)l.maxComputeWorkGroupCount[0]);
    hl_dyn_seti (result, hl_hash_utf8 ("maxComputeWorkGroupCount1"), &hlt_i32, (int)l.maxComputeWorkGroupCount[1]);
    hl_dyn_seti (result, hl_hash_utf8 ("maxComputeWorkGroupCount2"), &hlt_i32, (int)l.maxComputeWorkGroupCount[2]);
    hl_dyn_seti (result, hl_hash_utf8 ("maxComputeWorkGroupInvocations"), &hlt_i32, (int)l.maxComputeWorkGroupInvocations);
    hl_dyn_seti (result, hl_hash_utf8 ("maxComputeWorkGroupSize0"), &hlt_i32, (int)l.maxComputeWorkGroupSize[0]);
    hl_dyn_seti (result, hl_hash_utf8 ("maxComputeWorkGroupSize1"), &hlt_i32, (int)l.maxComputeWorkGroupSize[1]);
    hl_dyn_seti (result, hl_hash_utf8 ("maxComputeWorkGroupSize2"), &hlt_i32, (int)l.maxComputeWorkGroupSize[2]);
    hl_dyn_seti (result, hl_hash_utf8 ("maxFramebufferWidth"), &hlt_i32, (int)l.maxFramebufferWidth);
    hl_dyn_seti (result, hl_hash_utf8 ("maxFramebufferHeight"), &hlt_i32, (int)l.maxFramebufferHeight);
    hl_dyn_seti (result, hl_hash_utf8 ("maxFramebufferLayers"), &hlt_i32, (int)l.maxFramebufferLayers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxColorAttachments"), &hlt_i32, (int)l.maxColorAttachments);
    hl_dyn_seti (result, hl_hash_utf8 ("maxViewportWidth"), &hlt_i32, (int)l.maxViewportDimensions[0]);
    hl_dyn_seti (result, hl_hash_utf8 ("maxViewportHeight"), &hlt_i32, (int)l.maxViewportDimensions[1]);
    hl_dyn_setp (result, hl_hash_utf8 ("maxSamplerAnisotropy"), &hlt_bytes,
        hl_copy_bytes ((const vbyte*)VulkanFloatCString ((double)l.maxSamplerAnisotropy),
            (int)std::strlen (VulkanFloatCString ((double)l.maxSamplerAnisotropy)) + 1));
    hl_dyn_setp (result, hl_hash_utf8 ("timestampPeriod"), &hlt_bytes,
        hl_copy_bytes ((const vbyte*)VulkanFloatCString ((double)l.timestampPeriod),
            (int)std::strlen (VulkanFloatCString ((double)l.timestampPeriod)) + 1));
    hl_dyn_setp (result, hl_hash_utf8 ("minMemoryMapAlignment"), &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)l.minMemoryMapAlignment));
    hl_dyn_setp (result, hl_hash_utf8 ("nonCoherentAtomSize"), &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)l.nonCoherentAtomSize));
    hl_dyn_setp (result, hl_hash_utf8 ("optimalBufferCopyOffsetAlignment"), &hlt_dynobj,
        HLCreateVulkanHandleValue ((uint64_t)l.optimalBufferCopyOffsetAlignment));
    hl_dyn_setp (result, hl_hash_utf8 ("minUniformBufferOffsetAlignment"), &hlt_dynobj,
        HLCreateVulkanHandleValue ((uint64_t)l.minUniformBufferOffsetAlignment));
    hl_dyn_setp (result, hl_hash_utf8 ("minStorageBufferOffsetAlignment"), &hlt_dynobj,
        HLCreateVulkanHandleValue ((uint64_t)l.minStorageBufferOffsetAlignment));

    hl_dyn_seti (result, hl_hash_utf8 ("framebufferColorSampleCounts"), &hlt_i32, (int)l.framebufferColorSampleCounts);
    hl_dyn_seti (result, hl_hash_utf8 ("framebufferDepthSampleCounts"), &hlt_i32, (int)l.framebufferDepthSampleCounts);
    hl_dyn_seti (result, hl_hash_utf8 ("framebufferStencilSampleCounts"), &hlt_i32, (int)l.framebufferStencilSampleCounts);
    hl_dyn_seti (result, hl_hash_utf8 ("framebufferNoAttachmentsSampleCounts"), &hlt_i32, (int)l.framebufferNoAttachmentsSampleCounts);

    hl_dyn_seti (result, hl_hash_utf8 ("residencyStandard2DBlockShape"), &hlt_bool, s.residencyStandard2DBlockShape != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("residencyAlignedMipSize"), &hlt_bool, s.residencyAlignedMipSize != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("residencyNonResidentStrict"), &hlt_bool, s.residencyNonResidentStrict != VK_FALSE);

    vdynamic* maintenance3Value = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (maintenance3Value, hl_hash_utf8 ("maxPerSetDescriptors"), &hlt_i32, (int)maintenance3.maxPerSetDescriptors);
    hl_dyn_setp (maintenance3Value, hl_hash_utf8 ("maxMemoryAllocationSize"), &hlt_dynobj,
        HLCreateVulkanHandleValue ((uint64_t)maintenance3.maxMemoryAllocationSize));
    hl_dyn_setp (result, hl_hash_utf8 ("maintenance3"), &hlt_dynobj, maintenance3Value);

    vdynamic* multiviewValue = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (multiviewValue, hl_hash_utf8 ("maxMultiviewViewCount"), &hlt_i32, (int)multiview.maxMultiviewViewCount);
    hl_dyn_seti (multiviewValue, hl_hash_utf8 ("maxMultiviewInstanceIndex"), &hlt_i32, (int)multiview.maxMultiviewInstanceIndex);
    hl_dyn_setp (result, hl_hash_utf8 ("multiview"), &hlt_dynobj, multiviewValue);

    return result;

}


static value CreateVulkanExternalPropertiesValue (int features, int exportFromImportedHandleTypes, int compatibleHandleTypes) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("externalFeatures"), alloc_int (features));
    alloc_field (result, val_id ("exportFromImportedHandleTypes"), alloc_int (exportFromImportedHandleTypes));
    alloc_field (result, val_id ("compatibleHandleTypes"), alloc_int (compatibleHandleTypes));
    return result;

}


static vdynamic* HLCreateVulkanExternalPropertiesValue (int features, int exportFromImportedHandleTypes, int compatibleHandleTypes) {

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, hl_hash_utf8 ("externalFeatures"), &hlt_i32, features);
    hl_dyn_seti (result, hl_hash_utf8 ("exportFromImportedHandleTypes"), &hlt_i32, exportFromImportedHandleTypes);
    hl_dyn_seti (result, hl_hash_utf8 ("compatibleHandleTypes"), &hlt_i32, compatibleHandleTypes);
    return result;

}


static value CreateVulkanQueueFamilyProperties2Array (const VkQueueFamilyProperties2* families, const VkBool32* presentSupport, uint32_t count) {

    value result = alloc_array (count);
    for (uint32_t i = 0; i < count; ++i) {

        const VkQueueFamilyProperties& q = families[i].queueFamilyProperties;
        value entry = alloc_empty_object ();
        alloc_field (entry, val_id ("index"), alloc_int ((int)i));
        alloc_field (entry, val_id ("flags"), alloc_int ((int)q.queueFlags));
        alloc_field (entry, val_id ("queueCount"), alloc_int ((int)q.queueCount));
        alloc_field (entry, val_id ("timestampValidBits"), alloc_int ((int)q.timestampValidBits));
        alloc_field (entry, val_id ("minImageTransferGranularity"), CreateVulkanExtent3DValue (q.minImageTransferGranularity));
        alloc_field (entry, val_id ("supportsGraphics"), alloc_bool ((q.queueFlags & VK_QUEUE_GRAPHICS_BIT) != 0));
        alloc_field (entry, val_id ("supportsCompute"), alloc_bool ((q.queueFlags & VK_QUEUE_COMPUTE_BIT) != 0));
        alloc_field (entry, val_id ("supportsTransfer"), alloc_bool ((q.queueFlags & VK_QUEUE_TRANSFER_BIT) != 0));
        alloc_field (entry, val_id ("supportsPresent"), alloc_bool (presentSupport[i] != VK_FALSE));
        val_array_set_i (result, i, entry);

    }
    return result;

}


static hl_varray* HLCreateVulkanQueueFamilyProperties2Array (const VkQueueFamilyProperties2* families, const VkBool32* presentSupport, uint32_t count) {

    hl_varray* result = (hl_varray*)hl_alloc_array (&hlt_dynobj, count);
    vdynamic** data = hl_aptr (result, vdynamic*);
    for (uint32_t i = 0; i < count; ++i) {

        const VkQueueFamilyProperties& q = families[i].queueFamilyProperties;
        vdynamic* entry = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_seti (entry, hl_hash_utf8 ("index"), &hlt_i32, (int)i);
        hl_dyn_seti (entry, hl_hash_utf8 ("flags"), &hlt_i32, (int)q.queueFlags);
        hl_dyn_seti (entry, hl_hash_utf8 ("queueCount"), &hlt_i32, (int)q.queueCount);
        hl_dyn_seti (entry, hl_hash_utf8 ("timestampValidBits"), &hlt_i32, (int)q.timestampValidBits);
        hl_dyn_setp (entry, hl_hash_utf8 ("minImageTransferGranularity"), &hlt_dynobj, HLCreateVulkanExtent3DValue (q.minImageTransferGranularity));
        hl_dyn_seti (entry, hl_hash_utf8 ("supportsGraphics"), &hlt_bool, (q.queueFlags & VK_QUEUE_GRAPHICS_BIT) != 0);
        hl_dyn_seti (entry, hl_hash_utf8 ("supportsCompute"), &hlt_bool, (q.queueFlags & VK_QUEUE_COMPUTE_BIT) != 0);
        hl_dyn_seti (entry, hl_hash_utf8 ("supportsTransfer"), &hlt_bool, (q.queueFlags & VK_QUEUE_TRANSFER_BIT) != 0);
        hl_dyn_seti (entry, hl_hash_utf8 ("supportsPresent"), &hlt_bool, presentSupport[i] != VK_FALSE);
        *data++ = entry;

    }
    return result;

}


static value CreateVulkanPhysicalDeviceGroupPropertiesArray (const VkPhysicalDeviceGroupProperties* groups, uint32_t count) {

    value result = alloc_array (count);
    for (uint32_t i = 0; i < count; ++i) {

        value devices = alloc_array (groups[i].physicalDeviceCount);
        for (uint32_t d = 0; d < groups[i].physicalDeviceCount; ++d) {

            val_array_set_i (devices, d, CreateVulkanHandleValue ((uint64_t)(uintptr_t)groups[i].physicalDevices[d]));

        }

        value entry = alloc_empty_object ();
        alloc_field (entry, val_id ("physicalDeviceCount"), alloc_int ((int)groups[i].physicalDeviceCount));
        alloc_field (entry, val_id ("physicalDevices"), devices);
        alloc_field (entry, val_id ("subsetAllocation"), alloc_bool (groups[i].subsetAllocation != VK_FALSE));
        val_array_set_i (result, i, entry);

    }
    return result;

}


static hl_varray* HLCreateVulkanPhysicalDeviceGroupPropertiesArray (const VkPhysicalDeviceGroupProperties* groups, uint32_t count) {

    hl_varray* result = (hl_varray*)hl_alloc_array (&hlt_dynobj, count);
    vdynamic** data = hl_aptr (result, vdynamic*);
    for (uint32_t i = 0; i < count; ++i) {

        hl_varray* devices = (hl_varray*)hl_alloc_array (&hlt_dynobj, groups[i].physicalDeviceCount);
        vdynamic** deviceData = hl_aptr (devices, vdynamic*);
        for (uint32_t d = 0; d < groups[i].physicalDeviceCount; ++d) {

            *deviceData++ = HLCreateVulkanHandleValue ((uint64_t)(uintptr_t)groups[i].physicalDevices[d]);

        }

        vdynamic* entry = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_seti (entry, hl_hash_utf8 ("physicalDeviceCount"), &hlt_i32, (int)groups[i].physicalDeviceCount);
        hl_dyn_setp (entry, hl_hash_utf8 ("physicalDevices"), &hlt_array, devices);
        hl_dyn_seti (entry, hl_hash_utf8 ("subsetAllocation"), &hlt_bool, groups[i].subsetAllocation != VK_FALSE);
        *data++ = entry;

    }
    return result;

}
"""


FUNCS = [
    # ================= RenderPass2 全家 =================
    dict(
        name="create_render_pass2",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("value", "state", "state")],
        body="""
PFN_vkCreateRenderPass2 vkCreateRenderPass2 =
    (PFN_vkCreateRenderPass2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCreateRenderPass2");
if (!vkCreateRenderPass2) return %%N%%;

std::vector<int> packed = Get%%H%%VulkanIntVector (state);
if (packed.size () < 16) {

    lastVKError = "Invalid Vulkan render pass 2 parameter list";
    return %%N%%;

}

int colorFormat = packed[0];
int depthStencilFormat = packed[1];
int samples = packed[2];
int resolveFormat = packed[11];
bool hasDepth = depthStencilFormat != VK_FORMAT_UNDEFINED;
bool hasResolve = resolveFormat != VK_FORMAT_UNDEFINED;
int depthResolveMode = packed.size () > 16 ? packed[16] : 0;
int stencilResolveMode = packed.size () > 17 ? packed[17] : 0;
int depthResolveAttachment = packed.size () > 18 ? packed[18] : -1;

std::vector<VkAttachmentDescription2> attachments;

VkAttachmentDescription2 colorAttachment;
memset (&colorAttachment, 0, sizeof (colorAttachment));
colorAttachment.sType = VK_STRUCTURE_TYPE_ATTACHMENT_DESCRIPTION_2;
colorAttachment.format = (VkFormat)colorFormat;
colorAttachment.samples = (VkSampleCountFlagBits)samples;
colorAttachment.loadOp = (VkAttachmentLoadOp)packed[3];
colorAttachment.storeOp = (VkAttachmentStoreOp)packed[4];
colorAttachment.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
colorAttachment.stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
colorAttachment.initialLayout = (VkImageLayout)packed[5];
colorAttachment.finalLayout = (VkImageLayout)packed[6];
attachments.push_back (colorAttachment);

VkAttachmentReference2 colorReference;
memset (&colorReference, 0, sizeof (colorReference));
colorReference.sType = VK_STRUCTURE_TYPE_ATTACHMENT_REFERENCE_2;
colorReference.attachment = 0;
colorReference.layout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;

VkAttachmentReference2 depthReference;
memset (&depthReference, 0, sizeof (depthReference));
depthReference.sType = VK_STRUCTURE_TYPE_ATTACHMENT_REFERENCE_2;
if (hasDepth) {

    VkAttachmentDescription2 depthAttachment;
    memset (&depthAttachment, 0, sizeof (depthAttachment));
    depthAttachment.sType = VK_STRUCTURE_TYPE_ATTACHMENT_DESCRIPTION_2;
    depthAttachment.format = (VkFormat)depthStencilFormat;
    depthAttachment.samples = (VkSampleCountFlagBits)samples;
    depthAttachment.loadOp = (VkAttachmentLoadOp)packed[9];
    depthAttachment.storeOp = (VkAttachmentStoreOp)packed[10];
    depthAttachment.stencilLoadOp = (VkAttachmentLoadOp)packed[9];
    depthAttachment.stencilStoreOp = (VkAttachmentStoreOp)packed[10];
    depthAttachment.initialLayout = (VkImageLayout)packed[7];
    depthAttachment.finalLayout = (VkImageLayout)packed[8];
    attachments.push_back (depthAttachment);
    depthReference.attachment = 1;
    depthReference.layout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;

}

VkAttachmentReference2 resolveReference;
memset (&resolveReference, 0, sizeof (resolveReference));
resolveReference.sType = VK_STRUCTURE_TYPE_ATTACHMENT_REFERENCE_2;
if (hasResolve) {

    VkAttachmentDescription2 resolveAttachment;
    memset (&resolveAttachment, 0, sizeof (resolveAttachment));
    resolveAttachment.sType = VK_STRUCTURE_TYPE_ATTACHMENT_DESCRIPTION_2;
    resolveAttachment.format = (VkFormat)resolveFormat;
    resolveAttachment.samples = VK_SAMPLE_COUNT_1_BIT;
    resolveAttachment.loadOp = (VkAttachmentLoadOp)packed[12];
    resolveAttachment.storeOp = (VkAttachmentStoreOp)packed[13];
    resolveAttachment.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    resolveAttachment.stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    resolveAttachment.initialLayout = (VkImageLayout)packed[14];
    resolveAttachment.finalLayout = (VkImageLayout)packed[15];
    attachments.push_back (resolveAttachment);
    resolveReference.attachment = (uint32_t)(attachments.size () - 1);
    resolveReference.layout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;

}

// Depth/stencil resolve: requires an explicit resolve attachment index.
VkAttachmentReference2 depthResolveReference;
memset (&depthResolveReference, 0, sizeof (depthResolveReference));
depthResolveReference.sType = VK_STRUCTURE_TYPE_ATTACHMENT_REFERENCE_2;

VkSubpassDescriptionDepthStencilResolve depthStencilResolve;
memset (&depthStencilResolve, 0, sizeof (depthStencilResolve));
bool hasDepthStencilResolve = false;

if (depthResolveAttachment >= 0 && (uint32_t)depthResolveAttachment < attachments.size ()) {

    depthResolveReference.attachment = (uint32_t)depthResolveAttachment;
    depthResolveReference.layout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
    depthStencilResolve.sType = VK_STRUCTURE_TYPE_SUBPASS_DESCRIPTION_DEPTH_STENCIL_RESOLVE;
    depthStencilResolve.depthResolveMode = (VkResolveModeFlagBits)depthResolveMode;
    depthStencilResolve.stencilResolveMode = (VkResolveModeFlagBits)stencilResolveMode;
    depthStencilResolve.pDepthStencilResolveAttachment = &depthResolveReference;
    hasDepthStencilResolve = true;

}

VkSubpassDescription2 subpass;
memset (&subpass, 0, sizeof (subpass));
subpass.sType = VK_STRUCTURE_TYPE_SUBPASS_DESCRIPTION_2;
subpass.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
subpass.colorAttachmentCount = 1;
subpass.pColorAttachments = &colorReference;
subpass.pResolveAttachments = hasResolve ? &resolveReference : 0;
subpass.pDepthStencilAttachment = hasDepth ? &depthReference : 0;
if (hasDepthStencilResolve) {

    subpass.pNext = &depthStencilResolve;

}

VkSubpassDependency2 dependency;
memset (&dependency, 0, sizeof (dependency));
dependency.sType = VK_STRUCTURE_TYPE_SUBPASS_DEPENDENCY_2;
dependency.srcSubpass = VK_SUBPASS_EXTERNAL;
dependency.dstSubpass = 0;
dependency.srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT;
dependency.dstStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT;
dependency.dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;

VkRenderPassCreateInfo2 createInfo;
memset (&createInfo, 0, sizeof (createInfo));
createInfo.sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO_2;
createInfo.attachmentCount = (uint32_t)attachments.size ();
createInfo.pAttachments = attachments.data ();
createInfo.subpassCount = 1;
createInfo.pSubpasses = &subpass;
createInfo.dependencyCount = 1;
createInfo.pDependencies = &dependency;

VkRenderPass renderPass = VK_NULL_HANDLE;
VkResult result = vkCreateRenderPass2 (device, &createInfo, 0, &renderPass);
if (result != VK_SUCCESS) {

    lastVKError = "vkCreateRenderPass2 failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue ((uint64_t)(uintptr_t)renderPass);
""",
    ),
    dict(
        name="cmd_begin_render_pass2",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow"),
                ("int", "renderPassHigh", "renderPassHigh"), ("int", "renderPassLow", "renderPassLow"),
                ("int", "framebufferHigh", "framebufferHigh"), ("int", "framebufferLow", "framebufferLow"),
                ("value", "state", "state"), ("value", "clear", "clear")],
        body="""
PFN_vkCmdBeginRenderPass2 vkCmdBeginRenderPass2 =
    (PFN_vkCmdBeginRenderPass2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdBeginRenderPass2");
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
std::vector<int> packed = Get%%H%%VulkanIntVector (state);
std::vector<double> clearValues = Get%%H%%VulkanDoubleVector (clear);
if (!vkCmdBeginRenderPass2 || !commandBuffer || packed.size () < 5 || clearValues.size () < 5) return false;

uint32_t clearValueCount = packed.size () > 5 ? (uint32_t)packed[5] : 2;
if (clearValueCount < 1) clearValueCount = 1;
if (clearValueCount > 2) clearValueCount = 2;

VkClearValue clears[2];
memset (clears, 0, sizeof (clears));
clears[0].color.float32[0] = (float)clearValues[0];
clears[0].color.float32[1] = (float)clearValues[1];
clears[0].color.float32[2] = (float)clearValues[2];
clears[0].color.float32[3] = (float)clearValues[3];
clears[1].depthStencil.depth = (float)clearValues[4];
clears[1].depthStencil.stencil = (uint32_t)packed[4];

VkRenderPassBeginInfo beginInfo;
memset (&beginInfo, 0, sizeof (beginInfo));
beginInfo.sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO;
beginInfo.renderPass = (VkRenderPass)(uintptr_t)CombineVulkanHandle (renderPassHigh, renderPassLow);
beginInfo.framebuffer = (VkFramebuffer)(uintptr_t)CombineVulkanHandle (framebufferHigh, framebufferLow);
beginInfo.renderArea.offset.x = packed[0];
beginInfo.renderArea.offset.y = packed[1];
beginInfo.renderArea.extent.width = (uint32_t)packed[2];
beginInfo.renderArea.extent.height = (uint32_t)packed[3];
beginInfo.clearValueCount = clearValueCount;
beginInfo.pClearValues = clears;

VkSubpassBeginInfo subpassBeginInfo;
memset (&subpassBeginInfo, 0, sizeof (subpassBeginInfo));
subpassBeginInfo.sType = VK_STRUCTURE_TYPE_SUBPASS_BEGIN_INFO;
subpassBeginInfo.contents = (VkSubpassContents)(packed.size () > 6 ? packed[6] : VK_SUBPASS_CONTENTS_INLINE);

vkCmdBeginRenderPass2 (commandBuffer, &beginInfo, &subpassBeginInfo);

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="cmd_next_subpass2",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow"),
                ("int", "contents", "contents")],
        body="""
PFN_vkCmdNextSubpass2 vkCmdNextSubpass2 =
    (PFN_vkCmdNextSubpass2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdNextSubpass2");
if (!vkCmdNextSubpass2) return false;

VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
if (!commandBuffer) {

    lastVKError = "Missing Vulkan command buffer";
    return false;

}

VkSubpassBeginInfo beginInfo;
memset (&beginInfo, 0, sizeof (beginInfo));
beginInfo.sType = VK_STRUCTURE_TYPE_SUBPASS_BEGIN_INFO;
beginInfo.contents = (VkSubpassContents)contents;

VkSubpassEndInfo endInfo;
memset (&endInfo, 0, sizeof (endInfo));
endInfo.sType = VK_STRUCTURE_TYPE_SUBPASS_END_INFO;

vkCmdNextSubpass2 (commandBuffer, &beginInfo, &endInfo);

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="cmd_end_render_pass2",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow")],
        body="""
PFN_vkCmdEndRenderPass2 vkCmdEndRenderPass2 =
    (PFN_vkCmdEndRenderPass2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdEndRenderPass2");
if (!vkCmdEndRenderPass2) return false;

VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
if (!commandBuffer) {

    lastVKError = "Missing Vulkan command buffer";
    return false;

}

VkSubpassEndInfo endInfo;
memset (&endInfo, 0, sizeof (endInfo));
endInfo.sType = VK_STRUCTURE_TYPE_SUBPASS_END_INFO;

vkCmdEndRenderPass2 (commandBuffer, &endInfo);

lastVKError.clear ();
return true;
""",
    ),
    # ================= Descriptor update template =================
    dict(
        name="create_descriptor_update_template",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("value", "state", "state")],
        body="""
PFN_vkCreateDescriptorUpdateTemplate vkCreateDescriptorUpdateTemplate =
    (PFN_vkCreateDescriptorUpdateTemplate)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCreateDescriptorUpdateTemplate");
if (!vkCreateDescriptorUpdateTemplate) return %%N%%;

std::vector<int> packed = Get%%H%%VulkanIntVector (state);
if (packed.size () < 9) {

    lastVKError = "Invalid Vulkan descriptor update template parameter list";
    return %%N%%;

}

int entryCount = packed[8];
if (entryCount < 0 || packed.size () < (size_t)(9 + entryCount * 8)) {

    lastVKError = "Vulkan descriptor update template entry list is truncated";
    return %%N%%;

}

std::vector<VkDescriptorUpdateTemplateEntry> entries;
entries.reserve ((size_t)entryCount);
for (int i = 0; i < entryCount; ++i) {

    int base = 9 + i * 8;
    VkDescriptorUpdateTemplateEntry entry;
    memset (&entry, 0, sizeof (entry));
    entry.dstBinding = (uint32_t)packed[base];
    entry.dstArrayElement = (uint32_t)packed[base + 1];
    entry.descriptorCount = (uint32_t)packed[base + 2];
    entry.descriptorType = (VkDescriptorType)packed[base + 3];
    entry.offset = (size_t)(uintptr_t)CombineVulkanHandle (packed[base + 4], packed[base + 5]);
    entry.stride = (size_t)(uintptr_t)CombineVulkanHandle (packed[base + 6], packed[base + 7]);
    entries.push_back (entry);

}

VkDescriptorUpdateTemplateCreateInfo createInfo;
memset (&createInfo, 0, sizeof (createInfo));
createInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_UPDATE_TEMPLATE_CREATE_INFO;
createInfo.flags = (VkDescriptorUpdateTemplateCreateFlags)packed[0];
createInfo.descriptorUpdateEntryCount = (uint32_t)entryCount;
createInfo.pDescriptorUpdateEntries = entries.empty () ? 0 : entries.data ();
createInfo.templateType = (VkDescriptorUpdateTemplateType)packed[1];
createInfo.descriptorSetLayout = (VkDescriptorSetLayout)(uintptr_t)CombineVulkanHandle (packed[2], packed[3]);
createInfo.pipelineBindPoint = (VkPipelineBindPoint)packed[4];
createInfo.pipelineLayout = (VkPipelineLayout)(uintptr_t)CombineVulkanHandle (packed[5], packed[6]);
createInfo.set = (uint32_t)packed[7];

VkDescriptorUpdateTemplate updateTemplate = VK_NULL_HANDLE;
VkResult result = vkCreateDescriptorUpdateTemplate (device, &createInfo, 0, &updateTemplate);
if (result != VK_SUCCESS) {

    lastVKError = "vkCreateDescriptorUpdateTemplate failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue ((uint64_t)(uintptr_t)updateTemplate);
""",
    ),
    dict(
        name="destroy_descriptor_update_template",
        kind="void",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "updateTemplateHigh", "updateTemplateHigh"), ("int", "updateTemplateLow", "updateTemplateLow")],
        body="""
if (updateTemplateHigh == 0 && updateTemplateLow == 0) return;
PFN_vkDestroyDescriptorUpdateTemplate vkDestroyDescriptorUpdateTemplate =
    (PFN_vkDestroyDescriptorUpdateTemplate)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkDestroyDescriptorUpdateTemplate");
if (vkDestroyDescriptorUpdateTemplate) {

    vkDestroyDescriptorUpdateTemplate (device,
        (VkDescriptorUpdateTemplate)(uintptr_t)CombineVulkanHandle (updateTemplateHigh, updateTemplateLow), 0);
    lastVKError.clear ();

}
""",
    ),
    dict(
        name="update_descriptor_set_with_template",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "setHigh", "setHigh"), ("int", "setLow", "setLow"),
                ("int", "updateTemplateHigh", "updateTemplateHigh"), ("int", "updateTemplateLow", "updateTemplateLow"),
                ("bytes", "bytes", "bytes"), ("int", "byteOffset", "byteOffset"), ("int", "byteLength", "byteLength")],
        body="""
PFN_vkUpdateDescriptorSetWithTemplate vkUpdateDescriptorSetWithTemplate =
    (PFN_vkUpdateDescriptorSetWithTemplate)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkUpdateDescriptorSetWithTemplate");
if (!vkUpdateDescriptorSetWithTemplate) return false;

VkDescriptorSet descriptorSet = (VkDescriptorSet)(uintptr_t)CombineVulkanHandle (setHigh, setLow);
VkDescriptorUpdateTemplate updateTemplate = (VkDescriptorUpdateTemplate)(uintptr_t)CombineVulkanHandle (updateTemplateHigh, updateTemplateLow);
if (!descriptorSet || !updateTemplate) {

    lastVKError = "Missing Vulkan descriptor set or update template";
    return false;

}

if (byteOffset < 0) byteOffset = 0;
int available = %%H%%GetVulkanBytesLength (bytes) - byteOffset;
if (byteLength < 0 || byteLength > available) byteLength = available;
if (byteLength <= 0) {

    lastVKError = "Empty Vulkan descriptor update data";
    return false;

}

vkUpdateDescriptorSetWithTemplate (device, descriptorSet, updateTemplate, %%H%%GetVulkanBytesPointer (bytes, byteOffset));

lastVKError.clear ();
return true;
""",
    ),
    # ================= 外部互操作 =================
    dict(
        name="get_physical_device_external_buffer_properties",
        kind="obj",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "flags", "flags"), ("int", "usage", "usage"), ("int", "handleType", "handleType")],
        body="""
PFN_vkGetPhysicalDeviceExternalBufferProperties vkGetPhysicalDeviceExternalBufferProperties =
    (PFN_vkGetPhysicalDeviceExternalBufferProperties)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceExternalBufferProperties");
if (!vkGetPhysicalDeviceExternalBufferProperties) {

    lastVKError = "vkGetPhysicalDeviceExternalBufferProperties is unavailable";
    return %%N%%;

}

VkPhysicalDeviceExternalBufferInfo info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_BUFFER_INFO;
info.flags = (VkBufferCreateFlags)flags;
info.usage = (VkBufferUsageFlags)usage;
info.handleType = (VkExternalMemoryHandleTypeFlagBits)handleType;

VkExternalBufferProperties properties;
memset (&properties, 0, sizeof (properties));
properties.sType = VK_STRUCTURE_TYPE_EXTERNAL_BUFFER_PROPERTIES;
vkGetPhysicalDeviceExternalBufferProperties (physicalDevice, &info, &properties);

lastVKError.clear ();
return %%H%%CreateVulkanExternalPropertiesValue ((int)properties.externalMemoryProperties.externalMemoryFeatures,
    (int)properties.externalMemoryProperties.exportFromImportedHandleTypes,
    (int)properties.externalMemoryProperties.compatibleHandleTypes);
""",
    ),
    dict(
        name="get_physical_device_external_fence_properties",
        kind="obj",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "handleType", "handleType")],
        body="""
PFN_vkGetPhysicalDeviceExternalFenceProperties vkGetPhysicalDeviceExternalFenceProperties =
    (PFN_vkGetPhysicalDeviceExternalFenceProperties)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceExternalFenceProperties");
if (!vkGetPhysicalDeviceExternalFenceProperties) {

    lastVKError = "vkGetPhysicalDeviceExternalFenceProperties is unavailable";
    return %%N%%;

}

VkPhysicalDeviceExternalFenceInfo info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_FENCE_INFO;
info.handleType = (VkExternalFenceHandleTypeFlagBits)handleType;

VkExternalFenceProperties properties;
memset (&properties, 0, sizeof (properties));
properties.sType = VK_STRUCTURE_TYPE_EXTERNAL_FENCE_PROPERTIES;
vkGetPhysicalDeviceExternalFenceProperties (physicalDevice, &info, &properties);

lastVKError.clear ();
return %%H%%CreateVulkanExternalPropertiesValue ((int)properties.externalFenceFeatures,
    (int)properties.exportFromImportedHandleTypes, (int)properties.compatibleHandleTypes);
""",
    ),
    dict(
        name="get_physical_device_external_semaphore_properties",
        kind="obj",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "handleType", "handleType")],
        body="""
PFN_vkGetPhysicalDeviceExternalSemaphoreProperties vkGetPhysicalDeviceExternalSemaphoreProperties =
    (PFN_vkGetPhysicalDeviceExternalSemaphoreProperties)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceExternalSemaphoreProperties");
if (!vkGetPhysicalDeviceExternalSemaphoreProperties) {

    lastVKError = "vkGetPhysicalDeviceExternalSemaphoreProperties is unavailable";
    return %%N%%;

}

VkPhysicalDeviceExternalSemaphoreInfo info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_SEMAPHORE_INFO;
info.handleType = (VkExternalSemaphoreHandleTypeFlagBits)handleType;

VkExternalSemaphoreProperties properties;
memset (&properties, 0, sizeof (properties));
properties.sType = VK_STRUCTURE_TYPE_EXTERNAL_SEMAPHORE_PROPERTIES;
vkGetPhysicalDeviceExternalSemaphoreProperties (physicalDevice, &info, &properties);

lastVKError.clear ();
return %%H%%CreateVulkanExternalPropertiesValue ((int)properties.externalSemaphoreFeatures,
    (int)properties.exportFromImportedHandleTypes, (int)properties.compatibleHandleTypes);
""",
    ),
    # ================= Properties2 家族 =================
    dict(
        name="get_physical_device_properties2",
        kind="obj",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow")],
        body="""
PFN_vkGetPhysicalDeviceProperties2 vkGetPhysicalDeviceProperties2 =
    (PFN_vkGetPhysicalDeviceProperties2)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceProperties2");
if (!vkGetPhysicalDeviceProperties2) {

    lastVKError = "vkGetPhysicalDeviceProperties2 is unavailable";
    return %%N%%;

}

VkPhysicalDeviceMaintenance3Properties maintenance3;
memset (&maintenance3, 0, sizeof (maintenance3));
maintenance3.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAINTENANCE_3_PROPERTIES;

VkPhysicalDeviceMultiviewProperties multiview;
memset (&multiview, 0, sizeof (multiview));
multiview.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MULTIVIEW_PROPERTIES;
maintenance3.pNext = &multiview;

VkPhysicalDeviceProperties2 properties2;
memset (&properties2, 0, sizeof (properties2));
properties2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
properties2.pNext = &maintenance3;
vkGetPhysicalDeviceProperties2 (physicalDevice, &properties2);

lastVKError.clear ();
return %%H%%CreateVulkanProperties2Value (properties2, maintenance3, multiview);
""",
    ),
    dict(
        name="get_physical_device_format_properties2",
        kind="obj",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "format", "format")],
        body="""
PFN_vkGetPhysicalDeviceFormatProperties2 vkGetPhysicalDeviceFormatProperties2 =
    (PFN_vkGetPhysicalDeviceFormatProperties2)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceFormatProperties2");
if (!vkGetPhysicalDeviceFormatProperties2) {

    lastVKError = "vkGetPhysicalDeviceFormatProperties2 is unavailable";
    return %%N%%;

}

VkFormatProperties2 properties2;
memset (&properties2, 0, sizeof (properties2));
properties2.sType = VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_2;
vkGetPhysicalDeviceFormatProperties2 (physicalDevice, (VkFormat)format, &properties2);

lastVKError.clear ();
return %%H%%CreateVulkanFormatPropertiesValue (properties2.formatProperties);
""",
    ),
    dict(
        name="get_physical_device_image_format_properties2",
        kind="obj",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "format", "format"), ("int", "imageType", "imageType"), ("int", "tiling", "tiling"),
                ("int", "usage", "usage"), ("int", "flags", "flags")],
        body="""
PFN_vkGetPhysicalDeviceImageFormatProperties2 vkGetPhysicalDeviceImageFormatProperties2 =
    (PFN_vkGetPhysicalDeviceImageFormatProperties2)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceImageFormatProperties2");
if (!vkGetPhysicalDeviceImageFormatProperties2) {

    lastVKError = "vkGetPhysicalDeviceImageFormatProperties2 is unavailable";
    return %%N%%;

}

VkPhysicalDeviceImageFormatInfo2 formatInfo;
memset (&formatInfo, 0, sizeof (formatInfo));
formatInfo.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_IMAGE_FORMAT_INFO_2;
formatInfo.format = (VkFormat)format;
formatInfo.type = (VkImageType)imageType;
formatInfo.tiling = (VkImageTiling)tiling;
formatInfo.usage = (VkImageUsageFlags)usage;
formatInfo.flags = (VkImageCreateFlags)flags;

VkImageFormatProperties2 properties2;
memset (&properties2, 0, sizeof (properties2));
properties2.sType = VK_STRUCTURE_TYPE_IMAGE_FORMAT_PROPERTIES_2;
VkResult result = vkGetPhysicalDeviceImageFormatProperties2 (physicalDevice, &formatInfo, &properties2);

if (result == VK_ERROR_FORMAT_NOT_SUPPORTED) {

    lastVKError = "Vulkan image format is not supported by this physical device";
    return %%N%%;

}

if (result != VK_SUCCESS) {

    lastVKError = "vkGetPhysicalDeviceImageFormatProperties2 failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanImageFormatPropertiesValue (properties2.imageFormatProperties);
""",
    ),
    dict(
        name="get_physical_device_memory_properties2",
        kind="obj",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow")],
        body="""
PFN_vkGetPhysicalDeviceMemoryProperties2 vkGetPhysicalDeviceMemoryProperties2 =
    (PFN_vkGetPhysicalDeviceMemoryProperties2)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceMemoryProperties2");
if (!vkGetPhysicalDeviceMemoryProperties2) {

    lastVKError = "vkGetPhysicalDeviceMemoryProperties2 is unavailable";
    return %%N%%;

}

VkPhysicalDeviceMemoryProperties2 properties2;
memset (&properties2, 0, sizeof (properties2));
properties2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MEMORY_PROPERTIES_2;
vkGetPhysicalDeviceMemoryProperties2 (physicalDevice, &properties2);

lastVKError.clear ();
return %%H%%CreateVulkanMemoryPropertiesValue (properties2.memoryProperties);
""",
    ),
    dict(
        name="get_physical_device_queue_family_properties2",
        kind="array",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "surfaceHigh", "surfaceHigh"), ("int", "surfaceLow", "surfaceLow")],
        body="""
PFN_vkGetPhysicalDeviceQueueFamilyProperties2 vkGetPhysicalDeviceQueueFamilyProperties2 =
    (PFN_vkGetPhysicalDeviceQueueFamilyProperties2)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceQueueFamilyProperties2");
if (!vkGetPhysicalDeviceQueueFamilyProperties2) {

    lastVKError = "vkGetPhysicalDeviceQueueFamilyProperties2 is unavailable";
    return %%A%%;

}

uint32_t familyCount = 0;
vkGetPhysicalDeviceQueueFamilyProperties2 (physicalDevice, &familyCount, 0);

std::vector<VkQueueFamilyProperties2> families (familyCount);
for (uint32_t i = 0; i < familyCount; ++i) {

    memset (&families[i], 0, sizeof (families[i]));
    families[i].sType = VK_STRUCTURE_TYPE_QUEUE_FAMILY_PROPERTIES_2;

}
if (familyCount > 0) {

    uint32_t written = familyCount;
    vkGetPhysicalDeviceQueueFamilyProperties2 (physicalDevice, &written, families.data ());
    familyCount = written;

}

VkSurfaceKHR surface = UInt64ToVulkanSurface (CombineVulkanHandle (surfaceHigh, surfaceLow));
PFN_vkGetPhysicalDeviceSurfaceSupportKHR vkGetPhysicalDeviceSurfaceSupportKHR =
    (PFN_vkGetPhysicalDeviceSurfaceSupportKHR)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceSurfaceSupportKHR");

std::vector<VkBool32> presentSupport (familyCount, VK_FALSE);
for (uint32_t q = 0; q < familyCount; ++q) {

    if (surface && vkGetPhysicalDeviceSurfaceSupportKHR) {

        vkGetPhysicalDeviceSurfaceSupportKHR (physicalDevice, q, surface, &presentSupport[q]);

    }

}

lastVKError.clear ();
return %%H%%CreateVulkanQueueFamilyProperties2Array (families.empty () ? 0 : families.data (),
    presentSupport.empty () ? 0 : presentSupport.data (), familyCount);
""",
    ),
    dict(
        name="get_physical_device_sparse_image_format_properties2",
        kind="array",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "format", "format"), ("int", "imageType", "imageType"), ("int", "samples", "samples"),
                ("int", "usage", "usage"), ("int", "tiling", "tiling")],
        body="""
PFN_vkGetPhysicalDeviceSparseImageFormatProperties2 vkGetPhysicalDeviceSparseImageFormatProperties2 =
    (PFN_vkGetPhysicalDeviceSparseImageFormatProperties2)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceSparseImageFormatProperties2");
if (!vkGetPhysicalDeviceSparseImageFormatProperties2) {

    lastVKError = "vkGetPhysicalDeviceSparseImageFormatProperties2 is unavailable";
    return %%A%%;

}

VkPhysicalDeviceSparseImageFormatInfo2 formatInfo;
memset (&formatInfo, 0, sizeof (formatInfo));
formatInfo.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SPARSE_IMAGE_FORMAT_INFO_2;
formatInfo.format = (VkFormat)format;
formatInfo.type = (VkImageType)imageType;
formatInfo.samples = (VkSampleCountFlagBits)samples;
formatInfo.usage = (VkImageUsageFlags)usage;
formatInfo.tiling = (VkImageTiling)tiling;

uint32_t propertyCount = 0;
vkGetPhysicalDeviceSparseImageFormatProperties2 (physicalDevice, &formatInfo, &propertyCount, 0);

std::vector<VkSparseImageFormatProperties2> properties (propertyCount);
for (uint32_t i = 0; i < propertyCount; ++i) {

    memset (&properties[i], 0, sizeof (properties[i]));
    properties[i].sType = VK_STRUCTURE_TYPE_SPARSE_IMAGE_FORMAT_PROPERTIES_2;

}
if (propertyCount > 0) {

    uint32_t written = propertyCount;
    vkGetPhysicalDeviceSparseImageFormatProperties2 (physicalDevice, &formatInfo, &written, properties.data ());
    propertyCount = written;

}

// 复用第 4 批的 helper：把 VkSparseImageFormatProperties2 的载荷摊平
std::vector<VkSparseImageFormatProperties> flat;
flat.reserve (propertyCount);
for (uint32_t i = 0; i < propertyCount; ++i) {

    flat.push_back (properties[i].properties);

}

lastVKError.clear ();
return %%H%%CreateVulkanSparseImageFormatPropertiesArray (flat.empty () ? 0 : flat.data (), propertyCount);
""",
    ),
    # ================= YCbCr conversion =================
    dict(
        name="create_sampler_ycbcr_conversion",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "format", "format"), ("int", "ycbcrModel", "ycbcrModel"), ("int", "ycbcrRange", "ycbcrRange"),
                ("int", "rSwizzle", "rSwizzle"), ("int", "gSwizzle", "gSwizzle"), ("int", "bSwizzle", "bSwizzle"),
                ("int", "aSwizzle", "aSwizzle"), ("int", "xChromaOffset", "xChromaOffset"), ("int", "yChromaOffset", "yChromaOffset"),
                ("int", "chromaFilter", "chromaFilter"), ("int", "forceExplicitReconstruction", "forceExplicitReconstruction")],
        body="""
PFN_vkCreateSamplerYcbcrConversion vkCreateSamplerYcbcrConversion =
    (PFN_vkCreateSamplerYcbcrConversion)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCreateSamplerYcbcrConversion");
if (!vkCreateSamplerYcbcrConversion) return %%N%%;

VkSamplerYcbcrConversionCreateInfo createInfo;
memset (&createInfo, 0, sizeof (createInfo));
createInfo.sType = VK_STRUCTURE_TYPE_SAMPLER_YCBCR_CONVERSION_CREATE_INFO;
createInfo.format = (VkFormat)format;
createInfo.ycbcrModel = (VkSamplerYcbcrModelConversion)ycbcrModel;
createInfo.ycbcrRange = (VkSamplerYcbcrRange)ycbcrRange;
createInfo.components.r = (VkComponentSwizzle)rSwizzle;
createInfo.components.g = (VkComponentSwizzle)gSwizzle;
createInfo.components.b = (VkComponentSwizzle)bSwizzle;
createInfo.components.a = (VkComponentSwizzle)aSwizzle;
createInfo.xChromaOffset = (VkChromaLocation)xChromaOffset;
createInfo.yChromaOffset = (VkChromaLocation)yChromaOffset;
createInfo.chromaFilter = (VkFilter)chromaFilter;
createInfo.forceExplicitReconstruction = forceExplicitReconstruction ? VK_TRUE : VK_FALSE;

VkSamplerYcbcrConversion conversion = VK_NULL_HANDLE;
VkResult result = vkCreateSamplerYcbcrConversion (device, &createInfo, 0, &conversion);
if (result != VK_SUCCESS) {

    lastVKError = "vkCreateSamplerYcbcrConversion failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue ((uint64_t)(uintptr_t)conversion);
""",
    ),
    dict(
        name="destroy_sampler_ycbcr_conversion",
        kind="void",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "conversionHigh", "conversionHigh"), ("int", "conversionLow", "conversionLow")],
        body="""
if (conversionHigh == 0 && conversionLow == 0) return;
PFN_vkDestroySamplerYcbcrConversion vkDestroySamplerYcbcrConversion =
    (PFN_vkDestroySamplerYcbcrConversion)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkDestroySamplerYcbcrConversion");
if (vkDestroySamplerYcbcrConversion) {

    vkDestroySamplerYcbcrConversion (device,
        (VkSamplerYcbcrConversion)(uintptr_t)CombineVulkanHandle (conversionHigh, conversionLow), 0);
    lastVKError.clear ();

}
""",
    ),
    # ================= Device groups / compute base / sparse2 =================
    dict(
        name="enumerate_physical_device_groups",
        kind="array",
        hdr="instance",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow")],
        body="""
PFN_vkEnumeratePhysicalDeviceGroups vkEnumeratePhysicalDeviceGroups =
    (PFN_vkEnumeratePhysicalDeviceGroups)vkGetInstanceProcAddr (instance, "vkEnumeratePhysicalDeviceGroups");
if (!vkEnumeratePhysicalDeviceGroups) {

    lastVKError = "vkEnumeratePhysicalDeviceGroups is unavailable";
    return %%A%%;

}

uint32_t groupCount = 0;
VkResult result = vkEnumeratePhysicalDeviceGroups (instance, &groupCount, 0);
if (result != VK_SUCCESS && result != VK_INCOMPLETE) {

    lastVKError = "vkEnumeratePhysicalDeviceGroups failed";
    return %%A%%;

}

std::vector<VkPhysicalDeviceGroupProperties> groups (groupCount);
for (uint32_t i = 0; i < groupCount; ++i) {

    memset (&groups[i], 0, sizeof (groups[i]));
    groups[i].sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_GROUP_PROPERTIES;

}
if (groupCount > 0) {

    uint32_t written = groupCount;
    result = vkEnumeratePhysicalDeviceGroups (instance, &written, groups.data ());
    if (result != VK_SUCCESS && result != VK_INCOMPLETE) {

        lastVKError = "vkEnumeratePhysicalDeviceGroups returned incomplete data";
        return %%A%%;

    }
    groupCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanPhysicalDeviceGroupPropertiesArray (groups.empty () ? 0 : groups.data (), groupCount);
""",
    ),
    dict(
        name="get_device_group_peer_memory_features",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "memoryTypeIndex", "memoryTypeIndex"), ("int", "localDeviceIndex", "localDeviceIndex"),
                ("int", "remoteDeviceIndex", "remoteDeviceIndex")],
        body="""
PFN_vkGetDeviceGroupPeerMemoryFeatures vkGetDeviceGroupPeerMemoryFeatures =
    (PFN_vkGetDeviceGroupPeerMemoryFeatures)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetDeviceGroupPeerMemoryFeatures");
if (!vkGetDeviceGroupPeerMemoryFeatures) return %%N%%;

VkPeerMemoryFeatureFlags peerFeatures = 0;
vkGetDeviceGroupPeerMemoryFeatures (device, (uint32_t)memoryTypeIndex, (uint32_t)localDeviceIndex, (uint32_t)remoteDeviceIndex, &peerFeatures);

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue ((uint64_t)peerFeatures);
""",
    ),
    dict(
        name="cmd_set_device_mask",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow"),
                ("int", "deviceMask", "deviceMask")],
        body="""
PFN_vkCmdSetDeviceMask vkCmdSetDeviceMask =
    (PFN_vkCmdSetDeviceMask)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdSetDeviceMask");
if (!vkCmdSetDeviceMask) return false;

VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
if (!commandBuffer) {

    lastVKError = "Missing Vulkan command buffer";
    return false;

}

vkCmdSetDeviceMask (commandBuffer, (uint32_t)deviceMask);

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="cmd_dispatch_base",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow"),
                ("int", "groupCountX", "groupCountX"), ("int", "groupCountY", "groupCountY"), ("int", "groupCountZ", "groupCountZ"),
                ("int", "baseGroupX", "baseGroupX"), ("int", "baseGroupY", "baseGroupY"), ("int", "baseGroupZ", "baseGroupZ")],
        body="""
PFN_vkCmdDispatchBase vkCmdDispatchBase =
    (PFN_vkCmdDispatchBase)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdDispatchBase");
if (!vkCmdDispatchBase) return false;

VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
if (!commandBuffer) {

    lastVKError = "Missing Vulkan command buffer";
    return false;

}

vkCmdDispatchBase (commandBuffer, (uint32_t)baseGroupX, (uint32_t)baseGroupY, (uint32_t)baseGroupZ,
    (uint32_t)groupCountX, (uint32_t)groupCountY, (uint32_t)groupCountZ);

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="get_image_sparse_memory_requirements2",
        kind="array",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "imageHigh", "imageHigh"), ("int", "imageLow", "imageLow")],
        body="""
PFN_vkGetImageSparseMemoryRequirements2 vkGetImageSparseMemoryRequirements2 =
    (PFN_vkGetImageSparseMemoryRequirements2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetImageSparseMemoryRequirements2");
if (!vkGetImageSparseMemoryRequirements2) return %%A%%;

VkImage image = (VkImage)(uintptr_t)CombineVulkanHandle (imageHigh, imageLow);
if (!image) {

    lastVKError = "Missing Vulkan image";
    return %%A%%;

}

VkImageSparseMemoryRequirementsInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_IMAGE_SPARSE_MEMORY_REQUIREMENTS_INFO_2;
info.image = image;

uint32_t requirementCount = 0;
vkGetImageSparseMemoryRequirements2 (device, &info, &requirementCount, 0);

std::vector<VkSparseImageMemoryRequirements2> requirements (requirementCount);
for (uint32_t i = 0; i < requirementCount; ++i) {

    memset (&requirements[i], 0, sizeof (requirements[i]));
    requirements[i].sType = VK_STRUCTURE_TYPE_SPARSE_IMAGE_MEMORY_REQUIREMENTS_2;

}
if (requirementCount > 0) {

    uint32_t written = requirementCount;
    vkGetImageSparseMemoryRequirements2 (device, &info, &written, requirements.data ());
    requirementCount = written;

}

// 复用第 4 批的 helper
std::vector<VkSparseImageMemoryRequirements> flat;
flat.reserve (requirementCount);
for (uint32_t i = 0; i < requirementCount; ++i) {

    flat.push_back (requirements[i].memoryRequirements);

}

lastVKError.clear ();
return %%H%%CreateVulkanSparseMemoryRequirementsArray (flat.empty () ? 0 : flat.data (), requirementCount);
""",
    ),
]
