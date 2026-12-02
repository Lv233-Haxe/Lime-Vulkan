#!/usr/bin/env python3
"""Batch 16 — Vulkan 1.3 收尾最后一批：Synchronization2 剩余 4 条 + Maintenance4 三条。

| 命令 | 依赖 |
|---|---|
| `vkQueueSubmit2` | `synchronization2` (50) |
| `vkCmdSetEvent2` | `synchronization2` |
| `vkCmdResetEvent2` | `synchronization2` |
| `vkCmdWaitEvents2` | `synchronization2` |
| `vkGetDeviceBufferMemoryRequirements` | `maintenance4` (55) |
| `vkGetDeviceImageMemoryRequirements` | `maintenance4` |
| `vkGetDeviceImageSparseMemoryRequirements` | `maintenance4` |

**签名核对**（`C:\\VulkanSDK\\1.4.357.0\\Include\\vulkan\\vulkan_core.h`）：

    vkQueueSubmit2 (VkQueue, uint32_t submitCount, const VkSubmitInfo2*, VkFence)
    vkCmdSetEvent2 (VkCommandBuffer, VkEvent, const VkDependencyInfo*)
    vkCmdResetEvent2 (VkCommandBuffer, VkEvent, VkPipelineStageFlags2 stageMask)
    vkCmdWaitEvents2 (VkCommandBuffer, uint32_t eventCount, const VkEvent*, const VkDependencyInfo*)
    vkGetDeviceBufferMemoryRequirements (VkDevice, const VkDeviceBufferMemoryRequirements*, VkMemoryRequirements2*)
    vkGetDeviceImageMemoryRequirements (VkDevice, const VkDeviceImageMemoryRequirements*, VkMemoryRequirements2*)
    vkGetDeviceImageSparseMemoryRequirements (VkDevice, const VkDeviceImageMemoryRequirements*, uint32_t*,
                                              VkSparseImageMemoryRequirements2*)

sType（头文件核对）：

    MEMORY_BARRIER_2                         = 1000314000
    BUFFER_MEMORY_BARRIER_2                  = 1000314001
    IMAGE_MEMORY_BARRIER_2                   = 1000314002
    DEPENDENCY_INFO                          = 1000314003
    SUBMIT_INFO_2                            = 1000314004
    SEMAPHORE_SUBMIT_INFO                    = 1000314005
    COMMAND_BUFFER_SUBMIT_INFO               = 1000314006
    DEVICE_BUFFER_MEMORY_REQUIREMENTS        = 1000413002
    DEVICE_IMAGE_MEMORY_REQUIREMENTS         = 1000413003
    MEMORY_REQUIREMENTS_2                    = 1000146003
    SPARSE_IMAGE_MEMORY_REQUIREMENTS_2       = 1000146004

**`VkDependencyInfo` 扁平编码**（`BuildVulkanDependencyInfo` 解析，见 EXTRA_HELPERS）：

    header 4 ints: dependencyFlags, memoryBarrierCount, bufferBarrierCount, imageBarrierCount
    VkMemoryBarrier2       (8)  = srcStageH,L srcAccessH,L dstStageH,L dstAccessH,L
    VkBufferMemoryBarrier2 (16) = 8 + srcQueue, dstQueue, bufferH, bufferL, offsetH, offsetL, sizeH, sizeL
    VkImageMemoryBarrier2  (19) = 8 + oldLayout, newLayout, srcQueue, dstQueue, imageH, imageL,
                                  aspect, baseMipLevel, levelCount, baseArrayLayer, layerCount

字段顺序严格按头文件（注意 `VkMemoryBarrier2` 是 stage/access **交替**，不是两组分开写）。
"""

INST_PARAMS = [("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow")]
DEV_PARAMS = [("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow")]
CMD_PARAMS = [("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow")]
EVENT_PARAMS = [("int", "eventHigh", "eventHigh"), ("int", "eventLow", "eventLow")]


def get_proc(pfn):
    """PFN lookup shared by every device-scope body (str.replace, never %-formatting)."""
    return ("PFN_@P@ @P@ =\n"
            '    (PFN_@P@)GetManagedVulkanDeviceProc (targetWindow, instance, device, "@P@");'
            ).replace("@P@", pfn)


