#!/usr/bin/env python3
"""Generate all boilerplate for a new batch of lime_vk_* CFFI functions.

Emits ready-to-splice snippets for:
  NativeCFFI.hx          - @:cffi decls, cpp.Callable, CFFI.load (neko), @:hlNative
  ExternalInterface.cpp  - real impls, #else stubs, DEFINE_PRIME, DEFINE_HL_PRIM

The _loadPrime signature string is derived from the C++ neko parameter list, so
the Haxe side can never drift from the C++ side.
"""

import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "gen")
os.makedirs(OUT, exist_ok=True)

CPP_TO_SIG = {"value": "o", "int": "i", "bool": "b", "double": "d", "HxString": "s", "void": "v",
              "bytes": "o"}   # Bytes: neko `value`, HL `Bytes*`, both map to sig char "o"
HAXE_DECL_TYPE = {"value": "Dynamic", "int": "Int", "double": "Float", "HxString": "String", "bool": "Bool",
                 "bytes": "Bytes"}
HAXE_CALLABLE_TYPE = {"value": "cpp.Object", "int": "Int", "double": "Float", "HxString": "String", "bool": "Bool",
                     "bytes": "cpp.Object"}

# HL placeholder types
HL_PARAM_TYPE = {
    "value": "hl_varray*",     # arrays only in this batch
    "int": "int",
    "double": "double",
    "HxString": "hl_vstring*",
    "bool": "bool",
    "bytes": "Bytes*",
}

# neko-side C++ type per logical type (cpp_type in the FUNCS table is the LOGICAL type)
NEKO_PARAM_TYPE = {
    "value": "value",
    "int": "int",
    "double": "double",
    "HxString": "HxString",
    "bool": "bool",
    "bytes": "value",
}
HL_NATIVE_DECL = {"value": "hl.NativeArray<Dynamic>", "int": "Int", "double": "Float", "HxString": "String", "bool": "Bool",
                  "bytes": "Bytes"}
HL_NATIVE_RET = {"value": "hl.NativeArray<Dynamic>", "bool": "Bool", "void": "Void"}
HL_RET_TYPE = {"value": "vdynamic*", "bool": "bool", "void": "void"}
HL_ARR_RET_TYPE = "hl_varray*"
HL_REG_RET = {"value": "_DYN", "bool": "_BOOL", "void": "_VOID", "array": "_ARR"}


