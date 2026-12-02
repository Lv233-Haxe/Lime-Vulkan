#!/usr/bin/env python3
"""Batch 5 — Vulkan 1.1/1.2 2D core: feature/property queries, bindless,
memory-2, GPU-driven draw.

Imported by vk_gen.py, which concatenates FUNCS and EXTRA_HELPERS.
"""

import os

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "gen", "cpp_feature_table.txt"), encoding="utf-8", newline="\n") as f:
    FEATURE_TABLE = f.read()


EXTRA_HELPERS = r"""

static value CreateVulkanIntArray (const int* values, int count) {

    value result = alloc_array (count);
    for (int i = 0; i < count; ++i) {

        val_array_set_i (result, i, alloc_int (values[i]));

    }
    return result;

}


static hl_varray* HLCreateVulkanIntArray (const int* values, int count) {

    hl_varray* result = (hl_varray*)hl_alloc_array (&hlt_i32, count);
    int* data = hl_aptr (result, int);
    for (int i = 0; i < count; ++i) {

        data[i] = values[i];

    }
    return result;

}


static value CreateVulkanApiVersionValue (uint32_t apiVersion) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("major"), alloc_int ((int)VK_VERSION_MAJOR (apiVersion)));
    alloc_field (result, val_id ("minor"), alloc_int ((int)VK_VERSION_MINOR (apiVersion)));
    alloc_field (result, val_id ("patch"), alloc_int ((int)VK_VERSION_PATCH (apiVersion)));
    alloc_field (result, val_id ("variant"), alloc_int ((int)(apiVersion >> 29)));
    alloc_field (result, val_id ("raw"), CreateVulkanHandleValue ((uint64_t)apiVersion));
    return result;

}


static vdynamic* HLCreateVulkanApiVersionValue (uint32_t apiVersion) {

    const int id_major = hl_hash_utf8 ("major");
    const int id_minor = hl_hash_utf8 ("minor");
    const int id_patch = hl_hash_utf8 ("patch");
    const int id_variant = hl_hash_utf8 ("variant");
    const int id_raw = hl_hash_utf8 ("raw");

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, id_major, &hlt_i32, (int)VK_VERSION_MAJOR (apiVersion));
    hl_dyn_seti (result, id_minor, &hlt_i32, (int)VK_VERSION_MINOR (apiVersion));
    hl_dyn_seti (result, id_patch, &hlt_i32, (int)VK_VERSION_PATCH (apiVersion));
    hl_dyn_seti (result, id_variant, &hlt_i32, (int)(apiVersion >> 29));
    hl_dyn_setp (result, id_raw, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)apiVersion));
    return result;

}


static value CreateVulkanDescriptorSetLayoutSupportValue (const VkDescriptorSetLayoutSupport& support) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("supported"), alloc_bool (support.supported != VK_FALSE));
    return result;

}


static vdynamic* HLCreateVulkanDescriptorSetLayoutSupportValue (const VkDescriptorSetLayoutSupport& support) {

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, hl_hash_utf8 ("supported"), &hlt_bool, support.supported != VK_FALSE);
    return result;

}


static value CreateVulkanMemoryRequirements2Value (const VkMemoryRequirements2& requirements, const VkMemoryDedicatedRequirements& dedicated) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("size"), CreateVulkanHandleValue ((uint64_t)requirements.memoryRequirements.size));
    alloc_field (result, val_id ("alignment"), CreateVulkanHandleValue ((uint64_t)requirements.memoryRequirements.alignment));
    alloc_field (result, val_id ("memoryTypeBits"), alloc_int ((int)requirements.memoryRequirements.memoryTypeBits));
    alloc_field (result, val_id ("prefersDedicatedAllocation"), alloc_bool (dedicated.prefersDedicatedAllocation != VK_FALSE));
    alloc_field (result, val_id ("requiresDedicatedAllocation"), alloc_bool (dedicated.requiresDedicatedAllocation != VK_FALSE));
    return result;

}


static vdynamic* HLCreateVulkanMemoryRequirements2Value (const VkMemoryRequirements2& requirements, const VkMemoryDedicatedRequirements& dedicated) {

    const int id_size = hl_hash_utf8 ("size");
    const int id_alignment = hl_hash_utf8 ("alignment");
    const int id_memoryTypeBits = hl_hash_utf8 ("memoryTypeBits");
    const int id_prefers = hl_hash_utf8 ("prefersDedicatedAllocation");
    const int id_requires = hl_hash_utf8 ("requiresDedicatedAllocation");

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_setp (result, id_size, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)requirements.memoryRequirements.size));
    hl_dyn_setp (result, id_alignment, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)requirements.memoryRequirements.alignment));
    hl_dyn_seti (result, id_memoryTypeBits, &hlt_i32, (int)requirements.memoryRequirements.memoryTypeBits);
    hl_dyn_seti (result, id_prefers, &hlt_bool, dedicated.prefersDedicatedAllocation != VK_FALSE);
    hl_dyn_seti (result, id_requires, &hlt_bool, dedicated.requiresDedicatedAllocation != VK_FALSE);
    return result;

}


static value CreateVulkanDescriptorIndexingPropertiesValue (const VkPhysicalDeviceDescriptorIndexingProperties& p) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("maxUpdateAfterBindDescriptorsInAllPools"), alloc_int ((int)p.maxUpdateAfterBindDescriptorsInAllPools));
    alloc_field (result, val_id ("shaderUniformBufferArrayNonUniformIndexingNative"), alloc_bool (p.shaderUniformBufferArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("shaderSampledImageArrayNonUniformIndexingNative"), alloc_bool (p.shaderSampledImageArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("shaderStorageBufferArrayNonUniformIndexingNative"), alloc_bool (p.shaderStorageBufferArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("shaderStorageImageArrayNonUniformIndexingNative"), alloc_bool (p.shaderStorageImageArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("shaderInputAttachmentArrayNonUniformIndexingNative"), alloc_bool (p.shaderInputAttachmentArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("robustBufferAccessUpdateAfterBind"), alloc_bool (p.robustBufferAccessUpdateAfterBind != VK_FALSE));
    alloc_field (result, val_id ("quadDivergentImplicitLod"), alloc_bool (p.quadDivergentImplicitLod != VK_FALSE));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindSamplers"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindSamplers));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindUniformBuffers"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindUniformBuffers));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindStorageBuffers"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindStorageBuffers));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindSampledImages"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindSampledImages));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindStorageImages"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindStorageImages));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindInputAttachments"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindInputAttachments));
    alloc_field (result, val_id ("maxPerStageUpdateAfterBindResources"), alloc_int ((int)p.maxPerStageUpdateAfterBindResources));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindSamplers"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindSamplers));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindUniformBuffers"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindUniformBuffers));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindUniformBuffersDynamic"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindUniformBuffersDynamic));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindStorageBuffers"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindStorageBuffers));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindStorageBuffersDynamic"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindStorageBuffersDynamic));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindSampledImages"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindSampledImages));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindStorageImages"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindStorageImages));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindInputAttachments"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindInputAttachments));
    return result;

}


static vdynamic* HLCreateVulkanDescriptorIndexingPropertiesValue (const VkPhysicalDeviceDescriptorIndexingProperties& p) {

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, hl_hash_utf8 ("maxUpdateAfterBindDescriptorsInAllPools"), &hlt_i32, (int)p.maxUpdateAfterBindDescriptorsInAllPools);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderUniformBufferArrayNonUniformIndexingNative"), &hlt_bool, p.shaderUniformBufferArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderSampledImageArrayNonUniformIndexingNative"), &hlt_bool, p.shaderSampledImageArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderStorageBufferArrayNonUniformIndexingNative"), &hlt_bool, p.shaderStorageBufferArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderStorageImageArrayNonUniformIndexingNative"), &hlt_bool, p.shaderStorageImageArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderInputAttachmentArrayNonUniformIndexingNative"), &hlt_bool, p.shaderInputAttachmentArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("robustBufferAccessUpdateAfterBind"), &hlt_bool, p.robustBufferAccessUpdateAfterBind != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("quadDivergentImplicitLod"), &hlt_bool, p.quadDivergentImplicitLod != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindSamplers"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindSamplers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindUniformBuffers"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindUniformBuffers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindStorageBuffers"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindStorageBuffers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindSampledImages"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindSampledImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindStorageImages"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindStorageImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindInputAttachments"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindInputAttachments);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageUpdateAfterBindResources"), &hlt_i32, (int)p.maxPerStageUpdateAfterBindResources);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindSamplers"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindSamplers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindUniformBuffers"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindUniformBuffers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindUniformBuffersDynamic"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindUniformBuffersDynamic);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindStorageBuffers"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindStorageBuffers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindStorageBuffersDynamic"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindStorageBuffersDynamic);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindSampledImages"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindSampledImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindStorageImages"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindStorageImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindInputAttachments"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindInputAttachments);
    return result;

}


static value CreateVulkan12PropertiesValue (const VkPhysicalDeviceVulkan12Properties& p) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("driverID"), alloc_int ((int)p.driverID));
    alloc_field (result, val_id ("driverName"), alloc_string (p.driverName));
    alloc_field (result, val_id ("driverInfo"), alloc_string (p.driverInfo));
    alloc_field (result, val_id ("conformanceVersionMajor"), alloc_int ((int)p.conformanceVersion.major));
    alloc_field (result, val_id ("conformanceVersionMinor"), alloc_int ((int)p.conformanceVersion.minor));
    alloc_field (result, val_id ("conformanceVersionSubminor"), alloc_int ((int)p.conformanceVersion.subminor));
    alloc_field (result, val_id ("conformanceVersionPatch"), alloc_int ((int)p.conformanceVersion.patch));
    alloc_field (result, val_id ("denormBehaviorIndependence"), alloc_int ((int)p.denormBehaviorIndependence));
    alloc_field (result, val_id ("roundingModeIndependence"), alloc_int ((int)p.roundingModeIndependence));
    alloc_field (result, val_id ("maxUpdateAfterBindDescriptorsInAllPools"), alloc_int ((int)p.maxUpdateAfterBindDescriptorsInAllPools));
    alloc_field (result, val_id ("shaderUniformBufferArrayNonUniformIndexingNative"), alloc_bool (p.shaderUniformBufferArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("shaderSampledImageArrayNonUniformIndexingNative"), alloc_bool (p.shaderSampledImageArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("shaderStorageBufferArrayNonUniformIndexingNative"), alloc_bool (p.shaderStorageBufferArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("shaderStorageImageArrayNonUniformIndexingNative"), alloc_bool (p.shaderStorageImageArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("shaderInputAttachmentArrayNonUniformIndexingNative"), alloc_bool (p.shaderInputAttachmentArrayNonUniformIndexingNative != VK_FALSE));
    alloc_field (result, val_id ("robustBufferAccessUpdateAfterBind"), alloc_bool (p.robustBufferAccessUpdateAfterBind != VK_FALSE));
    alloc_field (result, val_id ("quadDivergentImplicitLod"), alloc_bool (p.quadDivergentImplicitLod != VK_FALSE));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindSamplers"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindSamplers));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindUniformBuffers"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindUniformBuffers));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindStorageBuffers"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindStorageBuffers));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindSampledImages"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindSampledImages));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindStorageImages"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindStorageImages));
    alloc_field (result, val_id ("maxPerStageDescriptorUpdateAfterBindInputAttachments"), alloc_int ((int)p.maxPerStageDescriptorUpdateAfterBindInputAttachments));
    alloc_field (result, val_id ("maxPerStageUpdateAfterBindResources"), alloc_int ((int)p.maxPerStageUpdateAfterBindResources));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindSamplers"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindSamplers));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindUniformBuffers"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindUniformBuffers));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindUniformBuffersDynamic"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindUniformBuffersDynamic));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindStorageBuffers"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindStorageBuffers));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindStorageBuffersDynamic"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindStorageBuffersDynamic));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindSampledImages"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindSampledImages));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindStorageImages"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindStorageImages));
    alloc_field (result, val_id ("maxDescriptorSetUpdateAfterBindInputAttachments"), alloc_int ((int)p.maxDescriptorSetUpdateAfterBindInputAttachments));
    alloc_field (result, val_id ("supportedDepthResolveModes"), alloc_int ((int)p.supportedDepthResolveModes));
    alloc_field (result, val_id ("supportedStencilResolveModes"), alloc_int ((int)p.supportedStencilResolveModes));
    alloc_field (result, val_id ("independentResolveNone"), alloc_bool (p.independentResolveNone != VK_FALSE));
    alloc_field (result, val_id ("independentResolve"), alloc_bool (p.independentResolve != VK_FALSE));
    alloc_field (result, val_id ("filterMinmaxSingleComponentFormats"), alloc_bool (p.filterMinmaxSingleComponentFormats != VK_FALSE));
    alloc_field (result, val_id ("filterMinmaxImageComponentMapping"), alloc_bool (p.filterMinmaxImageComponentMapping != VK_FALSE));
    alloc_field (result, val_id ("maxTimelineSemaphoreValueDifference"), CreateVulkanHandleValue ((uint64_t)p.maxTimelineSemaphoreValueDifference));
    alloc_field (result, val_id ("framebufferIntegerColorSampleCounts"), alloc_int ((int)p.framebufferIntegerColorSampleCounts));
    return result;

}


static vdynamic* HLCreateVulkan12PropertiesValue (const VkPhysicalDeviceVulkan12Properties& p) {

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, hl_hash_utf8 ("driverID"), &hlt_i32, (int)p.driverID);
    hl_dyn_setp (result, hl_hash_utf8 ("driverName"), &hlt_bytes,
        hl_copy_bytes ((const vbyte*)p.driverName, (int)std::strlen (p.driverName) + 1));
    hl_dyn_setp (result, hl_hash_utf8 ("driverInfo"), &hlt_bytes,
        hl_copy_bytes ((const vbyte*)p.driverInfo, (int)std::strlen (p.driverInfo) + 1));
    hl_dyn_seti (result, hl_hash_utf8 ("conformanceVersionMajor"), &hlt_i32, (int)p.conformanceVersion.major);
    hl_dyn_seti (result, hl_hash_utf8 ("conformanceVersionMinor"), &hlt_i32, (int)p.conformanceVersion.minor);
    hl_dyn_seti (result, hl_hash_utf8 ("conformanceVersionSubminor"), &hlt_i32, (int)p.conformanceVersion.subminor);
    hl_dyn_seti (result, hl_hash_utf8 ("conformanceVersionPatch"), &hlt_i32, (int)p.conformanceVersion.patch);
    hl_dyn_seti (result, hl_hash_utf8 ("denormBehaviorIndependence"), &hlt_i32, (int)p.denormBehaviorIndependence);
    hl_dyn_seti (result, hl_hash_utf8 ("roundingModeIndependence"), &hlt_i32, (int)p.roundingModeIndependence);
    hl_dyn_seti (result, hl_hash_utf8 ("maxUpdateAfterBindDescriptorsInAllPools"), &hlt_i32, (int)p.maxUpdateAfterBindDescriptorsInAllPools);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderUniformBufferArrayNonUniformIndexingNative"), &hlt_bool, p.shaderUniformBufferArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderSampledImageArrayNonUniformIndexingNative"), &hlt_bool, p.shaderSampledImageArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderStorageBufferArrayNonUniformIndexingNative"), &hlt_bool, p.shaderStorageBufferArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderStorageImageArrayNonUniformIndexingNative"), &hlt_bool, p.shaderStorageImageArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("shaderInputAttachmentArrayNonUniformIndexingNative"), &hlt_bool, p.shaderInputAttachmentArrayNonUniformIndexingNative != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("robustBufferAccessUpdateAfterBind"), &hlt_bool, p.robustBufferAccessUpdateAfterBind != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("quadDivergentImplicitLod"), &hlt_bool, p.quadDivergentImplicitLod != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindSamplers"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindSamplers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindUniformBuffers"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindUniformBuffers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindStorageBuffers"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindStorageBuffers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindSampledImages"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindSampledImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindStorageImages"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindStorageImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageDescriptorUpdateAfterBindInputAttachments"), &hlt_i32, (int)p.maxPerStageDescriptorUpdateAfterBindInputAttachments);
    hl_dyn_seti (result, hl_hash_utf8 ("maxPerStageUpdateAfterBindResources"), &hlt_i32, (int)p.maxPerStageUpdateAfterBindResources);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindSamplers"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindSamplers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindUniformBuffers"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindUniformBuffers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindUniformBuffersDynamic"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindUniformBuffersDynamic);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindStorageBuffers"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindStorageBuffers);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindStorageBuffersDynamic"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindStorageBuffersDynamic);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindSampledImages"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindSampledImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindStorageImages"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindStorageImages);
    hl_dyn_seti (result, hl_hash_utf8 ("maxDescriptorSetUpdateAfterBindInputAttachments"), &hlt_i32, (int)p.maxDescriptorSetUpdateAfterBindInputAttachments);
    hl_dyn_seti (result, hl_hash_utf8 ("supportedDepthResolveModes"), &hlt_i32, (int)p.supportedDepthResolveModes);
    hl_dyn_seti (result, hl_hash_utf8 ("supportedStencilResolveModes"), &hlt_i32, (int)p.supportedStencilResolveModes);
    hl_dyn_seti (result, hl_hash_utf8 ("independentResolveNone"), &hlt_bool, p.independentResolveNone != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("independentResolve"), &hlt_bool, p.independentResolve != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("filterMinmaxSingleComponentFormats"), &hlt_bool, p.filterMinmaxSingleComponentFormats != VK_FALSE);
    hl_dyn_seti (result, hl_hash_utf8 ("filterMinmaxImageComponentMapping"), &hlt_bool, p.filterMinmaxImageComponentMapping != VK_FALSE);
    hl_dyn_setp (result, hl_hash_utf8 ("maxTimelineSemaphoreValueDifference"), &hlt_dynobj,
        HLCreateVulkanHandleValue ((uint64_t)p.maxTimelineSemaphoreValueDifference));
    hl_dyn_seti (result, hl_hash_utf8 ("framebufferIntegerColorSampleCounts"), &hlt_i32, (int)p.framebufferIntegerColorSampleCounts);
    return result;

}
""" + FEATURE_TABLE


