#!/usr/bin/env python3
"""Batch 7 — 表面查询层（VK_KHR_surface / VK_KHR_swapchain 的查询侧）。

`lime_vk_get_physical_devices` 内部已经查了 surface capabilities / formats /
present modes，但**只用了 supportsPresent 就把结果丢了**，Haxe 侧完全拿不到。
这导致 `VKDevice.createSwapchain()` 的调用者无法：

- 知道 currentExtent（窗口实际的交换链尺寸）
- 选择非 FIFO 的 present mode（2D 想要低延迟就得看 MAILBOX/IMMEDIATE 是否支持）
- 请求特定 surface format（SRGB 还是 UNORM）

所以本批把这三种查询暴露出来。

注意：这三条属于 **KHR 扩展**（`vkGetPhysicalDeviceSurface*KHR`），不在
`VK_VERSION_1_x` 特性块内，因此不体现在 `vk_gap.py` 的 core 覆盖率里。
"""


EXTRA_HELPERS = r"""

static value CreateVulkanSurfaceCapabilitiesValue (const VkSurfaceCapabilitiesKHR& capabilities) {

    value result = alloc_empty_object ();
    alloc_field (result, val_id ("minImageCount"), alloc_int ((int)capabilities.minImageCount));
    alloc_field (result, val_id ("maxImageCount"), alloc_int ((int)capabilities.maxImageCount));
    alloc_field (result, val_id ("currentExtent"), CreateVulkanExtent2DValue (capabilities.currentExtent));
    alloc_field (result, val_id ("minImageExtent"), CreateVulkanExtent2DValue (capabilities.minImageExtent));
    alloc_field (result, val_id ("maxImageExtent"), CreateVulkanExtent2DValue (capabilities.maxImageExtent));
    alloc_field (result, val_id ("maxImageArrayLayers"), alloc_int ((int)capabilities.maxImageArrayLayers));
    alloc_field (result, val_id ("supportedTransforms"), alloc_int ((int)capabilities.supportedTransforms));
    alloc_field (result, val_id ("currentTransform"), alloc_int ((int)capabilities.currentTransform));
    alloc_field (result, val_id ("supportedCompositeAlpha"), alloc_int ((int)capabilities.supportedCompositeAlpha));
    alloc_field (result, val_id ("supportedUsageFlags"), alloc_int ((int)capabilities.supportedUsageFlags));
    return result;

}


static vdynamic* HLCreateVulkanSurfaceCapabilitiesValue (const VkSurfaceCapabilitiesKHR& capabilities) {

    vdynamic* result = (vdynamic*)hl_alloc_dynobj ();
    hl_dyn_seti (result, hl_hash_utf8 ("minImageCount"), &hlt_i32, (int)capabilities.minImageCount);
    hl_dyn_seti (result, hl_hash_utf8 ("maxImageCount"), &hlt_i32, (int)capabilities.maxImageCount);
    hl_dyn_setp (result, hl_hash_utf8 ("currentExtent"), &hlt_dynobj, HLCreateVulkanExtent2DValue (capabilities.currentExtent));
    hl_dyn_setp (result, hl_hash_utf8 ("minImageExtent"), &hlt_dynobj, HLCreateVulkanExtent2DValue (capabilities.minImageExtent));
    hl_dyn_setp (result, hl_hash_utf8 ("maxImageExtent"), &hlt_dynobj, HLCreateVulkanExtent2DValue (capabilities.maxImageExtent));
    hl_dyn_seti (result, hl_hash_utf8 ("maxImageArrayLayers"), &hlt_i32, (int)capabilities.maxImageArrayLayers);
    hl_dyn_seti (result, hl_hash_utf8 ("supportedTransforms"), &hlt_i32, (int)capabilities.supportedTransforms);
    hl_dyn_seti (result, hl_hash_utf8 ("currentTransform"), &hlt_i32, (int)capabilities.currentTransform);
    hl_dyn_seti (result, hl_hash_utf8 ("supportedCompositeAlpha"), &hlt_i32, (int)capabilities.supportedCompositeAlpha);
    hl_dyn_seti (result, hl_hash_utf8 ("supportedUsageFlags"), &hlt_i32, (int)capabilities.supportedUsageFlags);
    return result;

}


static value CreateVulkanSurfaceFormatsArray (const VkSurfaceFormatKHR* formats, uint32_t count) {

    value result = alloc_array (count);
    for (uint32_t i = 0; i < count; ++i) {

        value entry = alloc_empty_object ();
        alloc_field (entry, val_id ("format"), alloc_int ((int)formats[i].format));
        alloc_field (entry, val_id ("colorSpace"), alloc_int ((int)formats[i].colorSpace));
        val_array_set_i (result, i, entry);

    }
    return result;

}


static hl_varray* HLCreateVulkanSurfaceFormatsArray (const VkSurfaceFormatKHR* formats, uint32_t count) {

    hl_varray* result = (hl_varray*)hl_alloc_array (&hlt_dynobj, count);
    vdynamic** data = hl_aptr (result, vdynamic*);
    for (uint32_t i = 0; i < count; ++i) {

        vdynamic* entry = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_seti (entry, hl_hash_utf8 ("format"), &hlt_i32, (int)formats[i].format);
        hl_dyn_seti (entry, hl_hash_utf8 ("colorSpace"), &hlt_i32, (int)formats[i].colorSpace);
        *data++ = entry;

    }
    return result;

}
"""