def T(text):
    """Convert leading groups of 4 spaces into one tab."""
    out = []
    for ln in text.strip("\n").split("\n"):
        stripped = ln.lstrip(" ")
        n = len(ln) - len(stripped)
        assert n % 4 == 0, "bad indent (%d): %r" % (n, ln)
        out.append("\t" * (n // 4) + stripped.rstrip())
    return "\n".join(out)


# --------------------------------------------------------------------------
# function table
# --------------------------------------------------------------------------
# name, cpp_ret, hx_ret, params (after the implicit `value window`), body
# params: list of (cpp_type, cpp_name, hx_name)
# `kind` is "obj" (returns value object), "array" (returns value array),
# "bool" or "void" - it only drives the HL return type + registration macro.

FUNCS = [
    dict(
        name="get_physical_device_features",
        kind="obj",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow")],
        body="""

PFN_vkGetPhysicalDeviceFeatures vkGetPhysicalDeviceFeatures = (PFN_vkGetPhysicalDeviceFeatures)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceFeatures");
if (!vkGetPhysicalDeviceFeatures) {

    lastVKError = "vkGetPhysicalDeviceFeatures is unavailable";
    return %%N%%;

}

VkPhysicalDeviceFeatures features;
memset (&features, 0, sizeof (features));
vkGetPhysicalDeviceFeatures (physicalDevice, &features);

lastVKError.clear ();
return %%H%%CreateVulkanFeaturesValue (features);
""",
    ),
    dict(
        name="get_physical_device_format_properties",
        kind="obj",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "format", "format")],
        body="""

PFN_vkGetPhysicalDeviceFormatProperties vkGetPhysicalDeviceFormatProperties = (PFN_vkGetPhysicalDeviceFormatProperties)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceFormatProperties");
if (!vkGetPhysicalDeviceFormatProperties) {

    lastVKError = "vkGetPhysicalDeviceFormatProperties is unavailable";
    return %%N%%;

}

VkFormatProperties properties;
memset (&properties, 0, sizeof (properties));
vkGetPhysicalDeviceFormatProperties (physicalDevice, (VkFormat)format, &properties);

lastVKError.clear ();
return %%H%%CreateVulkanFormatPropertiesValue (properties);
""",
    ),
    dict(
        name="get_physical_device_image_format_properties",
        kind="obj",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "format", "format"), ("int", "imageType", "imageType"), ("int", "tiling", "tiling"),
                ("int", "usage", "usage"), ("int", "flags", "flags")],
        body="""

PFN_vkGetPhysicalDeviceImageFormatProperties vkGetPhysicalDeviceImageFormatProperties = (PFN_vkGetPhysicalDeviceImageFormatProperties)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceImageFormatProperties");
if (!vkGetPhysicalDeviceImageFormatProperties) {

    lastVKError = "vkGetPhysicalDeviceImageFormatProperties is unavailable";
    return %%N%%;

}

VkImageFormatProperties properties;
memset (&properties, 0, sizeof (properties));
VkResult result = vkGetPhysicalDeviceImageFormatProperties (physicalDevice, (VkFormat)format, (VkImageType)imageType,
    (VkImageTiling)tiling, (VkImageUsageFlags)usage, (VkImageCreateFlags)flags, &properties);

if (result == VK_ERROR_FORMAT_NOT_SUPPORTED) {

    lastVKError = "Vulkan image format is not supported by this physical device";
    return %%N%%;

}

if (result != VK_SUCCESS) {

    lastVKError = "vkGetPhysicalDeviceImageFormatProperties failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanImageFormatPropertiesValue (properties);
""",
    ),
    dict(
        name="get_physical_device_memory_properties",
        kind="obj",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow")],
        body="""

PFN_vkGetPhysicalDeviceMemoryProperties vkGetPhysicalDeviceMemoryProperties = (PFN_vkGetPhysicalDeviceMemoryProperties)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceMemoryProperties");
if (!vkGetPhysicalDeviceMemoryProperties) {

    lastVKError = "vkGetPhysicalDeviceMemoryProperties is unavailable";
    return %%N%%;

}

VkPhysicalDeviceMemoryProperties properties;
memset (&properties, 0, sizeof (properties));
vkGetPhysicalDeviceMemoryProperties (physicalDevice, &properties);

lastVKError.clear ();
return %%H%%CreateVulkanMemoryPropertiesValue (properties);
""",
    ),
    dict(
        name="get_physical_device_sparse_image_format_properties",
        kind="array",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("int", "format", "format"), ("int", "imageType", "imageType"), ("int", "samples", "samples"),
                ("int", "usage", "usage"), ("int", "tiling", "tiling")],
        body="""

PFN_vkGetPhysicalDeviceSparseImageFormatProperties vkGetPhysicalDeviceSparseImageFormatProperties = (PFN_vkGetPhysicalDeviceSparseImageFormatProperties)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceSparseImageFormatProperties");
if (!vkGetPhysicalDeviceSparseImageFormatProperties) {

    lastVKError = "vkGetPhysicalDeviceSparseImageFormatProperties is unavailable";
    return %%A%%;

}

uint32_t propertyCount = 0;
vkGetPhysicalDeviceSparseImageFormatProperties (physicalDevice, (VkFormat)format, (VkImageType)imageType,
    (VkSampleCountFlagBits)samples, (VkImageUsageFlags)usage, (VkImageTiling)tiling, &propertyCount, 0);

std::vector<VkSparseImageFormatProperties> properties (propertyCount);
if (propertyCount > 0) {

    uint32_t written = propertyCount;
    vkGetPhysicalDeviceSparseImageFormatProperties (physicalDevice, (VkFormat)format, (VkImageType)imageType,
        (VkSampleCountFlagBits)samples, (VkImageUsageFlags)usage, (VkImageTiling)tiling, &written, properties.data ());
    propertyCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanSparseImageFormatPropertiesArray (properties.data (), propertyCount);
""",
    ),
    dict(
        name="create_buffer_view",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "bufferHigh", "bufferHigh"), ("int", "bufferLow", "bufferLow"),
                ("int", "format", "format"), ("int", "offset", "offset"), ("int", "range", "range")],
        body="""
PFN_vkCreateBufferView vkCreateBufferView = (PFN_vkCreateBufferView)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCreateBufferView");
if (!vkCreateBufferView) return %%N%%;

VkBuffer buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (bufferHigh, bufferLow);
if (!buffer || format == VK_FORMAT_UNDEFINED) {

    lastVKError = "Missing Vulkan buffer or buffer view format";
    return %%N%%;

}

VkBufferViewCreateInfo createInfo;
memset (&createInfo, 0, sizeof (createInfo));
createInfo.sType = VK_STRUCTURE_TYPE_BUFFER_VIEW_CREATE_INFO;
createInfo.buffer = buffer;
createInfo.format = (VkFormat)format;
createInfo.offset = (VkDeviceSize)(uint32_t)offset;
createInfo.range = (VkDeviceSize)(uint32_t)range;

VkBufferView bufferView = VK_NULL_HANDLE;
VkResult result = vkCreateBufferView (device, &createInfo, 0, &bufferView);
if (result != VK_SUCCESS) {

    lastVKError = "vkCreateBufferView failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue ((uint64_t)(uintptr_t)bufferView);
""",
    ),
    dict(
        name="destroy_buffer_view",
        kind="void",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "bufferViewHigh", "bufferViewHigh"), ("int", "bufferViewLow", "bufferViewLow")],
        body="""
if (bufferViewHigh == 0 && bufferViewLow == 0) return;
VkBufferView bufferView = (VkBufferView)(uintptr_t)CombineVulkanHandle (bufferViewHigh, bufferViewLow);
PFN_vkDestroyBufferView vkDestroyBufferView = (PFN_vkDestroyBufferView)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkDestroyBufferView");
if (vkDestroyBufferView) {

    vkDestroyBufferView (device, bufferView, 0);
    lastVKError.clear ();

}
""",
    ),
    dict(
        name="get_device_queue",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "queueFamilyIndex", "queueFamilyIndex"), ("int", "queueIndex", "queueIndex")],
        body="""
PFN_vkGetDeviceQueue vkGetDeviceQueue = (PFN_vkGetDeviceQueue)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetDeviceQueue");
if (!vkGetDeviceQueue) return %%N%%;

VkQueue queue = VK_NULL_HANDLE;
vkGetDeviceQueue (device, (uint32_t)queueFamilyIndex, (uint32_t)queueIndex, &queue);
if (!queue) {

    lastVKError = "vkGetDeviceQueue returned no queue for that family index";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanQueueValue (queue, queueFamilyIndex, queueIndex);
""",
    ),
    dict(
        name="get_device_memory_commitment",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "memoryHigh", "memoryHigh"), ("int", "memoryLow", "memoryLow")],
        body="""
PFN_vkGetDeviceMemoryCommitment vkGetDeviceMemoryCommitment = (PFN_vkGetDeviceMemoryCommitment)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetDeviceMemoryCommitment");
if (!vkGetDeviceMemoryCommitment) return %%N%%;

VkDeviceMemory memory = (VkDeviceMemory)(uintptr_t)CombineVulkanHandle (memoryHigh, memoryLow);
if (!memory) {

    lastVKError = "Missing Vulkan device memory";
    return %%N%%;

}

VkDeviceSize committedMemory = 0;
vkGetDeviceMemoryCommitment (device, memory, &committedMemory);

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue ((uint64_t)committedMemory);
""",
    ),
    dict(
        name="get_image_sparse_memory_requirements",
        kind="array",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "imageHigh", "imageHigh"), ("int", "imageLow", "imageLow")],
        body="""
PFN_vkGetImageSparseMemoryRequirements vkGetImageSparseMemoryRequirements = (PFN_vkGetImageSparseMemoryRequirements)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetImageSparseMemoryRequirements");
if (!vkGetImageSparseMemoryRequirements) return %%A%%;

VkImage image = (VkImage)(uintptr_t)CombineVulkanHandle (imageHigh, imageLow);
if (!image) {

    lastVKError = "Missing Vulkan image";
    return %%A%%;

}

uint32_t requirementCount = 0;
vkGetImageSparseMemoryRequirements (device, image, &requirementCount, 0);

std::vector<VkSparseImageMemoryRequirements> requirements (requirementCount);
if (requirementCount > 0) {

    uint32_t written = requirementCount;
    vkGetImageSparseMemoryRequirements (device, image, &written, requirements.data ());
    requirementCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanSparseMemoryRequirementsArray (requirements.data (), requirementCount);
""",
    ),
    dict(
        name="merge_pipeline_caches",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "destinationHigh", "destinationHigh"), ("int", "destinationLow", "destinationLow"),
                ("value", "sourceCaches", "sourceCaches")],
        body="""
PFN_vkMergePipelineCaches vkMergePipelineCaches = (PFN_vkMergePipelineCaches)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkMergePipelineCaches");
if (!vkMergePipelineCaches) return false;

VkPipelineCache destination = (VkPipelineCache)(uintptr_t)CombineVulkanHandle (destinationHigh, destinationLow);
if (!destination) {

    lastVKError = "Missing destination Vulkan pipeline cache";
    return false;

}

std::vector<VkPipelineCache> sources = GetVulkanPipelineCaches (sourceCaches);
if (sources.empty ()) {

    lastVKError = "No source Vulkan pipeline caches were supplied";
    return false;

}

VkResult result = vkMergePipelineCaches (device, destination, (uint32_t)sources.size (), sources.data ());
if (result != VK_SUCCESS) {

    lastVKError = "vkMergePipelineCaches failed";
    return false;

}

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="get_render_area_granularity",
        kind="obj",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "renderPassHigh", "renderPassHigh"), ("int", "renderPassLow", "renderPassLow")],
        body="""
PFN_vkGetRenderAreaGranularity vkGetRenderAreaGranularity = (PFN_vkGetRenderAreaGranularity)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkGetRenderAreaGranularity");
if (!vkGetRenderAreaGranularity) return %%N%%;

VkRenderPass renderPass = (VkRenderPass)(uintptr_t)CombineVulkanHandle (renderPassHigh, renderPassLow);
if (!renderPass) {

    lastVKError = "Missing Vulkan render pass";
    return %%N%%;

}

VkExtent2D granularity;
memset (&granularity, 0, sizeof (granularity));
vkGetRenderAreaGranularity (device, renderPass, &granularity);

lastVKError.clear ();
return %%H%%CreateVulkanExtent2DValue (granularity);
""",
    ),
    dict(
        name="set_event",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "eventHigh", "eventHigh"), ("int", "eventLow", "eventLow")],
        body="""
PFN_vkSetEvent vkSetEvent = (PFN_vkSetEvent)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkSetEvent");
if (!vkSetEvent) return false;

VkEvent event = (VkEvent)(uintptr_t)CombineVulkanHandle (eventHigh, eventLow);
if (!event) {

    lastVKError = "Missing Vulkan event";
    return false;

}

VkResult result = vkSetEvent (device, event);
if (result != VK_SUCCESS) {

    lastVKError = "vkSetEvent failed";
    return false;

}

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="reset_event",
        kind="bool",
        hdr="dev",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
                ("int", "eventHigh", "eventHigh"), ("int", "eventLow", "eventLow")],
        body="""
PFN_vkResetEvent vkResetEvent = (PFN_vkResetEvent)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkResetEvent");
if (!vkResetEvent) return false;

VkEvent event = (VkEvent)(uintptr_t)CombineVulkanHandle (eventHigh, eventLow);
if (!event) {

    lastVKError = "Missing Vulkan event";
    return false;

}

VkResult result = vkResetEvent (device, event);
if (result != VK_SUCCESS) {

    lastVKError = "vkResetEvent failed";
    return false;

}

lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="enumerate_instance_extension_properties",
        kind="array",
        hdr="window",
        params=[("HxString", "layerName", "layerName")],
        body="""