FUNCS = [
    # ---------------- 1.1 instance / feature plumbing ----------------
    dict(
        name="enumerate_instance_version",
        kind="obj",
        hdr="window",
        params=[],
        body="""
PFN_vkEnumerateInstanceVersion vkEnumerateInstanceVersion =
    (PFN_vkEnumerateInstanceVersion)vkGetInstanceProcAddr (VK_NULL_HANDLE, "vkEnumerateInstanceVersion");
if (!vkEnumerateInstanceVersion) {

    lastVKError = "vkEnumerateInstanceVersion is unavailable";
    return %%N%%;

}

uint32_t apiVersion = 0;
VkResult result = vkEnumerateInstanceVersion (&apiVersion);
if (result != VK_SUCCESS) {

    lastVKError = "vkEnumerateInstanceVersion failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanApiVersionValue (apiVersion);
""",
    ),
    dict(
        name="get_physical_device_features2",
        kind="array",
        hx_elem="Int",
        hdr="inst",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("value", "structTypes", "structTypes")],
        body="""
PFN_vkGetPhysicalDeviceFeatures2 vkGetPhysicalDeviceFeatures2 =
    (PFN_vkGetPhysicalDeviceFeatures2)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceFeatures2");
if (!vkGetPhysicalDeviceFeatures2) {

    lastVKError = "vkGetPhysicalDeviceFeatures2 is unavailable";
    return %%A%%;

}

std::vector<int> requested = Get%%H%%VulkanIntVector (structTypes);
if (requested.empty ()) {

    lastVKError = "No Vulkan feature struct types were requested";
    return %%A%%;

}

std::vector<uint8_t> storage;
std::vector<size_t> offsets;
std::vector<const VulkanFeatureStructInfo*> infos;

for (size_t i = 0; i < requested.size (); ++i) {

    const VulkanFeatureStructInfo* info = FindVulkanFeatureStructInfo ((VkStructureType)requested[i]);
    if (!info) {

        lastVKError = "Unsupported Vulkan feature struct type in the requested chain";
        return %%A%%;

    }

    size_t aligned = (storage.size () + 7) & ~(size_t)7;
    storage.resize (aligned + info->size, 0);
    offsets.push_back (aligned);
    infos.push_back (info);

}

for (size_t i = 0; i < infos.size (); ++i) {

    VkBaseOutStructure* header = (VkBaseOutStructure*)(storage.data () + offsets[i]);
    header->sType = infos[i]->sType;
    header->pNext = (i + 1 < infos.size ()) ? (VkBaseOutStructure*)(storage.data () + offsets[i + 1]) : 0;

}

VkPhysicalDeviceFeatures2 features2;
memset (&features2, 0, sizeof (features2));
features2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2;
features2.pNext = storage.empty () ? 0 : (void*)storage.data ();
vkGetPhysicalDeviceFeatures2 (physicalDevice, &features2);

std::vector<int> packedResult;
for (size_t i = 0; i < infos.size (); ++i) {

    uint32_t words = (infos[i]->size - vulkanFeatureDataOffset) / 4;
    packedResult.push_back ((int)infos[i]->sType);
    packedResult.push_back ((int)words);

    const uint32_t* data = (const uint32_t*)(storage.data () + offsets[i] + vulkanFeatureDataOffset);
    for (uint32_t w = 0; w < words; ++w) {

        packedResult.push_back (data[w] != 0 ? 1 : 0);

    }

}

lastVKError.clear ();
return %%H%%CreateVulkanIntArray (packedResult.empty () ? 0 : packedResult.data (), (int)packedResult.size ());
""",
    ),
    dict(
        name="get_descriptor_indexing_properties",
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

VkPhysicalDeviceDescriptorIndexingProperties properties;
memset (&properties, 0, sizeof (properties));
properties.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DESCRIPTOR_INDEXING_PROPERTIES;

VkPhysicalDeviceProperties2 properties2;
memset (&properties2, 0, sizeof (properties2));
properties2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
properties2.pNext = &properties;

vkGetPhysicalDeviceProperties2 (physicalDevice, &properties2);

lastVKError.clear ();
return %%H%%CreateVulkanDescriptorIndexingPropertiesValue (properties);
""",
    ),
    dict(
        name="get_vulkan12_properties",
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

VkPhysicalDeviceVulkan12Properties properties;
memset (&properties, 0, sizeof (properties));
properties.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_PROPERTIES;

VkPhysicalDeviceProperties2 properties2;
memset (&properties2, 0, sizeof (properties2));
properties2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
properties2.pNext = &properties;

vkGetPhysicalDeviceProperties2 (physicalDevice, &properties2);

lastVKError.clear ();
return %%H%%CreateVulkan12PropertiesValue (properties);
""",
    ),
    # ---------------- 1.1 memory / bind ----------------
    dict(
        name="get_buffer_memory_requirements2",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "bufferHigh", "bufferHigh"), ("int", "bufferLow", "bufferLow")],
        body="""
PFN_vkGetBufferMemoryRequirements2 vkGetBufferMemoryRequirements2 =
    (PFN_vkGetBufferMemoryRequirements2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetBufferMemoryRequirements2");
if (!vkGetBufferMemoryRequirements2) return %%N%%;

VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (bufferHigh, bufferLow);
if (!buffer) {

    lastVKError = "Missing Vulkan buffer";
    return %%N%%;

}

VkBufferMemoryRequirementsInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_BUFFER_MEMORY_REQUIREMENTS_INFO_2;
info.buffer = buffer;

VkMemoryDedicatedRequirements dedicated;
memset (&dedicated, 0, sizeof (dedicated));
dedicated.sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_REQUIREMENTS;

VkMemoryRequirements2 requirements;
memset (&requirements, 0, sizeof (requirements));
requirements.sType = VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2;
requirements.pNext = &dedicated;

vkGetBufferMemoryRequirements2 (device, &info, &requirements);

lastVKError.clear ();
return %%H%%CreateVulkanMemoryRequirements2Value (requirements, dedicated);
""",
    ),
    dict(
        name="get_image_memory_requirements2",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "imageHigh", "imageHigh"), ("int", "imageLow", "imageLow")],
        body="""
PFN_vkGetImageMemoryRequirements2 vkGetImageMemoryRequirements2 =
    (PFN_vkGetImageMemoryRequirements2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetImageMemoryRequirements2");
if (!vkGetImageMemoryRequirements2) return %%N%%;

VkImage image = (VkImage)(uintptr_t)CombineVulkanHandle (imageHigh, imageLow);
if (!image) {

    lastVKError = "Missing Vulkan image";
    return %%N%%;

}

VkImageMemoryRequirementsInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_REQUIREMENTS_INFO_2;
info.image = image;

VkMemoryDedicatedRequirements dedicated;
memset (&dedicated, 0, sizeof (dedicated));
dedicated.sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_REQUIREMENTS;

VkMemoryRequirements2 requirements;
memset (&requirements, 0, sizeof (requirements));
requirements.sType = VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2;
requirements.pNext = &dedicated;

vkGetImageMemoryRequirements2 (device, &info, &requirements);

lastVKError.clear ();
return %%H%%CreateVulkanMemoryRequirements2Value (requirements, dedicated);
""",
    ),
    dict(
        name="bind_buffer_memory2",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "bufferHigh", "bufferHigh"), ("int", "bufferLow", "bufferLow"),
                ("int", "memoryHigh", "memoryHigh"), ("int", "memoryLow", "memoryLow"),
                ("int", "offsetHigh", "offsetHigh"), ("int", "offsetLow", "offsetLow")],
        body="""
PFN_vkBindBufferMemory2 vkBindBufferMemory2 =
    (PFN_vkBindBufferMemory2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkBindBufferMemory2");
if (!vkBindBufferMemory2) return false;

VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (bufferHigh, bufferLow);
VkDeviceMemory memory = (VkDeviceMemory)(uintptr_t)CombineVulkanHandle (memoryHigh, memoryLow);
if (!buffer || !memory) {

    lastVKError = "Missing Vulkan buffer or device memory";
    return false;

}

VkBindBufferMemoryInfo bindInfo;
memset (&bindInfo, 0, sizeof (bindInfo));
bindInfo.sType = VK_STRUCTURE_TYPE_BIND_BUFFER_MEMORY_INFO;
bindInfo.buffer = buffer;
bindInfo.memory = memory;
bindInfo.memoryOffset = (VkDeviceSize)(uintptr_t)CombineVulkanHandle (offsetHigh, offsetLow);

VkResult result = vkBindBufferMemory2 (device, 1, &bindInfo);
if (result != VK_SUCCESS) {

    lastVKError = "vkBindBufferMemory2 failed";
    return false;

}

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="bind_image_memory2",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "imageHigh", "imageHigh"), ("int", "imageLow", "imageLow"),
                ("int", "memoryHigh", "memoryHigh"), ("int", "memoryLow", "memoryLow"),
                ("int", "offsetHigh", "offsetHigh"), ("int", "offsetLow", "offsetLow")],
        body="""