FUNCS = [
    # ------------------------------------------------------------------ 1) queue submit 2
    dict(
        name="queue_submit_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS
            + [("int", "queueHigh", "queueHigh"), ("int", "queueLow", "queueLow"), ("int", "flags", "flags")]
            + [("value", "waitSemaphores", "waitSemaphores"), ("value", "commandBuffers", "commandBuffers"),
               ("value", "signalSemaphores", "signalSemaphores")]
            + [("int", "fenceHigh", "fenceHigh"), ("int", "fenceLow", "fenceLow")],
        body="""
@PROC@
VkQueue queue = (VkQueue)(uintptr_t)CombineVulkanHandle (queueHigh, queueLow);
if (!vkQueueSubmit2 || !queue) return false;

// VkSemaphoreSubmitInfo: 7 ints = semaphoreH, semaphoreL, valueH, valueL, stageH, stageL, deviceIndex
std::vector<int> packedWait = Get%%H%%VulkanIntVector (waitSemaphores);
std::vector<int> packedCommands = Get%%H%%VulkanIntVector (commandBuffers);
std::vector<int> packedSignal = Get%%H%%VulkanIntVector (signalSemaphores);

uint32_t waitCount = (uint32_t)(packedWait.size () / 7);
uint32_t commandCount = (uint32_t)(packedCommands.size () / 3);
uint32_t signalCount = (uint32_t)(packedSignal.size () / 7);

std::vector<VkSemaphoreSubmitInfo> waitInfos (waitCount);
for (uint32_t i = 0; i < waitCount; ++i) {

    int index = (int)(i * 7);
    memset (&waitInfos[i], 0, sizeof (VkSemaphoreSubmitInfo));
    waitInfos[i].sType = VK_STRUCTURE_TYPE_SEMAPHORE_SUBMIT_INFO;
    waitInfos[i].semaphore = (VkSemaphore)(uintptr_t)CombineVulkanHandle (packedWait[index], packedWait[index + 1]);
    waitInfos[i].value = CombineVulkanHandle (packedWait[index + 2], packedWait[index + 3]);
    waitInfos[i].stageMask = (VkPipelineStageFlags2)CombineVulkanHandle (packedWait[index + 4], packedWait[index + 5]);
    waitInfos[i].deviceIndex = (uint32_t)packedWait[index + 6];

}

// VkCommandBufferSubmitInfo: 3 ints = commandBufferH, commandBufferL, deviceMask
std::vector<VkCommandBufferSubmitInfo> commandInfos (commandCount);
for (uint32_t i = 0; i < commandCount; ++i) {

    int index = (int)(i * 3);
    memset (&commandInfos[i], 0, sizeof (VkCommandBufferSubmitInfo));
    commandInfos[i].sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_SUBMIT_INFO;
    commandInfos[i].commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (packedCommands[index], packedCommands[index + 1]);
    commandInfos[i].deviceMask = (uint32_t)packedCommands[index + 2];

}

std::vector<VkSemaphoreSubmitInfo> signalInfos (signalCount);
for (uint32_t i = 0; i < signalCount; ++i) {

    int index = (int)(i * 7);
    memset (&signalInfos[i], 0, sizeof (VkSemaphoreSubmitInfo));
    signalInfos[i].sType = VK_STRUCTURE_TYPE_SEMAPHORE_SUBMIT_INFO;
    signalInfos[i].semaphore = (VkSemaphore)(uintptr_t)CombineVulkanHandle (packedSignal[index], packedSignal[index + 1]);
    signalInfos[i].value = CombineVulkanHandle (packedSignal[index + 2], packedSignal[index + 3]);
    signalInfos[i].stageMask = (VkPipelineStageFlags2)CombineVulkanHandle (packedSignal[index + 4], packedSignal[index + 5]);
    signalInfos[i].deviceIndex = (uint32_t)packedSignal[index + 6];

}

VkSubmitInfo2 submitInfo;
memset (&submitInfo, 0, sizeof (submitInfo));
submitInfo.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO_2;
submitInfo.flags = (VkSubmitFlags)flags;
submitInfo.waitSemaphoreInfoCount = waitCount;
submitInfo.pWaitSemaphoreInfos = waitCount > 0 ? waitInfos.data () : 0;
submitInfo.commandBufferInfoCount = commandCount;
submitInfo.pCommandBufferInfos = commandCount > 0 ? commandInfos.data () : 0;
submitInfo.signalSemaphoreInfoCount = signalCount;
submitInfo.pSignalSemaphoreInfos = signalCount > 0 ? signalInfos.data () : 0;

VkFence fence = (VkFence)(uintptr_t)CombineVulkanHandle (fenceHigh, fenceLow);
VkResult result = vkQueueSubmit2 (queue, 1, &submitInfo, fence);
if (result != VK_SUCCESS) {

    lastVKError = "vkQueueSubmit2 failed";
    return false;

}

lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkQueueSubmit2")),
    ),

    # ------------------------------------------------------------------ 2) set event 2 (DependencyInfo)
    dict(
        name="cmd_set_event_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS + EVENT_PARAMS + [("value", "dependency", "dependency")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
VkEvent event = (VkEvent)(uintptr_t)CombineVulkanHandle (eventHigh, eventLow);
if (!vkCmdSetEvent2 || !commandBuffer || !event) return false;

VulkanDependencyStorage storage;
std::vector<int> packed = Get%%H%%VulkanIntVector (dependency);
if (!BuildVulkanDependencyInfo (packed, storage)) return false;

vkCmdSetEvent2 (commandBuffer, event, &storage.info);
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdSetEvent2")),
    ),

    # ------------------------------------------------------------------ 3) reset event 2
    dict(
        name="cmd_reset_event_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS + EVENT_PARAMS
            + [("int", "stageHigh", "stageHigh"), ("int", "stageLow", "stageLow")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
VkEvent event = (VkEvent)(uintptr_t)CombineVulkanHandle (eventHigh, eventLow);
if (!vkCmdResetEvent2 || !commandBuffer || !event) return false;

// VkPipelineStageFlags2 is 64-bit; the Int-based FFI can only carry the low half
// for everything except this high/low pair, which keeps the full range.
vkCmdResetEvent2 (commandBuffer, event, (VkPipelineStageFlags2)CombineVulkanHandle (stageHigh, stageLow));
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdResetEvent2")),
    ),

    # ------------------------------------------------------------------ 4) wait events 2 (DependencyInfo)
    dict(
        name="cmd_wait_events_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS
            + [("value", "events", "events"), ("value", "dependency", "dependency")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 2 ints per VkEvent: high, low
std::vector<int> packedEvents = Get%%H%%VulkanIntVector (events);
if (!vkCmdWaitEvents2 || !commandBuffer || packedEvents.size () < 2) return false;

uint32_t eventCount = (uint32_t)(packedEvents.size () / 2);
std::vector<VkEvent> eventData (eventCount);
for (uint32_t i = 0; i < eventCount; ++i) {

    eventData[i] = (VkEvent)(uintptr_t)CombineVulkanHandle (packedEvents[(int)(i * 2)], packedEvents[(int)(i * 2) + 1]);

}

VulkanDependencyStorage storage;
std::vector<int> packedDependency = Get%%H%%VulkanIntVector (dependency);
if (!BuildVulkanDependencyInfo (packedDependency, storage)) return false;

vkCmdWaitEvents2 (commandBuffer, eventCount, eventData.data (), &storage.info);
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdWaitEvents2")),
    ),

    # ------------------------------------------------------------------ 5) maintenance4: buffer
    dict(
        name="get_device_buffer_memory_requirements",
        kind="obj",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + [("value", "createInfo", "createInfo")],
        body="""
@PROC@
// flat createInfo: sizeHigh, sizeLow, usage, flags  (same shape as create_buffer)
std::vector<int> packed = Get%%H%%VulkanIntVector (createInfo);
if (!vkGetDeviceBufferMemoryRequirements || !device || packed.size () < 4) {

    lastVKError = "vkGetDeviceBufferMemoryRequirements unavailable or bad createInfo";
    return %%N%%;

}

VkBufferCreateInfo bufferInfo;
memset (&bufferInfo, 0, sizeof (bufferInfo));
bufferInfo.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO;
bufferInfo.flags = (VkBufferCreateFlags)packed[3];
bufferInfo.size = (VkDeviceSize)CombineVulkanHandle (packed[0], packed[1]);
bufferInfo.usage = (VkBufferUsageFlags)packed[2];
bufferInfo.sharingMode = VK_SHARING_MODE_EXCLUSIVE;

VkDeviceBufferMemoryRequirements requirementsInfo;
memset (&requirementsInfo, 0, sizeof (requirementsInfo));
requirementsInfo.sType = VK_STRUCTURE_TYPE_DEVICE_BUFFER_MEMORY_REQUIREMENTS;
requirementsInfo.pCreateInfo = &bufferInfo;

VkMemoryRequirements2 requirements;
memset (&requirements, 0, sizeof (requirements));
requirements.sType = VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2;

vkGetDeviceBufferMemoryRequirements (device, &requirementsInfo, &requirements);

VkMemoryDedicatedRequirements dedicated;
memset (&dedicated, 0, sizeof (dedicated));
lastVKError.clear ();
return %%H%%CreateVulkanMemoryRequirements2Value (requirements, dedicated);
""".replace("@PROC@", get_proc("vkGetDeviceBufferMemoryRequirements")),
    ),

    # ------------------------------------------------------------------ 6) maintenance4: image
    dict(
        name="get_device_image_memory_requirements",
        kind="obj",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + [("value", "createInfo", "createInfo")],
        body="""
@PROC@
// flat createInfo mirrors lime_vk_create_image_ex:
//   width, height, depth, mipLevels, arrayLayers, format, imageType, tiling, usage, samples,
//   createFlags [, planeAspect]
std::vector<int> packed = Get%%H%%VulkanIntVector (createInfo);
if (!vkGetDeviceImageMemoryRequirements || !device || packed.size () < 11) {

    lastVKError = "vkGetDeviceImageMemoryRequirements unavailable or bad createInfo";
    return %%N%%;

}

VkImageCreateInfo imageInfo;
memset (&imageInfo, 0, sizeof (imageInfo));
imageInfo.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO;
imageInfo.imageType = (VkImageType)packed[6];
imageInfo.format = (VkFormat)packed[5];
imageInfo.extent.width = (uint32_t)packed[0];
imageInfo.extent.height = (uint32_t)packed[1];
imageInfo.extent.depth = (uint32_t)packed[2];
imageInfo.mipLevels = (uint32_t)packed[3];
imageInfo.arrayLayers = (uint32_t)packed[4];
imageInfo.samples = (VkSampleCountFlagBits)packed[9];
imageInfo.tiling = (VkImageTiling)packed[7];
imageInfo.usage = (VkImageUsageFlags)packed[8];
imageInfo.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
imageInfo.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
imageInfo.flags = (VkImageCreateFlags)packed[10];

VkDeviceImageMemoryRequirements requirementsInfo;
memset (&requirementsInfo, 0, sizeof (requirementsInfo));
requirementsInfo.sType = VK_STRUCTURE_TYPE_DEVICE_IMAGE_MEMORY_REQUIREMENTS;
requirementsInfo.pCreateInfo = &imageInfo;
requirementsInfo.planeAspect = packed.size () > 11 ? (VkImageAspectFlagBits)packed[11] : VK_IMAGE_ASPECT_NONE;

VkMemoryRequirements2 requirements;
memset (&requirements, 0, sizeof (requirements));
requirements.sType = VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2;

vkGetDeviceImageMemoryRequirements (device, &requirementsInfo, &requirements);

VkMemoryDedicatedRequirements dedicated;
memset (&dedicated, 0, sizeof (dedicated));
lastVKError.clear ();
return %%H%%CreateVulkanMemoryRequirements2Value (requirements, dedicated);
""".replace("@PROC@", get_proc("vkGetDeviceImageMemoryRequirements")),
    ),

    # ------------------------------------------------------------------ 7) maintenance4: sparse image
    dict(
        name="get_device_image_sparse_memory_requirements",
        kind="array",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + [("value", "createInfo", "createInfo")],
        body="""
@PROC@
// same flat createInfo layout as get_device_image_memory_requirements
std::vector<int> packed = Get%%H%%VulkanIntVector (createInfo);
if (!vkGetDeviceImageSparseMemoryRequirements || !device || packed.size () < 11) {

    lastVKError = "vkGetDeviceImageSparseMemoryRequirements unavailable or bad createInfo";
    return %%A%%;

}

VkImageCreateInfo imageInfo;
memset (&imageInfo, 0, sizeof (imageInfo));
imageInfo.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO;
imageInfo.imageType = (VkImageType)packed[6];
imageInfo.format = (VkFormat)packed[5];
imageInfo.extent.width = (uint32_t)packed[0];
imageInfo.extent.height = (uint32_t)packed[1];
imageInfo.extent.depth = (uint32_t)packed[2];
imageInfo.mipLevels = (uint32_t)packed[3];
imageInfo.arrayLayers = (uint32_t)packed[4];
imageInfo.samples = (VkSampleCountFlagBits)packed[9];
imageInfo.tiling = (VkImageTiling)packed[7];
imageInfo.usage = (VkImageUsageFlags)packed[8];
imageInfo.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
imageInfo.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
imageInfo.flags = (VkImageCreateFlags)packed[10];

VkDeviceImageMemoryRequirements requirementsInfo;
memset (&requirementsInfo, 0, sizeof (requirementsInfo));
requirementsInfo.sType = VK_STRUCTURE_TYPE_DEVICE_IMAGE_MEMORY_REQUIREMENTS;
requirementsInfo.pCreateInfo = &imageInfo;
requirementsInfo.planeAspect = packed.size () > 11 ? (VkImageAspectFlagBits)packed[11] : VK_IMAGE_ASPECT_NONE;

// vkGetDeviceImageSparseMemoryRequirements returns void: the count query is the
// first call with a NULL array, and 0 is the normal "not sparse" answer.
uint32_t requirementCount = 0;
vkGetDeviceImageSparseMemoryRequirements (device, &requirementsInfo, &requirementCount, 0);

std::vector<VkSparseImageMemoryRequirements2> requirements (requirementCount);
for (uint32_t i = 0; i < requirementCount; ++i) {

    memset (&requirements[i], 0, sizeof (VkSparseImageMemoryRequirements2));
    requirements[i].sType = VK_STRUCTURE_TYPE_SPARSE_IMAGE_MEMORY_REQUIREMENTS_2;

}

if (requirementCount > 0) {

    uint32_t written = requirementCount;
    vkGetDeviceImageSparseMemoryRequirements (device, &requirementsInfo, &written, requirements.data ());
    requirementCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanSparseMemoryRequirements2Array (requirements.data (), requirementCount);
""".replace("@PROC@", get_proc("vkGetDeviceImageSparseMemoryRequirements")),
    ),
]


EXTRA_HELPERS = r"""
// ---------------------------------------------------------------------------
// batch 16 helpers: VkDependencyInfo decoder + VkSparseImageMemoryRequirements2 array
// ---------------------------------------------------------------------------
//
// Flat layout produced by the Haxe side (identical for neko and HL, so this
// decoder is shared and lives outside the runtime-specific sections):
//
//   header 4 ints: dependencyFlags, memoryBarrierCount, bufferBarrierCount, imageBarrierCount
//   VkMemoryBarrier2       (8)  = srcStageH,L srcAccessH,L dstStageH,L dstAccessH,L
//   VkBufferMemoryBarrier2 (16) = the 8 above + srcQueue, dstQueue, bufferH, bufferL,
//                                 offsetH, offsetL, sizeH, sizeL
//   VkImageMemoryBarrier2  (19) = the 8 above + oldLayout, newLayout, srcQueue, dstQueue,
//                                 imageH, imageL, aspect, baseMipLevel, levelCount,
//                                 baseArrayLayer, layerCount
//
// The barrier vectors must outlive the call, so they travel together with the
// VkDependencyInfo in one storage object that the caller keeps on the stack.

struct VulkanDependencyStorage {

    VkDependencyInfo info;
    std::vector<VkMemoryBarrier2> memoryBarriers;
    std::vector<VkBufferMemoryBarrier2> bufferBarriers;
    std::vector<VkImageMemoryBarrier2> imageBarriers;

};


static bool BuildVulkanDependencyInfo (const std::vector<int>& packed, VulkanDependencyStorage& storage) {

    memset (&storage.info, 0, sizeof (storage.info));
    storage.info.sType = VK_STRUCTURE_TYPE_DEPENDENCY_INFO;

    if (packed.size () < 4) {

        lastVKError = "DependencyInfo header is incomplete";
        return false;

    }

    uint32_t memoryCount = (uint32_t)packed[1];
    uint32_t bufferCount = (uint32_t)packed[2];
    uint32_t imageCount = (uint32_t)packed[3];
    size_t expected = 4 + (size_t)memoryCount * 8 + (size_t)bufferCount * 16 + (size_t)imageCount * 19;

    if (packed.size () < expected) {

        lastVKError = "DependencyInfo payload is shorter than its counts claim";
        return false;

    }

    storage.info.dependencyFlags = (VkDependencyFlags)packed[0];
    size_t index = 4;

    storage.memoryBarriers.resize (memoryCount);
    for (uint32_t i = 0; i < memoryCount; ++i) {

        VkMemoryBarrier2& barrier = storage.memoryBarriers[i];
        memset (&barrier, 0, sizeof (barrier));
        barrier.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER_2;
        barrier.srcStageMask = (VkPipelineStageFlags2)CombineVulkanHandle (packed[index + 0], packed[index + 1]);
        barrier.srcAccessMask = (VkAccessFlags2)CombineVulkanHandle (packed[index + 2], packed[index + 3]);
        barrier.dstStageMask = (VkPipelineStageFlags2)CombineVulkanHandle (packed[index + 4], packed[index + 5]);
        barrier.dstAccessMask = (VkAccessFlags2)CombineVulkanHandle (packed[index + 6], packed[index + 7]);
        index += 8;

    }

    storage.bufferBarriers.resize (bufferCount);
    for (uint32_t i = 0; i < bufferCount; ++i) {

        VkBufferMemoryBarrier2& barrier = storage.bufferBarriers[i];
        memset (&barrier, 0, sizeof (barrier));
        barrier.sType = VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER_2;
        barrier.srcStageMask = (VkPipelineStageFlags2)CombineVulkanHandle (packed[index + 0], packed[index + 1]);
        barrier.srcAccessMask = (VkAccessFlags2)CombineVulkanHandle (packed[index + 2], packed[index + 3]);
        barrier.dstStageMask = (VkPipelineStageFlags2)CombineVulkanHandle (packed[index + 4], packed[index + 5]);
        barrier.dstAccessMask = (VkAccessFlags2)CombineVulkanHandle (packed[index + 6], packed[index + 7]);
        barrier.srcQueueFamilyIndex = (uint32_t)packed[index + 8];
        barrier.dstQueueFamilyIndex = (uint32_t)packed[index + 9];
        barrier.buffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (packed[index + 10], packed[index + 11]);
        barrier.offset = (VkDeviceSize)CombineVulkanHandle (packed[index + 12], packed[index + 13]);
        barrier.size = (VkDeviceSize)CombineVulkanHandle (packed[index + 14], packed[index + 15]);
        index += 16;

    }

    storage.imageBarriers.resize (imageCount);
    for (uint32_t i = 0; i < imageCount; ++i) {

        VkImageMemoryBarrier2& barrier = storage.imageBarriers[i];
        memset (&barrier, 0, sizeof (barrier));
        barrier.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER_2;
        barrier.srcStageMask = (VkPipelineStageFlags2)CombineVulkanHandle (packed[index + 0], packed[index + 1]);
        barrier.srcAccessMask = (VkAccessFlags2)CombineVulkanHandle (packed[index + 2], packed[index + 3]);
        barrier.dstStageMask = (VkPipelineStageFlags2)CombineVulkanHandle (packed[index + 4], packed[index + 5]);
        barrier.dstAccessMask = (VkAccessFlags2)CombineVulkanHandle (packed[index + 6], packed[index + 7]);
        barrier.oldLayout = (VkImageLayout)packed[index + 8];
        barrier.newLayout = (VkImageLayout)packed[index + 9];
        barrier.srcQueueFamilyIndex = (uint32_t)packed[index + 10];
        barrier.dstQueueFamilyIndex = (uint32_t)packed[index + 11];
        barrier.image = (VkImage)(uintptr_t)CombineVulkanHandle (packed[index + 12], packed[index + 13]);
        barrier.subresourceRange.aspectMask = (VkImageAspectFlags)packed[index + 14];
        barrier.subresourceRange.baseMipLevel = (uint32_t)packed[index + 15];
        barrier.subresourceRange.levelCount = (uint32_t)packed[index + 16];
        barrier.subresourceRange.baseArrayLayer = (uint32_t)packed[index + 17];
        barrier.subresourceRange.layerCount = (uint32_t)packed[index + 18];
        index += 19;

    }

    storage.info.memoryBarrierCount = memoryCount;
    storage.info.pMemoryBarriers = memoryCount > 0 ? storage.memoryBarriers.data () : 0;
    storage.info.bufferMemoryBarrierCount = bufferCount;
    storage.info.pBufferMemoryBarriers = bufferCount > 0 ? storage.bufferBarriers.data () : 0;
    storage.info.imageMemoryBarrierCount = imageCount;
    storage.info.pImageMemoryBarriers = imageCount > 0 ? storage.imageBarriers.data () : 0;

    return true;

}


static value CreateVulkanSparseMemoryRequirements2Array (const VkSparseImageMemoryRequirements2* requirements, uint32_t count) {

    value result = alloc_array (count);
    for (uint32_t i = 0; i < count; ++i) {

        const VkSparseImageMemoryRequirements& sparse = requirements[i].memoryRequirements;
        value entry = alloc_empty_object ();
        alloc_field (entry, val_id ("aspectMask"), alloc_int ((int)sparse.formatProperties.aspectMask));
        alloc_field (entry, val_id ("imageGranularity"), CreateVulkanExtent3DValue (sparse.formatProperties.imageGranularity));
        alloc_field (entry, val_id ("flags"), alloc_int ((int)sparse.formatProperties.flags));
        alloc_field (entry, val_id ("imageMipTailFirstLod"), alloc_int ((int)sparse.imageMipTailFirstLod));
        alloc_field (entry, val_id ("imageMipTailSize"), CreateVulkanHandleValue ((uint64_t)sparse.imageMipTailSize));
        alloc_field (entry, val_id ("imageMipTailOffset"), CreateVulkanHandleValue ((uint64_t)sparse.imageMipTailOffset));
        alloc_field (entry, val_id ("imageMipTailStride"), CreateVulkanHandleValue ((uint64_t)sparse.imageMipTailStride));
        val_array_set_i (result, i, entry);

    }
    return result;

}


static hl_varray* HLCreateVulkanSparseMemoryRequirements2Array (const VkSparseImageMemoryRequirements2* requirements, uint32_t count) {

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

        const VkSparseImageMemoryRequirements& sparse = requirements[i].memoryRequirements;
        vdynamic* entry = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_seti (entry, id_aspectMask, &hlt_i32, (int)sparse.formatProperties.aspectMask);
        hl_dyn_setp (entry, id_imageGranularity, &hlt_dynobj, HLCreateVulkanExtent3DValue (sparse.formatProperties.imageGranularity));
        hl_dyn_seti (entry, id_flags, &hlt_i32, (int)sparse.formatProperties.flags);
        hl_dyn_seti (entry, id_imageMipTailFirstLod, &hlt_i32, (int)sparse.imageMipTailFirstLod);
        hl_dyn_setp (entry, id_imageMipTailSize, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)sparse.imageMipTailSize));
        hl_dyn_setp (entry, id_imageMipTailOffset, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)sparse.imageMipTailOffset));
        hl_dyn_setp (entry, id_imageMipTailStride, &hlt_dynobj, HLCreateVulkanHandleValue ((uint64_t)sparse.imageMipTailStride));
        *data++ = entry;

    }
    return result;

}
"""