PFN_vkEnumerateInstanceExtensionProperties vkEnumerateInstanceExtensionProperties = (PFN_vkEnumerateInstanceExtensionProperties)vkGetInstanceProcAddr (VK_NULL_HANDLE, "vkEnumerateInstanceExtensionProperties");
if (!vkEnumerateInstanceExtensionProperties) {

    lastVKError = "vkEnumerateInstanceExtensionProperties is unavailable";
    return %%A%%;

}

const char* layerNameUTF8 = %%STR%%;
uint32_t propertyCount = 0;
VkResult result = vkEnumerateInstanceExtensionProperties (layerNameUTF8, &propertyCount, 0);
if (result != VK_SUCCESS && result != VK_INCOMPLETE) {

    lastVKError = "vkEnumerateInstanceExtensionProperties failed";
    return %%A%%;

}

std::vector<VkExtensionProperties> properties (propertyCount);
if (propertyCount > 0) {

    uint32_t written = propertyCount;
    vkEnumerateInstanceExtensionProperties (layerNameUTF8, &written, properties.data ());
    propertyCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanExtensionPropertiesArray (properties.data (), propertyCount);
""",
    ),
    dict(
        name="enumerate_instance_layer_properties",
        kind="array",
        hdr="window",
        params=[],
        body="""

PFN_vkEnumerateInstanceLayerProperties vkEnumerateInstanceLayerProperties = (PFN_vkEnumerateInstanceLayerProperties)vkGetInstanceProcAddr (VK_NULL_HANDLE, "vkEnumerateInstanceLayerProperties");
if (!vkEnumerateInstanceLayerProperties) {

    lastVKError = "vkEnumerateInstanceLayerProperties is unavailable";
    return %%A%%;

}

uint32_t propertyCount = 0;
VkResult result = vkEnumerateInstanceLayerProperties (&propertyCount, 0);
if (result != VK_SUCCESS && result != VK_INCOMPLETE) {

    lastVKError = "vkEnumerateInstanceLayerProperties failed";
    return %%A%%;

}

std::vector<VkLayerProperties> properties (propertyCount);
if (propertyCount > 0) {

    uint32_t written = propertyCount;
    vkEnumerateInstanceLayerProperties (&written, properties.data ());
    propertyCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanLayerPropertiesArray (properties.data (), propertyCount);
""",
    ),
    dict(
        name="enumerate_device_extension_properties",
        kind="array",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                ("HxString", "layerName", "layerName")],
        body="""

PFN_vkEnumerateDeviceExtensionProperties vkEnumerateDeviceExtensionProperties = (PFN_vkEnumerateDeviceExtensionProperties)vkGetInstanceProcAddr (instance, "vkEnumerateDeviceExtensionProperties");
if (!vkEnumerateDeviceExtensionProperties) {

    lastVKError = "vkEnumerateDeviceExtensionProperties is unavailable";
    return %%A%%;

}

const char* layerNameUTF8 = %%STR%%;
uint32_t propertyCount = 0;
VkResult result = vkEnumerateDeviceExtensionProperties (physicalDevice, layerNameUTF8, &propertyCount, 0);
if (result != VK_SUCCESS && result != VK_INCOMPLETE) {

    lastVKError = "vkEnumerateDeviceExtensionProperties failed";
    return %%A%%;

}

std::vector<VkExtensionProperties> properties (propertyCount);
if (propertyCount > 0) {

    uint32_t written = propertyCount;
    vkEnumerateDeviceExtensionProperties (physicalDevice, layerNameUTF8, &written, properties.data ());
    propertyCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanExtensionPropertiesArray (properties.data (), propertyCount);
""",
    ),
    dict(
        name="enumerate_device_layer_properties",
        kind="array",
        params=[("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow")],
        body="""

PFN_vkEnumerateDeviceLayerProperties vkEnumerateDeviceLayerProperties = (PFN_vkEnumerateDeviceLayerProperties)vkGetInstanceProcAddr (instance, "vkEnumerateDeviceLayerProperties");
if (!vkEnumerateDeviceLayerProperties) {

    lastVKError = "vkEnumerateDeviceLayerProperties is unavailable";
    return %%A%%;

}

uint32_t propertyCount = 0;
VkResult result = vkEnumerateDeviceLayerProperties (physicalDevice, &propertyCount, 0);
if (result != VK_SUCCESS && result != VK_INCOMPLETE) {

    lastVKError = "vkEnumerateDeviceLayerProperties failed";
    return %%A%%;

}

std::vector<VkLayerProperties> properties (propertyCount);
if (propertyCount > 0) {

    uint32_t written = propertyCount;
    vkEnumerateDeviceLayerProperties (physicalDevice, &written, properties.data ());
    propertyCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanLayerPropertiesArray (properties.data (), propertyCount);
""",
    ),
]

# --------------------------------------------------------------------------
# optional extra batches: vk_batchN.py each expose FUNCS and EXTRA_HELPERS.
# Loaded BEFORE the metadata pass so the derived fields get filled in;
# the helper text is appended after HELPERS is defined.
# --------------------------------------------------------------------------
import importlib.util as _ilu

_BATCH_HELPERS = []
for _entry in sorted(os.listdir(HERE)):
    if not (_entry.startswith("vk_batch") and _entry.endswith(".py")):
        continue
    _spec = _ilu.spec_from_file_location(_entry[:-3], os.path.join(HERE, _entry))
    _mod = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    FUNCS.extend(_mod.FUNCS)
    _BATCH_HELPERS.append(_mod.EXTRA_HELPERS)
    print("loaded batch module %s (%d functions)" % (_entry, len(_mod.FUNCS)))


# --------------------------------------------------------------------------
# derived metadata
# --------------------------------------------------------------------------


def sig_of(fn):
    s = "".join(CPP_TO_SIG[t] for t, _, _ in fn["params"])
    return "o" + s + CPP_TO_SIG[fn["cpp_ret"]]


for fn in FUNCS:
    fn["cpp_ret"] = {"obj": "value", "array": "value", "bool": "bool", "void": "void"}[fn["kind"]]
    fn["hl_ret"] = HL_ARR_RET_TYPE if fn["kind"] == "array" else HL_RET_TYPE[fn["cpp_ret"]]
    fn["hx_ret"] = {"void": "Void", "bool": "Bool"}.get(fn["cpp_ret"], "Dynamic")
    _elem = fn.get("hx_elem", "Dynamic")
    fn["hx_native_ret"] = {"void": "Void", "bool": "Bool"}.get(
        fn["cpp_ret"], ("hl.NativeArray<%s>" % _elem) if fn["kind"] == "array" else "Dynamic")
    fn["sig"] = sig_of(fn)
    fn["argc"] = len(fn["params"]) + 1          # +1 for the window handle
    fn["prime"] = "DEFINE_PRIME%d%s" % (fn["argc"], "v" if fn["cpp_ret"] == "void" else "")
    fn["hl_reg_ret"] = {"obj": "_DYN", "array": "_ARR", "bool": "_BOOL", "void": "_VOID"}[fn["kind"]]
    fn["hl_reg_args"] = "_TCFFIPOINTER" + "".join(
        {"int": " _I32", "value": " _ARR", "HxString": " _STRING", "bool": " _BOOL", "double": " _F64",
         "bytes": " _TBYTES"}[t]
        for t, _, _ in fn["params"]
    )
    fn["callable"] = "->".join(["cpp.Object"] + [HAXE_CALLABLE_TYPE[t] for t, _, _ in fn["params"]]
                               + [{"value": "cpp.Object", "bool": "Bool", "void": "cpp.Void"}[fn["cpp_ret"]]])
    fn["hx_decl_params"] = "".join(
        ",\n\t\t%s:%s" % (hx, HAXE_DECL_TYPE[t] if t != "value" else "Array<Dynamic>") for t, _, hx in fn["params"]
    )
    fn["hx_decl_params_flat"] = ", ".join(
        "%s:%s" % (hx, HAXE_DECL_TYPE[t] if t != "value" else "Array<Dynamic>") for t, _, hx in fn["params"]
    )
    fn["hl_params_decl"] = ", ".join("%s %s" % (HL_PARAM_TYPE[t], c) for t, c, _ in fn["params"])
    fn["neko_params_decl"] = ", ".join("%s %s" % (NEKO_PARAM_TYPE[t], c) for t, c, _ in fn["params"])
    fn["hx_native_params_flat"] = ", ".join(
        "%s:%s" % (hx, HL_NATIVE_DECL[t] if t != "value" else "hl.NativeArray<Dynamic>") for t, _, hx in fn["params"]
    )
    fn["hl_native_params"] = ", ".join(
        "%s:%s" % (hx, HL_NATIVE_DECL[t] if t != "value" else "hl.NativeArray<Dynamic>") for t, _, hx in fn["params"]
    )


def split_lines(prefix, params, indent, cont_indent, prefix2=None, suffix=""):
    """Wrap a parameter list at ~140 columns, continuing with `cont_indent`."""
    tokens = [p.strip() for p in params.split(",")] if params else []
    lines, cur = [], prefix
    for i, tok in enumerate(tokens):
        piece = tok + ("," if i < len(tokens) - 1 else "")
        candidate = (cur + (" " if cur and not cur.endswith("(") and not cur.endswith(" ") else "") + piece) if False else None
        if not cur.strip().endswith("(") and cur != prefix:
            pass
        # simple greedy packing
        add = (tok + ("," if i < len(tokens) - 1 else ""))
        sep = " " if cur and not cur.endswith(("(", " ")) else ""
        if len(cur) + len(sep) + len(add) > 140 and cur != prefix:
            lines.append(cur)
            cur = cont_indent + add
        else:
            cur = cur + sep + add
    if cur:
        lines.append(cur)
    out = "\n".join(lines) + suffix
    return out


# --------------------------------------------------------------------------
# emit
# --------------------------------------------------------------------------
HELPERS = r"""
static const int LIME_VULKAN_FEATURE_COUNT = 55;

static void GetVulkanFeatureFields (const VkPhysicalDeviceFeatures& features, const char** names, VkBool32* values) {

    int i = 0;
#define LIME_VK_FEATURE_FIELD(field) names[i] = #field; values[i] = features.field; ++i
    LIME_VK_FEATURE_FIELD (robustBufferAccess);
    LIME_VK_FEATURE_FIELD (fullDrawIndexUint32);
    LIME_VK_FEATURE_FIELD (imageCubeArray);
    LIME_VK_FEATURE_FIELD (independentBlend);
    LIME_VK_FEATURE_FIELD (geometryShader);
    LIME_VK_FEATURE_FIELD (tessellationShader);
    LIME_VK_FEATURE_FIELD (sampleRateShading);
    LIME_VK_FEATURE_FIELD (dualSrcBlend);
    LIME_VK_FEATURE_FIELD (logicOp);
    LIME_VK_FEATURE_FIELD (multiDrawIndirect);
    LIME_VK_FEATURE_FIELD (drawIndirectFirstInstance);
    LIME_VK_FEATURE_FIELD (depthClamp);
    LIME_VK_FEATURE_FIELD (depthBiasClamp);
    LIME_VK_FEATURE_FIELD (fillModeNonSolid);
    LIME_VK_FEATURE_FIELD (depthBounds);
    LIME_VK_FEATURE_FIELD (wideLines);
    LIME_VK_FEATURE_FIELD (largePoints);
    LIME_VK_FEATURE_FIELD (alphaToOne);
    LIME_VK_FEATURE_FIELD (multiViewport);
    LIME_VK_FEATURE_FIELD (samplerAnisotropy);
    LIME_VK_FEATURE_FIELD (textureCompressionETC2);
    LIME_VK_FEATURE_FIELD (textureCompressionASTC_LDR);
    LIME_VK_FEATURE_FIELD (textureCompressionBC);
    LIME_VK_FEATURE_FIELD (occlusionQueryPrecise);
    LIME_VK_FEATURE_FIELD (pipelineStatisticsQuery);
    LIME_VK_FEATURE_FIELD (vertexPipelineStoresAndAtomics);
    LIME_VK_FEATURE_FIELD (fragmentStoresAndAtomics);
    LIME_VK_FEATURE_FIELD (shaderTessellationAndGeometryPointSize);
    LIME_VK_FEATURE_FIELD (shaderImageGatherExtended);
    LIME_VK_FEATURE_FIELD (shaderStorageImageExtendedFormats);
    LIME_VK_FEATURE_FIELD (shaderStorageImageMultisample);
    LIME_VK_FEATURE_FIELD (shaderStorageImageReadWithoutFormat);
    LIME_VK_FEATURE_FIELD (shaderStorageImageWriteWithoutFormat);
    LIME_VK_FEATURE_FIELD (shaderUniformBufferArrayDynamicIndexing);
    LIME_VK_FEATURE_FIELD (shaderSampledImageArrayDynamicIndexing);
    LIME_VK_FEATURE_FIELD (shaderStorageBufferArrayDynamicIndexing);
    LIME_VK_FEATURE_FIELD (shaderStorageImageArrayDynamicIndexing);
    LIME_VK_FEATURE_FIELD (shaderClipDistance);
    LIME_VK_FEATURE_FIELD (shaderCullDistance);
    LIME_VK_FEATURE_FIELD (shaderFloat64);
    LIME_VK_FEATURE_FIELD (shaderInt64);
    LIME_VK_FEATURE_FIELD (shaderInt16);
    LIME_VK_FEATURE_FIELD (shaderResourceResidency);
    LIME_VK_FEATURE_FIELD (shaderResourceMinLod);
    LIME_VK_FEATURE_FIELD (sparseBinding);
    LIME_VK_FEATURE_FIELD (sparseResidencyBuffer);
    LIME_VK_FEATURE_FIELD (sparseResidencyImage2D);
    LIME_VK_FEATURE_FIELD (sparseResidencyImage3D);
    LIME_VK_FEATURE_FIELD (sparseResidency2Samples);
    LIME_VK_FEATURE_FIELD (sparseResidency4Samples);
    LIME_VK_FEATURE_FIELD (sparseResidency8Samples);
    LIME_VK_FEATURE_FIELD (sparseResidency16Samples);
    LIME_VK_FEATURE_FIELD (sparseResidencyAliased);
    LIME_VK_FEATURE_FIELD (variableMultisampleRate);
    LIME_VK_FEATURE_FIELD (inheritedQueries);
#undef LIME_VK_FEATURE_FIELD

}


static value CreateVulkanFeaturesValue (const VkPhysicalDeviceFeatures& features) {

    const char* names[LIME_VULKAN_FEATURE_COUNT];
    VkBool32 values[LIME_VULKAN_FEATURE_COUNT];
    GetVulkanFeatureFields (features, names, values);

    value result = alloc_empty_object ();
    for (int i = 0; i < LIME_VULKAN_FEATURE_COUNT; ++i) {

        alloc_field (result, val_id (names[i]), alloc_bool (values[i] != VK_FALSE));

    }

    return result;

}


static vdynamic* HLCreateVulkanFeaturesValue (const VkPhysicalDeviceFeatures& features) {

    const char* names[LIME_VULKAN_FEATURE_COUNT];
    VkBool32 values[LIME_VULKAN_FEATURE_COUNT];
    GetVulkanFeatureFields (features, names, values);

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    for (int i = 0; i < LIME_VULKAN_FEATURE_COUNT; ++i) {

        hl_dyn_seti (result, hl_hash_utf8 (names[i]), &hlt_bool, values[i] != VK_FALSE);

    }

    return result;

}


static value CreateVulkanFormatPropertiesValue (const VkFormatProperties& properties) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("linearTilingFeatures"), alloc_int ((int)properties.linearTilingFeatures));
    alloc_field (result, val_id ("optimalTilingFeatures"), alloc_int ((int)properties.optimalTilingFeatures));
    alloc_field (result, val_id ("bufferFeatures"), alloc_int ((int)properties.bufferFeatures));
    return result;

}


static vdynamic* HLCreateVulkanFormatPropertiesValue (const VkFormatProperties& properties) {

    const int id_linearTilingFeatures = hl_hash_utf8 ("linearTilingFeatures");
    const int id_optimalTilingFeatures = hl_hash_utf8 ("optimalTilingFeatures");
    const int id_bufferFeatures = hl_hash_utf8 ("bufferFeatures");

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, id_linearTilingFeatures, &hlt_i32, (int)properties.linearTilingFeatures);
    hl_dyn_seti (result, id_optimalTilingFeatures, &hlt_i32, (int)properties.optimalTilingFeatures);
    hl_dyn_seti (result, id_bufferFeatures, &hlt_i32, (int)properties.bufferFeatures);
    return result;

}


static value CreateVulkanExtent2DValue (const VkExtent2D& extent) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("width"), alloc_int ((int)extent.width));
    alloc_field (result, val_id ("height"), alloc_int ((int)extent.height));
    return result;

}