PFN_vkBindImageMemory2 vkBindImageMemory2 =
    (PFN_vkBindImageMemory2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkBindImageMemory2");
if (!vkBindImageMemory2) return false;

VkImage image = (VkImage)(uintptr_t)CombineVulkanHandle (imageHigh, imageLow);
VkDeviceMemory memory = (VkDeviceMemory)(uintptr_t)CombineVulkanHandle (memoryHigh, memoryLow);
if (!image || !memory) {

    lastVKError = "Missing Vulkan image or device memory";
    return false;

}

VkBindImageMemoryInfo bindInfo;
memset (&bindInfo, 0, sizeof (bindInfo));
bindInfo.sType = VK_STRUCTURE_TYPE_BIND_IMAGE_MEMORY_INFO;
bindInfo.image = image;
bindInfo.memory = memory;
bindInfo.memoryOffset = (VkDeviceSize)(uintptr_t)CombineVulkanHandle (offsetHigh, offsetLow);

VkResult result = vkBindImageMemory2 (device, 1, &bindInfo);
if (result != VK_SUCCESS) {

    lastVKError = "vkBindImageMemory2 failed";
    return false;

}

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="get_device_queue2",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "flags", "flags"), ("int", "queueFamilyIndex", "queueFamilyIndex"),
                ("int", "queueIndex", "queueIndex")],
        body="""
PFN_vkGetDeviceQueue2 vkGetDeviceQueue2 =
    (PFN_vkGetDeviceQueue2)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetDeviceQueue2");
if (!vkGetDeviceQueue2) return %%N%%;

VkDeviceQueueInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_INFO_2;
info.flags = (VkDeviceQueueCreateFlags)flags;
info.queueFamilyIndex = (uint32_t)queueFamilyIndex;
info.queueIndex = (uint32_t)queueIndex;

VkQueue queue = VK_NULL_HANDLE;
vkGetDeviceQueue2 (device, &info, &queue);
if (!queue) {

    lastVKError = "vkGetDeviceQueue2 returned no queue for that family index";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanQueueValue (queue, queueFamilyIndex, queueIndex);
""",
    ),
    dict(
        name="get_descriptor_set_layout_support",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("value", "bindings", "bindings")],
        body="""
std::vector<int> packed = Get%%H%%VulkanIntVector (bindings);
if (packed.size () < 2 || packed.size () < (size_t)(2 + packed[1] * 4)) {

    lastVKError = "Invalid Vulkan descriptor set layout binding list";
    return %%N%%;

}

std::vector<VkDescriptorSetLayoutBinding> nativeBindings;
nativeBindings.reserve ((size_t)packed[1]);
for (int i = 0; i < packed[1]; ++i) {

    int base = 2 + i * 4;
    VkDescriptorSetLayoutBinding binding;
    memset (&binding, 0, sizeof (binding));
    binding.binding = (uint32_t)packed[base];
    binding.descriptorType = (VkDescriptorType)packed[base + 1];
    binding.descriptorCount = (uint32_t)packed[base + 2];
    binding.stageFlags = (VkShaderStageFlags)packed[base + 3];
    nativeBindings.push_back (binding);

}

PFN_vkGetDescriptorSetLayoutSupport vkGetDescriptorSetLayoutSupport =
    (PFN_vkGetDescriptorSetLayoutSupport)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetDescriptorSetLayoutSupport");
if (!vkGetDescriptorSetLayoutSupport) return %%N%%;

VkDescriptorSetLayoutCreateInfo createInfo;
memset (&createInfo, 0, sizeof (createInfo));
createInfo.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
createInfo.flags = (VkDescriptorSetLayoutCreateFlags)packed[0];
createInfo.bindingCount = (uint32_t)nativeBindings.size ();
createInfo.pBindings = nativeBindings.empty () ? 0 : nativeBindings.data ();

VkDescriptorSetLayoutSupport support;
memset (&support, 0, sizeof (support));
support.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_SUPPORT;
vkGetDescriptorSetLayoutSupport (device, &createInfo, &support);

lastVKError.clear ();
return %%H%%CreateVulkanDescriptorSetLayoutSupportValue (support);
""",
    ),
    # ---------------- 1.2 buffer device address ----------------
    dict(
        name="get_buffer_device_address",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "bufferHigh", "bufferHigh"), ("int", "bufferLow", "bufferLow")],
        body="""
PFN_vkGetBufferDeviceAddress vkGetBufferDeviceAddress =
    (PFN_vkGetBufferDeviceAddress)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetBufferDeviceAddress");
if (!vkGetBufferDeviceAddress) return %%N%%;

VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (bufferHigh, bufferLow);
if (!buffer) {

    lastVKError = "Missing Vulkan buffer";
    return %%N%%;

}

VkBufferDeviceAddressInfo info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO;
info.buffer = buffer;

VkDeviceAddress address = vkGetBufferDeviceAddress (device, &info);

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue ((uint64_t)address);
""",
    ),
    dict(
        name="get_buffer_opaque_capture_address",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "bufferHigh", "bufferHigh"), ("int", "bufferLow", "bufferLow")],
        body="""
PFN_vkGetBufferOpaqueCaptureAddress vkGetBufferOpaqueCaptureAddress =
    (PFN_vkGetBufferOpaqueCaptureAddress)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetBufferOpaqueCaptureAddress");
if (!vkGetBufferOpaqueCaptureAddress) return %%N%%;

VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (bufferHigh, bufferLow);
if (!buffer) {

    lastVKError = "Missing Vulkan buffer";
    return %%N%%;

}

VkBufferDeviceAddressInfo info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO;
info.buffer = buffer;

uint64_t address = vkGetBufferOpaqueCaptureAddress (device, &info);

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue (address);
""",
    ),
    dict(
        name="get_device_memory_opaque_capture_address",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "memoryHigh", "memoryHigh"), ("int", "memoryLow", "memoryLow")],
        body="""
PFN_vkGetDeviceMemoryOpaqueCaptureAddress vkGetDeviceMemoryOpaqueCaptureAddress =
    (PFN_vkGetDeviceMemoryOpaqueCaptureAddress)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetDeviceMemoryOpaqueCaptureAddress");
if (!vkGetDeviceMemoryOpaqueCaptureAddress) return %%N%%;

VkDeviceMemory memory = (VkDeviceMemory)(uintptr_t)CombineVulkanHandle (memoryHigh, memoryLow);
if (!memory) {

    lastVKError = "Missing Vulkan device memory";
    return %%N%%;

}

VkDeviceMemoryOpaqueCaptureAddressInfo info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_DEVICE_MEMORY_OPAQUE_CAPTURE_ADDRESS_INFO;
info.memory = memory;

uint64_t address = vkGetDeviceMemoryOpaqueCaptureAddress (device, &info);

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue (address);
""",
    ),
    # ---------------- 1.2 GPU-driven draw ----------------
    dict(
        name="cmd_draw_indirect_count",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow"),
                ("value", "state", "state")],
        body="""
std::vector<int> packed = Get%%H%%VulkanIntVector (state);
if (packed.size () < 10) {

    lastVKError = "Invalid Vulkan draw-indirect-count parameter list";
    return false;

}

VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (packed[0], packed[1]);
VkBuffer countBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (packed[4], packed[5]);
if (!commandBuffer || !buffer || !countBuffer) {

    lastVKError = "Missing Vulkan command buffer, buffer, or count buffer";
    return false;

}

PFN_vkCmdDrawIndirectCount vkCmdDrawIndirectCount =
    (PFN_vkCmdDrawIndirectCount)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdDrawIndirectCount");
if (!vkCmdDrawIndirectCount) return false;

vkCmdDrawIndirectCount (commandBuffer, buffer, (VkDeviceSize)(uintptr_t)CombineVulkanHandle (packed[2], packed[3]), countBuffer,
    (VkDeviceSize)(uintptr_t)CombineVulkanHandle (packed[6], packed[7]), (uint32_t)packed[8], (uint32_t)packed[9]);

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="cmd_draw_indexed_indirect_count",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow"),
                ("value", "state", "state")],
        body="""