SURFACE_PARAMS = [("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
                  ("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow"),
                  ("int", "surfaceHigh", "surfaceHigh"), ("int", "surfaceLow", "surfaceLow")]

SURFACE_PROLOGUE = """VkSurfaceKHR surface = UInt64ToVulkanSurface (CombineVulkanHandle (surfaceHigh, surfaceLow));
if (!surface) {

    lastVKError = "Missing Vulkan surface";
    return %%N%%;

}

"""


FUNCS = [
    dict(
        name="get_physical_device_surface_capabilities",
        kind="obj",
        hdr="inst",
        params=SURFACE_PARAMS,
        body=SURFACE_PROLOGUE + """
PFN_vkGetPhysicalDeviceSurfaceCapabilitiesKHR vkGetPhysicalDeviceSurfaceCapabilitiesKHR =
    (PFN_vkGetPhysicalDeviceSurfaceCapabilitiesKHR)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceSurfaceCapabilitiesKHR");
if (!vkGetPhysicalDeviceSurfaceCapabilitiesKHR) {

    lastVKError = "vkGetPhysicalDeviceSurfaceCapabilitiesKHR is unavailable";
    return %%N%%;

}

VkSurfaceCapabilitiesKHR capabilities;
memset (&capabilities, 0, sizeof (capabilities));
VkResult result = vkGetPhysicalDeviceSurfaceCapabilitiesKHR (physicalDevice, surface, &capabilities);
if (result != VK_SUCCESS) {

    lastVKError = "vkGetPhysicalDeviceSurfaceCapabilitiesKHR failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanSurfaceCapabilitiesValue (capabilities);
""",
    ),
    dict(
        name="get_physical_device_surface_formats",
        kind="array",
        hdr="inst",
        params=SURFACE_PARAMS,
        body=SURFACE_PROLOGUE.replace("%%N%%", "%%A%%") + """
PFN_vkGetPhysicalDeviceSurfaceFormatsKHR vkGetPhysicalDeviceSurfaceFormatsKHR =
    (PFN_vkGetPhysicalDeviceSurfaceFormatsKHR)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceSurfaceFormatsKHR");
if (!vkGetPhysicalDeviceSurfaceFormatsKHR) {

    lastVKError = "vkGetPhysicalDeviceSurfaceFormatsKHR is unavailable";
    return %%A%%;

}

uint32_t formatCount = 0;
VkResult result = vkGetPhysicalDeviceSurfaceFormatsKHR (physicalDevice, surface, &formatCount, 0);
if (result != VK_SUCCESS && result != VK_INCOMPLETE) {

    lastVKError = "vkGetPhysicalDeviceSurfaceFormatsKHR failed";
    return %%A%%;

}

std::vector<VkSurfaceFormatKHR> formats (formatCount);
if (formatCount > 0) {

    uint32_t written = formatCount;
    vkGetPhysicalDeviceSurfaceFormatsKHR (physicalDevice, surface, &written, formats.data ());
    formatCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanSurfaceFormatsArray (formats.empty () ? 0 : formats.data (), formatCount);
""",
    ),
    dict(
        name="get_physical_device_surface_present_modes",
        kind="array",
        hdr="inst",
        params=SURFACE_PARAMS,
        body=SURFACE_PROLOGUE.replace("%%N%%", "%%A%%") + """
PFN_vkGetPhysicalDeviceSurfacePresentModesKHR vkGetPhysicalDeviceSurfacePresentModesKHR =
    (PFN_vkGetPhysicalDeviceSurfacePresentModesKHR)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceSurfacePresentModesKHR");
if (!vkGetPhysicalDeviceSurfacePresentModesKHR) {

    lastVKError = "vkGetPhysicalDeviceSurfacePresentModesKHR is unavailable";
    return %%A%%;

}

uint32_t modeCount = 0;
VkResult result = vkGetPhysicalDeviceSurfacePresentModesKHR (physicalDevice, surface, &modeCount, 0);
if (result != VK_SUCCESS && result != VK_INCOMPLETE) {

    lastVKError = "vkGetPhysicalDeviceSurfacePresentModesKHR failed";
    return %%A%%;

}

std::vector<VkPresentModeKHR> presentModes (modeCount);
if (modeCount > 0) {

    uint32_t written = modeCount;
    vkGetPhysicalDeviceSurfacePresentModesKHR (physicalDevice, surface, &written, presentModes.data ());
    modeCount = written;

}

std::vector<int> packedResult;
packedResult.reserve (modeCount);
for (uint32_t i = 0; i < modeCount; ++i) {

    packedResult.push_back ((int)presentModes[i]);

}

lastVKError.clear ();
return %%H%%CreateVulkanIntArray (packedResult.empty () ? 0 : packedResult.data (), (int)packedResult.size ());
""",
    ),
]