static vdynamic* HLCreateVulkanExtent2DValue (const VkExtent2D& extent) {

    const int id_width = hl_hash_utf8 ("width");
    const int id_height = hl_hash_utf8 ("height");

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, id_width, &hlt_i32, (int)extent.width);
    hl_dyn_seti (result, id_height, &hlt_i32, (int)extent.height);
    return result;

}


static value CreateVulkanExtent3DValue (const VkExtent3D& extent) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("width"), alloc_int ((int)extent.width));
    alloc_field (result, val_id ("height"), alloc_int ((int)extent.height));
    alloc_field (result, val_id ("depth"), alloc_int ((int)extent.depth));
    return result;

}


static vdynamic* HLCreateVulkanExtent3DValue (const VkExtent3D& extent) {

    const int id_width = hl_hash_utf8 ("width");
    const int id_height = hl_hash_utf8 ("height");
    const int id_depth = hl_hash_utf8 ("depth");

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, id_width, &hlt_i32, (int)extent.width);
    hl_dyn_seti (result, id_height, &hlt_i32, (int)extent.height);
    hl_dyn_seti (result, id_depth, &hlt_i32, (int)extent.depth);
    return result;

}


static value CreateVulkanQueueValue (VkQueue queue, int queueFamilyIndex, int queueIndex) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("handle"), CreateVulkanHandleValue ((uint64_t)(uintptr_t)queue));
    alloc_field (result, val_id ("queueFamilyIndex"), alloc_int (queueFamilyIndex));
    alloc_field (result, val_id ("queueIndex"), alloc_int (queueIndex));
    return result;

}