std::vector<int> packed = Get%%H%%VulkanIntVector (state);
if (packed.size () < 10) {

    lastVKError = "Invalid Vulkan indexed-draw-indirect-count parameter list";
    return false;

}

VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (packed[0], packed[1]);
VkBuffer countBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (packed[4], packed[5]);
if (!commandBuffer || !buffer || !countBuffer) {

    lastVKError = "Missing Vulkan command buffer, buffer, or count buffer";
    return false;

}

PFN_vkCmdDrawIndexedIndirectCount vkCmdDrawIndexedIndirectCount =
    (PFN_vkCmdDrawIndexedIndirectCount)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdDrawIndexedIndirectCount");
if (!vkCmdDrawIndexedIndirectCount) return false;

vkCmdDrawIndexedIndirectCount (commandBuffer, buffer, (VkDeviceSize)(uintptr_t)CombineVulkanHandle (packed[2], packed[3]), countBuffer,
    (VkDeviceSize)(uintptr_t)CombineVulkanHandle (packed[6], packed[7]), (uint32_t)packed[8], (uint32_t)packed[9]);

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="trim_command_pool",
        kind="void",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "commandPoolHigh", "commandPoolHigh"), ("int", "commandPoolLow", "commandPoolLow"),
                ("int", "flags", "flags")],
        body="""
PFN_vkTrimCommandPool vkTrimCommandPool =
    (PFN_vkTrimCommandPool)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkTrimCommandPool");
if (!vkTrimCommandPool) return;

VkCommandPool commandPool = (VkCommandPool)(uintptr_t)CombineVulkanHandle (commandPoolHigh, commandPoolLow);
if (!commandPool) {

    lastVKError = "Missing Vulkan command pool";
    return;

}

vkTrimCommandPool (device, commandPool, (VkCommandPoolTrimFlags)flags);
lastVKError.clear ();
return;
""",
    ),
]