static vdynamic* HLCreateVulkanQueueValue (VkQueue queue, int queueFamilyIndex, int queueIndex) {

    const int id_handle = hl_hash_utf8 ("handle");
    const int id_queueFamilyIndex = hl_hash_utf8 ("queueFamilyIndex");
    const int id_queueIndex = hl_hash_utf8 ("queueIndex");

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_setp (result, id_handle, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)(uintptr_t)queue));
    hl_dyn_seti (result, id_queueFamilyIndex, &hlt_i32, queueFamilyIndex);
    hl_dyn_seti (result, id_queueIndex, &hlt_i32, queueIndex);
    return result;

}


static value CreateVulkanImageFormatPropertiesValue (const VkImageFormatProperties& properties) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("maxExtent"), CreateVulkanExtent3DValue (properties.maxExtent));
    alloc_field (result, val_id ("maxMipLevels"), alloc_int ((int)properties.maxMipLevels));
    alloc_field (result, val_id ("maxArrayLayers"), alloc_int ((int)properties.maxArrayLayers));
    alloc_field (result, val_id ("sampleCounts"), alloc_int ((int)properties.sampleCounts));
    alloc_field (result, val_id ("maxResourceSize"), CreateVulkanHandleValue ((uint64_t)properties.maxResourceSize));
    return result;

}


static vdynamic* HLCreateVulkanImageFormatPropertiesValue (const VkImageFormatProperties& properties) {

    const int id_maxExtent = hl_hash_utf8 ("maxExtent");
    const int id_maxMipLevels = hl_hash_utf8 ("maxMipLevels");
    const int id_maxArrayLayers = hl_hash_utf8 ("maxArrayLayers");
    const int id_sampleCounts = hl_hash_utf8 ("sampleCounts");
    const int id_maxResourceSize = hl_hash_utf8 ("maxResourceSize");

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_setp (result, id_maxExtent, &hlt_dynobj, HLCreateVulkanExtent3DValue (properties.maxExtent));
    hl_dyn_seti (result, id_maxMipLevels, &hlt_i32, (int)properties.maxMipLevels);
    hl_dyn_seti (result, id_maxArrayLayers, &hlt_i32, (int)properties.maxArrayLayers);
    hl_dyn_seti (result, id_sampleCounts, &hlt_i32, (int)properties.sampleCounts);
    hl_dyn_setp (result, id_maxResourceSize, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)properties.maxResourceSize));
    return result;

}


static value CreateVulkanMemoryPropertiesValue (const VkPhysicalDeviceMemoryProperties& properties) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("memoryTypeCount"), alloc_int ((int)properties.memoryTypeCount));

    value memoryTypes = alloc_array (properties.memoryTypeCount);
    for (uint32_t i = 0; i < properties.memoryTypeCount; ++i) {

        value memoryType = alloc_empty_object ();
        alloc_field (memoryType, val_id ("propertyFlags"), alloc_int ((int)properties.memoryTypes[i].propertyFlags));
        alloc_field (memoryType, val_id ("heapIndex"), alloc_int ((int)properties.memoryTypes[i].heapIndex));
        val_array_set_i (memoryTypes, i, memoryType);

    }
    alloc_field (result, val_id ("memoryTypes"), memoryTypes);

    alloc_field (result, val_id ("memoryHeapCount"), alloc_int ((int)properties.memoryHeapCount));

    value memoryHeaps = alloc_array (properties.memoryHeapCount);
    for (uint32_t i = 0; i < properties.memoryHeapCount; ++i) {

        value memoryHeap = alloc_empty_object ();
        alloc_field (memoryHeap, val_id ("size"), CreateVulkanHandleValue ((uint64_t)properties.memoryHeaps[i].size));
        alloc_field (memoryHeap, val_id ("flags"), alloc_int ((int)properties.memoryHeaps[i].flags));
        val_array_set_i (memoryHeaps, i, memoryHeap);

    }
    alloc_field (result, val_id ("memoryHeaps"), memoryHeaps);

    return result;

}


static vdynamic* HLCreateVulkanMemoryPropertiesValue (const VkPhysicalDeviceMemoryProperties& properties) {

    const int id_memoryTypeCount = hl_hash_utf8 ("memoryTypeCount");
    const int id_memoryTypes = hl_hash_utf8 ("memoryTypes");
    const int id_memoryHeapCount = hl_hash_utf8 ("memoryHeapCount");
    const int id_memoryHeaps = hl_hash_utf8 ("memoryHeaps");
    const int id_propertyFlags = hl_hash_utf8 ("propertyFlags");
    const int id_heapIndex = hl_hash_utf8 ("heapIndex");
    const int id_size = hl_hash_utf8 ("size");
    const int id_flags = hl_hash_utf8 ("flags");

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, id_memoryTypeCount, &hlt_i32, (int)properties.memoryTypeCount);

    hl_varray* memoryTypes = (hl_varray*)hl_alloc_array (&hlt_dynobj, properties.memoryTypeCount);
    vdynamic** memoryTypesData = hl_aptr (memoryTypes, vdynamic*);
    for (uint32_t i = 0; i < properties.memoryTypeCount; ++i) {

        vdynamic* memoryType = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_seti (memoryType, id_propertyFlags, &hlt_i32, (int)properties.memoryTypes[i].propertyFlags);
        hl_dyn_seti (memoryType, id_heapIndex, &hlt_i32, (int)properties.memoryTypes[i].heapIndex);
        *memoryTypesData++ = memoryType;

    }
    hl_dyn_setp (result, id_memoryTypes, &hlt_array, memoryTypes);

    hl_dyn_seti (result, id_memoryHeapCount, &hlt_i32, (int)properties.memoryHeapCount);

    hl_varray* memoryHeaps = (hl_varray*)hl_alloc_array (&hlt_dynobj, properties.memoryHeapCount);
    vdynamic** memoryHeapsData = hl_aptr (memoryHeaps, vdynamic*);
    for (uint32_t i = 0; i < properties.memoryHeapCount; ++i) {

        vdynamic* memoryHeap = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_setp (memoryHeap, id_size, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)properties.memoryHeaps[i].size));
        hl_dyn_seti (memoryHeap, id_flags, &hlt_i32, (int)properties.memoryHeaps[i].flags);
        *memoryHeapsData++ = memoryHeap;

    }
    hl_dyn_setp (result, id_memoryHeaps, &hlt_array, memoryHeaps);

    return result;

}


static value CreateVulkanSparseImageFormatPropertiesArray (const VkSparseImageFormatProperties* properties, uint32_t count) {

    value result = alloc_array (count);
    for (uint32_t i = 0; i < count; ++i) {

        value entry = alloc_empty_object ();
        alloc_field (entry, val_id ("aspectMask"), alloc_int ((int)properties[i].aspectMask));
        alloc_field (entry, val_id ("imageGranularity"), CreateVulkanExtent3DValue (properties[i].imageGranularity));
        alloc_field (entry, val_id ("flags"), alloc_int ((int)properties[i].flags));
        val_array_set_i (result, i, entry);

    }
    return result;

}


static hl_varray* HLCreateVulkanSparseImageFormatPropertiesArray (const VkSparseImageFormatProperties* properties, uint32_t count) {

    const int id_aspectMask = hl_hash_utf8 ("aspectMask");
    const int id_imageGranularity = hl_hash_utf8 ("imageGranularity");
    const int id_flags = hl_hash_utf8 ("flags");

    hl_varray* result = (hl_varray*)hl_alloc_array (&hlt_dynobj, count);
    vdynamic** data = hl_aptr (result, vdynamic*);
    for (uint32_t i = 0; i < count; ++i) {

        vdynamic* entry = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_seti (entry, id_aspectMask, &hlt_i32, (int)properties[i].aspectMask);
        hl_dyn_setp (entry, id_imageGranularity, &hlt_dynobj, HLCreateVulkanExtent3DValue (properties[i].imageGranularity));
        hl_dyn_seti (entry, id_flags, &hlt_i32, (int)properties[i].flags);
        *data++ = entry;

    }
    return result;

}


static value CreateVulkanSparseMemoryRequirementsArray (const VkSparseImageMemoryRequirements* requirements, uint32_t count) {

    value result = alloc_array (count);
    for (uint32_t i = 0; i < count; ++i) {

        value entry = alloc_empty_object ();
        alloc_field (entry, val_id ("aspectMask"), alloc_int ((int)requirements[i].formatProperties.aspectMask));
        alloc_field (entry, val_id ("imageGranularity"), CreateVulkanExtent3DValue (requirements[i].formatProperties.imageGranularity));
        alloc_field (entry, val_id ("flags"), alloc_int ((int)requirements[i].formatProperties.flags));
        alloc_field (entry, val_id ("imageMipTailFirstLod"), alloc_int ((int)requirements[i].imageMipTailFirstLod));
        alloc_field (entry, val_id ("imageMipTailSize"), CreateVulkanHandleValue ((uint64_t)requirements[i].imageMipTailSize));
        alloc_field (entry, val_id ("imageMipTailOffset"), CreateVulkanHandleValue ((uint64_t)requirements[i].imageMipTailOffset));
        alloc_field (entry, val_id ("imageMipTailStride"), CreateVulkanHandleValue ((uint64_t)requirements[i].imageMipTailStride));
        val_array_set_i (result, i, entry);

    }
    return result;

}


static hl_varray* HLCreateVulkanSparseMemoryRequirementsArray (const VkSparseImageMemoryRequirements* requirements, uint32_t count) {

    const int id_aspectMask = hl_hash_utf8 ("aspectMask");
    const int id_imageGranularity = hl_hash_utf8 ("imageGranularity");
    const int id_flags = hl_hash_utf8 ("flags");
    const int id_imageMipTailFirstLod = hl_hash_utf8 ("imageMipTailFirstLod");
    const int id_imageMipTailSize = hl_hash_utf8 ("imageMipTailSize");
    const int id_imageMipTailOffset = hl_hash_utf8 ("imageMipTailOffset");
    const int id_imageMipTailStride = hl_hash_utf8 ("imageMipTailStride");

    hl_varray* result = (hl_varray*)hl_alloc_array (&hlt_dynobj, count);
    vdynamic** data = hl_aptr (result, vdynamic*);
    for (uint32_t i = 0; i < count; ++i) {

        vdynamic* entry = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_seti (entry, id_aspectMask, &hlt_i32, (int)requirements[i].formatProperties.aspectMask);
        hl_dyn_setp (entry, id_imageGranularity, &hlt_dynobj, HLCreateVulkanExtent3DValue (requirements[i].formatProperties.imageGranularity));
        hl_dyn_seti (entry, id_flags, &hlt_i32, (int)requirements[i].formatProperties.flags);
        hl_dyn_seti (entry, id_imageMipTailFirstLod, &hlt_i32, (int)requirements[i].imageMipTailFirstLod);
        hl_dyn_setp (entry, id_imageMipTailSize, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)requirements[i].imageMipTailSize));
        hl_dyn_setp (entry, id_imageMipTailOffset, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)requirements[i].imageMipTailOffset));
        hl_dyn_setp (entry, id_imageMipTailStride, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)requirements[i].imageMipTailStride));
        *data++ = entry;

    }
    return result;

}


static value CreateVulkanExtensionPropertiesArray (const VkExtensionProperties* properties, uint32_t count) {

    value result = alloc_array (count);
    for (uint32_t i = 0; i < count; ++i) {

        value entry = alloc_empty_object ();
        alloc_field (entry, val_id ("name"), alloc_string (properties[i].extensionName));
        alloc_field (entry, val_id ("specVersion"), alloc_int ((int)properties[i].specVersion));
        val_array_set_i (result, i, entry);

    }
    return result;

}


static hl_varray* HLCreateVulkanExtensionPropertiesArray (const VkExtensionProperties* properties, uint32_t count) {

    const int id_name = hl_hash_utf8 ("name");
    const int id_specVersion = hl_hash_utf8 ("specVersion");

    hl_varray* result = (hl_varray*)hl_alloc_array (&hlt_dynobj, count);
    vdynamic** data = hl_aptr (result, vdynamic*);
    for (uint32_t i = 0; i < count; ++i) {

        vdynamic* entry = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_setp (entry, id_name, &hlt_bytes,
            hl_copy_bytes ((const vbyte*)properties[i].extensionName, (int)std::strlen (properties[i].extensionName) + 1));
        hl_dyn_seti (entry, id_specVersion, &hlt_i32, (int)properties[i].specVersion);
        *data++ = entry;

    }
    return result;

}


static value CreateVulkanLayerPropertiesArray (const VkLayerProperties* properties, uint32_t count) {

    value result = alloc_array (count);
    for (uint32_t i = 0; i < count; ++i) {

        value entry = alloc_empty_object ();
        alloc_field (entry, val_id ("name"), alloc_string (properties[i].layerName));
        alloc_field (entry, val_id ("specVersion"), alloc_int ((int)properties[i].specVersion));
        alloc_field (entry, val_id ("implementationVersion"), alloc_int ((int)properties[i].implementationVersion));
        alloc_field (entry, val_id ("description"), alloc_string (properties[i].description));
        val_array_set_i (result, i, entry);

    }
    return result;

}


static hl_varray* HLCreateVulkanLayerPropertiesArray (const VkLayerProperties* properties, uint32_t count) {

    const int id_name = hl_hash_utf8 ("name");
    const int id_specVersion = hl_hash_utf8 ("specVersion");
    const int id_implementationVersion = hl_hash_utf8 ("implementationVersion");
    const int id_description = hl_hash_utf8 ("description");

    hl_varray* result = (hl_varray*)hl_alloc_array (&hlt_dynobj, count);
    vdynamic** data = hl_aptr (result, vdynamic*);
    for (uint32_t i = 0; i < count; ++i) {

        vdynamic* entry = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_setp (entry, id_name, &hlt_bytes,
            hl_copy_bytes ((const vbyte*)properties[i].layerName, (int)std::strlen (properties[i].layerName) + 1));
        hl_dyn_seti (entry, id_specVersion, &hlt_i32, (int)properties[i].specVersion);
        hl_dyn_seti (entry, id_implementationVersion, &hlt_i32, (int)properties[i].implementationVersion);
        hl_dyn_setp (entry, id_description, &hlt_bytes,
            hl_copy_bytes ((const vbyte*)properties[i].description, (int)std::strlen (properties[i].description) + 1));
        *data++ = entry;

    }
    return result;

}


static std::vector<VkPipelineCache> GetVulkanPipelineCaches (value sourceCaches) {

    std::vector<VkPipelineCache> caches;
    if (val_is_null (sourceCaches)) return caches;

    int length = val_array_size (sourceCaches);
    for (int i = 0; i < length; ++i) {

        value entry = val_array_i (sourceCaches, i);
        if (val_is_null (entry)) continue;

        int high = val_int (val_field (entry, val_id ("high")));
        int low = val_int (val_field (entry, val_id ("low")));
        VkPipelineCache cache = (VkPipelineCache)(uintptr_t)CombineVulkanHandle (high, low);
        if (cache) caches.push_back (cache);

    }

    return caches;

}


static std::vector<VkPipelineCache> GetVulkanPipelineCaches (hl_varray* sourceCaches) {

    std::vector<VkPipelineCache> caches;
    if (!sourceCaches) return caches;

    const int id_high = hl_hash_utf8 ("high");
    const int id_low = hl_hash_utf8 ("low");

    vdynamic** data = hl_aptr (sourceCaches, vdynamic*);
    for (int i = 0; i < sourceCaches->size; ++i) {

        vdynamic* entry = *data++;
        if (!entry) continue;

        int high = hl_dyn_geti (entry, id_high, &hlt_i32);
        int low = hl_dyn_geti (entry, id_low, &hlt_i32);
        VkPipelineCache cache = (VkPipelineCache)(uintptr_t)CombineVulkanHandle (high, low);
        if (cache) caches.push_back (cache);

    }

    return caches;

}
"""

def _merge_batch_helpers(blocks):
    """One definition per helper name, keeping the first text and refusing conflicts.

    Every generated batch carries the *same* EXTRA_HELPERS text (the out-parameter,
    string and float helpers are shared by all of them), so a plain concatenation
    emitted each helper once per batch - six extra definitions, MSVC C2084.
    """
    head = re.compile(r"^[ \t]*(?:static[ \t]+)?[A-Za-z_][\w:<>, \*&]*?[ \t]+(\w+)[ \t]*\([^;{]*\)[ \t]*\{", re.M)
    out, seen = [], {}
    for block in blocks:
        if not block or not block.strip():
            continue
        heads = list(head.finditer(block))
        parts = []
        if not heads:
            continue
        if heads[0].start() > 0:
            parts.append((None, block[:heads[0].start()]))
        for i, h in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(block)
            parts.append((h.group(1), block[h.start():end]))
        pending = ""
        for name, text in parts:
            if name is None:
                pending += text          # a comment belongs to the definition after it
                continue
            text, pending = pending + text, ""
            if name in seen:
                if seen[name] != text:
                    raise SystemExit("conflicting helper definitions for %s" % name)
                continue                 # shared text: one copy is enough
            seen[name] = text
            out.append(text)
    return "".join(out)


HELPERS += _merge_batch_helpers(_BATCH_HELPERS)

HEADER_BODIES = {
    "inst": (["VkPhysicalDevice physicalDevice = (VkPhysicalDevice)(uintptr_t)CombineVulkanHandle (physicalDeviceHigh, physicalDeviceLow);"],
             "Missing Vulkan window, instance, or physical device",
             "!targetWindow || !instance || !physicalDevice"),
    "dev": (["VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);"],
            "Missing Vulkan window, instance, or device",
            "!targetWindow || !instance || !device"),
    "inst_dev": (["VkPhysicalDevice physicalDevice = (VkPhysicalDevice)(uintptr_t)CombineVulkanHandle (physicalDeviceHigh, physicalDeviceLow);",
                  "VkDevice device = (VkDevice)(uintptr_t)CombineVulkanHandle (deviceHigh, deviceLow);"],
                 "Missing Vulkan window, instance, physical device, or device",
                 "!targetWindow || !instance || !physicalDevice || !device"),
    "instance": ([], "Missing Vulkan window or instance", "!targetWindow || !instance"),
    "window": ([], "Missing Lime window for Vulkan", "!targetWindow"),
}

STR_EXPR = {
    "neko": 'layerName.c_str () ? hxs_utf8 (layerName, nullptr) : 0',
    "hl": 'layerName ? (const char*)hl_to_utf8 ((const uchar*)layerName->bytes) : 0',
}

# Byte-buffer dialect (`const void*` parameters, kind="bytes"): the body is shared
# between the neko and HL renders, so every use of a Bytes formal goes through these
# placeholders - `%%BDECL:formal%%` unpacks it (pointer + length), `%%BPDECL:formal%%`
# is the pointer-only variant for struct members whose size member rides the flat
# int list, and `%%BPTR:formal%%` / `%%BLEN:formal%%` are the pointer / length
# expressions (same shape as %%STR%%).
BYTES_EXPR = {
    "neko": {
        # neko: the Bytes class only exists on that side, and a null value must not
        # reach the constructor - guard, then unpack into named locals.
        "decl": (
            "const unsigned char* {v}Ptr_ = 0;\n"
            "unsigned int {v}Len_ = 0;\n"
            "if ({v} != 0 && {v} != val_null) {{\n"
            "\n"
            "    Bytes {v}Bytes_ ({v});\n"
            "    {v}Ptr_ = {v}Bytes_.b;\n"
            "    {v}Len_ = (unsigned int){v}Bytes_.length;\n"
            "\n"
            "}}\n"
        ),
        "ptrdecl": (
            "const unsigned char* {v}Ptr_ = 0;\n"
            "if ({v} != 0 && {v} != val_null) {{\n"
            "\n"
            "    Bytes {v}Bytes_ ({v});\n"
            "    {v}Ptr_ = {v}Bytes_.b;\n"
            "\n"
            "}}\n"
        ),
        "ptr": "{v}Ptr_",
        "len": "{v}Len_",
    },
    "hl": {
        # HL: the formal is already a Bytes*; inline expressions need no locals.
        "decl": "",
        "ptrdecl": "",
        "ptr": "(({v} && {v}->b) ? (const unsigned char*){v}->b : 0)",
        "len": "({v} ? (unsigned int){v}->length : 0)",
    },
}


def expand_bytes_placeholders(body, dialect):
    """Replace %%BDECL/%%BPDECL/%%BPTR/%%BLEN placeholders for every Bytes formal in use."""
    tmpl = BYTES_EXPR[dialect]
    for name in sorted(set(re.findall(r"%%B(?:DECL|PDECL|PTR|LEN):(\w+)%%", body))):
        body = body.replace("%%BDECL:{}%%".format(name), tmpl["decl"].format(v=name))
        body = body.replace("%%BPDECL:{}%%".format(name), tmpl["ptrdecl"].format(v=name))
        body = body.replace("%%BPTR:{}%%".format(name), tmpl["ptr"].format(v=name))
        body = body.replace("%%BLEN:{}%%".format(name), tmpl["len"].format(v=name))
    return body


def indent4(text):
    """Prefix every non-blank line with 4 spaces so T() maps it to one tab."""
    return "\n".join(("    " + ln) if ln.strip() else ln for ln in text.strip("\n").split("\n"))


def wrap(sig, limit=140, cont="\t\t"):
    """Wrap a C++ signature at parameter-list commas so lines stay under `limit`."""
    if len(sig) + 1 <= limit:
        return "\t" + sig
    parts, depth, cur = [], 0, ""
    for ch in sig:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 1:
            parts.append(cur + ",")
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    lines, c = [], "\t" + parts[0]
    for p in parts[1:]:
        if len(c) + 1 + len(p) > limit:
            lines.append(c)
            c = cont + p.lstrip()
        else:
            c += " " + p.lstrip()
    lines.append(c)
    return "\n".join(lines)


def build_header(fn, is_void, null_lit, arr_lit):
    """Emit the shared prologue for a function body.

    IMPORTANT: instance-scope bodies ("inst"/"window") MUST obtain
    vkGetInstanceProcAddr as a local PFN variable. Lime never links libvulkan
    statically, so a bare `vkGetInstanceProcAddr (...)` call resolves to the
    global declaration in vulkan_core.h and fails at link time (LNK2019).
    """
    scope = fn.get("hdr", "inst")
    extra, message, condition = HEADER_BODIES[scope]
    lines = ["Window* targetWindow = (Window*)%%W%%;"]
    if scope != "window":
        lines.append("VkInstance instance = (VkInstance)(uintptr_t)CombineVulkanHandle (instanceHigh, instanceLow);")
    lines += extra
    lines += ["", "if (%s) {" % condition, "", '    lastVKError = "%s";' % message]
    if not is_void:
        lines.append("    return %s;" % (arr_lit if fn["kind"] == "array" else null_lit))
    lines += ["", "}", ""]
    if scope in ("inst", "instance", "window"):
        lines += ["PFN_vkGetInstanceProcAddr vkGetInstanceProcAddr = targetWindow ? (PFN_vkGetInstanceProcAddr)targetWindow->GetVulkanInstanceProcAddr () : 0;",
                  "if (!vkGetInstanceProcAddr) {", "",
                  '    lastVKError = "SDL did not expose vkGetInstanceProcAddr";']
        if not is_void:
            lines.append("    return %s;" % (arr_lit if fn["kind"] == "array" else null_lit))
        lines += ["", "}", ""]
    return "\n".join(lines)


def build_impl(fn):
    """Return the neko + HL_PRIM implementation pair for one function."""
    is_void = fn["cpp_ret"] == "void"
    neko_null = {"value": "alloc_null ()", "bool": "false", "void": ""}[fn["cpp_ret"]]
    hl_null = {"value": "0", "bool": "false", "void": ""}[fn["cpp_ret"]]
    neko_arr, hl_arr = "alloc_array (0)", "0"

    neko_sig = "%s lime_vk_%s (value window%s) {" % (
        fn["cpp_ret"], fn["name"], (", " + fn["neko_params_decl"]) if fn["neko_params_decl"] else "")
    hl_sig = "HL_PRIM %s HL_NAME(hl_vk_%s) (HL_CFFIPointer* window%s) {" % (
        fn["hl_ret"], fn["name"], (", " + fn["hl_params_decl"]) if fn["hl_params_decl"] else "")

    def render(sig, window_expr, null_lit, arr_lit, hint, dialect):
        body = build_header(fn, is_void, null_lit, arr_lit).rstrip("\n") + "\n\n" + fn["body"].lstrip("\n")
        body = body.replace("%%W%%", window_expr)
        body = body.replace("%%N%%", null_lit)
        body = body.replace("%%A%%", arr_lit)
        body = body.replace("%%H%%", hint)
        body = body.replace("%%STR%%", STR_EXPR[dialect])
        body = expand_bytes_placeholders(body, dialect)
        inner = indent4(body)
        if is_void:
            inner += "\n\n    return;\n"
        return wrap(sig) + "\n" + T(inner) + "\n\n\t}\n"

    neko = render(neko_sig, "val_data (window)", neko_null, neko_arr, "", "neko")
    hl = render(hl_sig, "window->ptr", hl_null, hl_arr, "HL", "hl")
    return neko + "\n\n" + hl


def build_stub(fn):
    neko_ret = fn["cpp_ret"]
    hl_ret = fn["hl_ret"]
    null_helper = {"value": "LimeVulkanUnavailableValue ()", "bool": "LimeVulkanUnavailableBool ()", "void": None}[neko_ret]
    hl_helper = {"value": "HLLimeVulkanUnavailableValue ()", "bool": "LimeVulkanUnavailableBool ()",
                 "void": None}[neko_ret]
    if fn["kind"] == "array":
        hl_helper = "HLLimeVulkanUnavailableArray ()"

    neko_sig = "%s lime_vk_%s (value window%s) {" % (
        neko_ret, fn["name"], (", " + fn["neko_params_decl"]) if fn["neko_params_decl"] else "")
    hl_sig = "HL_PRIM %s HL_NAME(hl_vk_%s) (HL_CFFIPointer* window%s) {" % (
        hl_ret, fn["name"], (", " + fn["hl_params_decl"]) if fn["hl_params_decl"] else "")

    def body(sig, helper):
        if helper is None:
            return wrap(sig) + "\n\n\t\tLimeVulkanUnavailableVoid ();\n\n\t}\n"
        return wrap(sig) + "\n\n\t\treturn %s;\n\n\t}\n" % helper

    return body(neko_sig, null_helper) + "\n\n" + body(hl_sig, hl_helper)



def main():
    impl = ["", "", "// ---------------------------------------------------------------------------",
            "// Vulkan 1.0 core completion batch (see docs/vulkan-progress.md)", "// ---------------------------------------------------------------------------",
            "", T(HELPERS).replace("\t", "\t"), ""]
    stubs = ["", "", "\tstatic inline hl_varray* HLLimeVulkanUnavailableArray () {", "",
             '\t\tlastVKError = "Lime was built without lime-vulkan support";', "\t\treturn 0;", "", "\t}", ""]
    primes, hlprims, decls, callables, loads, natives = [], [], [], [], [], []

    for fn in FUNCS:
        impl.append(build_impl(fn))
        stubs.append(build_stub(fn))
        primes.append("\t%s (lime_vk_%s);" % (fn["prime"], fn["name"]))
        hlprims.append("\tDEFINE_HL_PRIM (%s, hl_vk_%s, %s);" % (fn["hl_reg_ret"], fn["name"], fn["hl_reg_args"]))
        decls.append("\t@:cffi private static function lime_vk_%s(handle:Dynamic%s):%s;\n" % (
            fn["name"], (", " + fn["hx_decl_params_flat"]) if fn["hx_decl_params_flat"] else "", fn["hx_ret"]))
        callables.append(
            '\tprivate static var lime_vk_%s = new cpp.Callable<%s>(cpp.Prime._loadPrime("lime",\n\t\t"lime_vk_%s", "%s", false));\n'
            % (fn["name"], fn["callable"], fn["name"], fn["sig"]))
        loads.append('\tprivate static var lime_vk_%s = CFFI.load("lime", "lime_vk_%s", %d);\n' % (
            fn["name"], fn["name"], fn["argc"]))
        native_ret = fn["hx_native_ret"]
        brace = " {}" if native_ret == "Void" else "\n\t{\n\t\treturn %s;\n\t}" % (
            "null" if native_ret in ("Dynamic", "hl.NativeArray<Dynamic>")  else "false")
        natives.append('\t@:hlNative("lime", "hl_vk_%s") private static function lime_vk_%s(handle:CFFIPointer%s):%s%s\n' % (
            fn["name"], fn["name"], (", " + fn["hl_native_params"]) if fn["hl_native_params"] else "", native_ret, brace))

    files = {
        "cpp_impl.txt": "\n".join(impl),
        "cpp_stub.txt": "\n".join(stubs),
        "cpp_prime.txt": "\n".join(primes) + "\n",
        "cpp_hlprim.txt": "\n".join(hlprims) + "\n",
        "hx_decl.txt": "\n".join(decls),
        "hx_callable.txt": "\n".join(callables),
        "hx_load.txt": "\n".join(loads),
        "hx_hlnative.txt": "\n".join(natives) + "\n",
    }
    for k, v in files.items():
        with open(os.path.join(OUT, k), "w", encoding="utf-8", newline="\n") as f:
            f.write(v)
        print("wrote %-20s %6d bytes, %4d lines" % (k, len(v), v.count("\n") + 1))

    print("\n%d functions" % len(FUNCS))
    for fn in FUNCS:
        print("  %-52s sig=%-12s %s" % (fn["name"], fn["sig"], fn["prime"]))


if __name__ == "__main__":
    main()
