#!/usr/bin/env python3
"""Batch 15 — Vulkan 1.3 收尾第二批：Copy / Blit / Resolve *2 六条 + WriteTimestamp2。

**特性依赖**（查 khronos man page 与 `vulkan_core.h` 确认，不是凭印象）：

| 命令 | 依赖 |
|---|---|
| `vkCmdCopyBuffer2` / `CopyImage2` / `CopyBufferToImage2` / `CopyImageToBuffer2` / `BlitImage2` / `ResolveImage2` | **无 feature bit**（1.3 core 或 `VK_KHR_copy_commands2`） |
| `vkCmdWriteTimestamp2` | **需要 `synchronization2`**（`DEVICE_FEATURE_SYNCHRONIZATION2` = 50） |

**签名核对**（`C:\\VulkanSDK\\1.4.357.0\\Include\\vulkan\\vulkan_core.h`）：

    vkCmdCopyBuffer2            (VkCommandBuffer, const VkCopyBufferInfo2*)
    vkCmdCopyImage2             (VkCommandBuffer, const VkCopyImageInfo2*)
    vkCmdCopyBufferToImage2     (VkCommandBuffer, const VkCopyBufferToImageInfo2*)
    vkCmdCopyImageToBuffer2     (VkCommandBuffer, const VkCopyImageToBufferInfo2*)
    vkCmdBlitImage2             (VkCommandBuffer, const VkBlitImageInfo2*)
    vkCmdResolveImage2          (VkCommandBuffer, const VkResolveImageInfo2*)
    vkCmdWriteTimestamp2        (VkCommandBuffer, VkPipelineStageFlags2 stage, VkQueryPool, uint32_t query)

sType 数值（头文件核对）：

    VK_STRUCTURE_TYPE_COPY_BUFFER_INFO_2            = 1000337000
    VK_STRUCTURE_TYPE_COPY_IMAGE_INFO_2             = 1000337001
    VK_STRUCTURE_TYPE_COPY_BUFFER_TO_IMAGE_INFO_2   = 1000337002
    VK_STRUCTURE_TYPE_COPY_IMAGE_TO_BUFFER_INFO_2   = 1000337003
    VK_STRUCTURE_TYPE_BLIT_IMAGE_INFO_2             = 1000337004
    VK_STRUCTURE_TYPE_RESOLVE_IMAGE_INFO_2          = 1000337005
    VK_STRUCTURE_TYPE_BUFFER_COPY_2                 = 1000337006
    VK_STRUCTURE_TYPE_IMAGE_COPY_2                  = 1000337007
    VK_STRUCTURE_TYPE_IMAGE_BLIT_2                  = 1000337008
    VK_STRUCTURE_TYPE_BUFFER_IMAGE_COPY_2           = 1000337009
    VK_STRUCTURE_TYPE_IMAGE_RESOLVE_2               = 1000337010

**编码约定**（与 12/14 批一致）：64 位标量拆 `high`/`low` 两个 Int；
region 数组全部压成扁平 Int 列表，每条 region 占固定 slot 数（见每个函数的注释）。
"""

INST_PARAMS = [("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow")]
DEV_PARAMS = [("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow")]
CMD_PARAMS = [("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow")]


def get_proc(pfn):
    """PFN lookup shared by every device-scope body.

    Placeholder text is injected with str.replace() - never %-formatting, which
    would eat one half of the generator's %%H%% / %%N%% tokens.
    """
    return ("PFN_@P@ @P@ =\n"
            '    (PFN_@P@)GetManagedVulkanDeviceProc (targetWindow, instance, device, "@P@");'
            ).replace("@P@", pfn)


def _img_pair(tag):
    return [("int", tag + "High", tag + "High"), ("int", tag + "Low", tag + "Low")]


FUNCS = [
    # ------------------------------------------------------------------ 1) buffer -> buffer
    dict(
        name="cmd_copy_buffer_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS
            + _img_pair("sourceBuffer") + _img_pair("destinationBuffer")
            + [("value", "regions", "regions")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 6 ints per VkBufferCopy2: srcOffset{high,low}, dstOffset{high,low}, size{high,low}
std::vector<int> packed = Get%%H%%VulkanIntVector (regions);
if (!vkCmdCopyBuffer2 || !commandBuffer || packed.size () < 6) return false;

uint32_t regionCount = (uint32_t)(packed.size () / 6);
std::vector<VkBufferCopy2> regionData (regionCount);
for (uint32_t i = 0; i < regionCount; ++i) {

    int index = (int)(i * 6);
    memset (&regionData[i], 0, sizeof (VkBufferCopy2));
    regionData[i].sType = VK_STRUCTURE_TYPE_BUFFER_COPY_2;
    regionData[i].srcOffset = (VkDeviceSize)CombineVulkanHandle (packed[index], packed[index + 1]);
    regionData[i].dstOffset = (VkDeviceSize)CombineVulkanHandle (packed[index + 2], packed[index + 3]);
    regionData[i].size = (VkDeviceSize)CombineVulkanHandle (packed[index + 4], packed[index + 5]);

}

VkCopyBufferInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_COPY_BUFFER_INFO_2;
info.srcBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (sourceBufferHigh, sourceBufferLow);
info.dstBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (destinationBufferHigh, destinationBufferLow);
info.regionCount = regionCount;
info.pRegions = regionData.data ();

vkCmdCopyBuffer2 (commandBuffer, &info);
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdCopyBuffer2")),
    ),

    # ------------------------------------------------------------------ 2) image -> image
    dict(
        name="cmd_copy_image_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS
            + _img_pair("sourceImage") + [("int", "sourceLayout", "sourceLayout")]
            + _img_pair("destinationImage") + [("int", "destinationLayout", "destinationLayout")]
            + [("value", "regions", "regions")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 17 ints per VkImageCopy2:
//   srcSubresource{aspect, mipLevel, baseArrayLayer, layerCount}, srcOffset{x,y,z},
//   dstSubresource{aspect, mipLevel, baseArrayLayer, layerCount}, dstOffset{x,y,z},
//   extent{width, height, depth}
std::vector<int> packed = Get%%H%%VulkanIntVector (regions);
if (!vkCmdCopyImage2 || !commandBuffer || packed.size () < 17) return false;

uint32_t regionCount = (uint32_t)(packed.size () / 17);
std::vector<VkImageCopy2> regionData (regionCount);
for (uint32_t i = 0; i < regionCount; ++i) {

    int index = (int)(i * 17);
    memset (&regionData[i], 0, sizeof (VkImageCopy2));
    regionData[i].sType = VK_STRUCTURE_TYPE_IMAGE_COPY_2;
    regionData[i].srcSubresource.aspectMask = (VkImageAspectFlags)packed[index + 0];
    regionData[i].srcSubresource.mipLevel = (uint32_t)packed[index + 1];
    regionData[i].srcSubresource.baseArrayLayer = (uint32_t)packed[index + 2];
    regionData[i].srcSubresource.layerCount = (uint32_t)packed[index + 3];
    regionData[i].srcOffset.x = packed[index + 4];
    regionData[i].srcOffset.y = packed[index + 5];
    regionData[i].srcOffset.z = packed[index + 6];
    regionData[i].dstSubresource.aspectMask = (VkImageAspectFlags)packed[index + 7];
    regionData[i].dstSubresource.mipLevel = (uint32_t)packed[index + 8];
    regionData[i].dstSubresource.baseArrayLayer = (uint32_t)packed[index + 9];
    regionData[i].dstSubresource.layerCount = (uint32_t)packed[index + 10];
    regionData[i].dstOffset.x = packed[index + 11];
    regionData[i].dstOffset.y = packed[index + 12];
    regionData[i].dstOffset.z = packed[index + 13];
    regionData[i].extent.width = (uint32_t)packed[index + 14];
    regionData[i].extent.height = (uint32_t)packed[index + 15];
    regionData[i].extent.depth = (uint32_t)packed[index + 16];

}

VkCopyImageInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_COPY_IMAGE_INFO_2;
info.srcImage = (VkImage)(uintptr_t)CombineVulkanHandle (sourceImageHigh, sourceImageLow);
info.srcImageLayout = (VkImageLayout)sourceLayout;
info.dstImage = (VkImage)(uintptr_t)CombineVulkanHandle (destinationImageHigh, destinationImageLow);
info.dstImageLayout = (VkImageLayout)destinationLayout;
info.regionCount = regionCount;
info.pRegions = regionData.data ();

vkCmdCopyImage2 (commandBuffer, &info);
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdCopyImage2")),
    ),

    # ------------------------------------------------------------------ 3) buffer -> image
    dict(
        name="cmd_copy_buffer_to_image_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS
            + _img_pair("sourceBuffer") + _img_pair("destinationImage")
            + [("int", "destinationLayout", "destinationLayout")]
            + [("value", "regions", "regions")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 14 ints per VkBufferImageCopy2:
//   bufferOffset{high,low}, bufferRowLength, bufferImageHeight,
//   imageSubresource{aspect, mipLevel, baseArrayLayer, layerCount},
//   imageOffset{x,y,z}, imageExtent{width, height, depth}
std::vector<int> packed = Get%%H%%VulkanIntVector (regions);
if (!vkCmdCopyBufferToImage2 || !commandBuffer || packed.size () < 14) return false;

uint32_t regionCount = (uint32_t)(packed.size () / 14);
std::vector<VkBufferImageCopy2> regionData (regionCount);
for (uint32_t i = 0; i < regionCount; ++i) {

    int index = (int)(i * 14);
    memset (&regionData[i], 0, sizeof (VkBufferImageCopy2));
    regionData[i].sType = VK_STRUCTURE_TYPE_BUFFER_IMAGE_COPY_2;
    regionData[i].bufferOffset = (VkDeviceSize)CombineVulkanHandle (packed[index], packed[index + 1]);
    regionData[i].bufferRowLength = (uint32_t)packed[index + 2];
    regionData[i].bufferImageHeight = (uint32_t)packed[index + 3];
    regionData[i].imageSubresource.aspectMask = (VkImageAspectFlags)packed[index + 4];
    regionData[i].imageSubresource.mipLevel = (uint32_t)packed[index + 5];
    regionData[i].imageSubresource.baseArrayLayer = (uint32_t)packed[index + 6];
    regionData[i].imageSubresource.layerCount = (uint32_t)packed[index + 7];
    regionData[i].imageOffset.x = packed[index + 8];
    regionData[i].imageOffset.y = packed[index + 9];
    regionData[i].imageOffset.z = packed[index + 10];
    regionData[i].imageExtent.width = (uint32_t)packed[index + 11];
    regionData[i].imageExtent.height = (uint32_t)packed[index + 12];
    regionData[i].imageExtent.depth = (uint32_t)packed[index + 13];

}

VkCopyBufferToImageInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_COPY_BUFFER_TO_IMAGE_INFO_2;
info.srcBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (sourceBufferHigh, sourceBufferLow);
info.dstImage = (VkImage)(uintptr_t)CombineVulkanHandle (destinationImageHigh, destinationImageLow);
info.dstImageLayout = (VkImageLayout)destinationLayout;
info.regionCount = regionCount;
info.pRegions = regionData.data ();

vkCmdCopyBufferToImage2 (commandBuffer, &info);
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdCopyBufferToImage2")),
    ),

    # ------------------------------------------------------------------ 4) image -> buffer
    dict(
        name="cmd_copy_image_to_buffer_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS
            + _img_pair("sourceImage") + [("int", "sourceLayout", "sourceLayout")]
            + _img_pair("destinationBuffer")
            + [("value", "regions", "regions")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 14 ints per VkBufferImageCopy2 - same layout as cmd_copy_buffer_to_image_2
std::vector<int> packed = Get%%H%%VulkanIntVector (regions);
if (!vkCmdCopyImageToBuffer2 || !commandBuffer || packed.size () < 14) return false;

uint32_t regionCount = (uint32_t)(packed.size () / 14);
std::vector<VkBufferImageCopy2> regionData (regionCount);
for (uint32_t i = 0; i < regionCount; ++i) {

    int index = (int)(i * 14);
    memset (&regionData[i], 0, sizeof (VkBufferImageCopy2));
    regionData[i].sType = VK_STRUCTURE_TYPE_BUFFER_IMAGE_COPY_2;
    regionData[i].bufferOffset = (VkDeviceSize)CombineVulkanHandle (packed[index], packed[index + 1]);
    regionData[i].bufferRowLength = (uint32_t)packed[index + 2];
    regionData[i].bufferImageHeight = (uint32_t)packed[index + 3];
    regionData[i].imageSubresource.aspectMask = (VkImageAspectFlags)packed[index + 4];
    regionData[i].imageSubresource.mipLevel = (uint32_t)packed[index + 5];
    regionData[i].imageSubresource.baseArrayLayer = (uint32_t)packed[index + 6];
    regionData[i].imageSubresource.layerCount = (uint32_t)packed[index + 7];
    regionData[i].imageOffset.x = packed[index + 8];
    regionData[i].imageOffset.y = packed[index + 9];
    regionData[i].imageOffset.z = packed[index + 10];
    regionData[i].imageExtent.width = (uint32_t)packed[index + 11];
    regionData[i].imageExtent.height = (uint32_t)packed[index + 12];
    regionData[i].imageExtent.depth = (uint32_t)packed[index + 13];

}

VkCopyImageToBufferInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_COPY_IMAGE_TO_BUFFER_INFO_2;
info.srcImage = (VkImage)(uintptr_t)CombineVulkanHandle (sourceImageHigh, sourceImageLow);
info.srcImageLayout = (VkImageLayout)sourceLayout;
info.dstBuffer = (VkBuffer)(uintptr_t)CombineVulkanHandle (destinationBufferHigh, destinationBufferLow);
info.regionCount = regionCount;
info.pRegions = regionData.data ();

vkCmdCopyImageToBuffer2 (commandBuffer, &info);
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdCopyImageToBuffer2")),
    ),

    # ------------------------------------------------------------------ 5) blit
    dict(
        name="cmd_blit_image_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS
            + _img_pair("sourceImage") + [("int", "sourceLayout", "sourceLayout")]
            + _img_pair("destinationImage") + [("int", "destinationLayout", "destinationLayout")]
            + [("int", "filter", "filter"), ("value", "regions", "regions")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 20 ints per VkImageBlit2:
//   srcSubresource{aspect, mipLevel, baseArrayLayer, layerCount},
//   srcOffsets[0]{x,y,z}, srcOffsets[1]{x,y,z},
//   dstSubresource{aspect, mipLevel, baseArrayLayer, layerCount},
//   dstOffsets[0]{x,y,z}, dstOffsets[1]{x,y,z}
std::vector<int> packed = Get%%H%%VulkanIntVector (regions);
if (!vkCmdBlitImage2 || !commandBuffer || packed.size () < 20) return false;

uint32_t regionCount = (uint32_t)(packed.size () / 20);
std::vector<VkImageBlit2> regionData (regionCount);
for (uint32_t i = 0; i < regionCount; ++i) {

    int index = (int)(i * 20);
    memset (&regionData[i], 0, sizeof (VkImageBlit2));
    regionData[i].sType = VK_STRUCTURE_TYPE_IMAGE_BLIT_2;
    regionData[i].srcSubresource.aspectMask = (VkImageAspectFlags)packed[index + 0];
    regionData[i].srcSubresource.mipLevel = (uint32_t)packed[index + 1];
    regionData[i].srcSubresource.baseArrayLayer = (uint32_t)packed[index + 2];
    regionData[i].srcSubresource.layerCount = (uint32_t)packed[index + 3];
    regionData[i].srcOffsets[0].x = packed[index + 4];
    regionData[i].srcOffsets[0].y = packed[index + 5];
    regionData[i].srcOffsets[0].z = packed[index + 6];
    regionData[i].srcOffsets[1].x = packed[index + 7];
    regionData[i].srcOffsets[1].y = packed[index + 8];
    regionData[i].srcOffsets[1].z = packed[index + 9];
    regionData[i].dstSubresource.aspectMask = (VkImageAspectFlags)packed[index + 10];
    regionData[i].dstSubresource.mipLevel = (uint32_t)packed[index + 11];
    regionData[i].dstSubresource.baseArrayLayer = (uint32_t)packed[index + 12];
    regionData[i].dstSubresource.layerCount = (uint32_t)packed[index + 13];
    regionData[i].dstOffsets[0].x = packed[index + 14];
    regionData[i].dstOffsets[0].y = packed[index + 15];
    regionData[i].dstOffsets[0].z = packed[index + 16];
    regionData[i].dstOffsets[1].x = packed[index + 17];
    regionData[i].dstOffsets[1].y = packed[index + 18];
    regionData[i].dstOffsets[1].z = packed[index + 19];

}

VkBlitImageInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_BLIT_IMAGE_INFO_2;
info.srcImage = (VkImage)(uintptr_t)CombineVulkanHandle (sourceImageHigh, sourceImageLow);
info.srcImageLayout = (VkImageLayout)sourceLayout;
info.dstImage = (VkImage)(uintptr_t)CombineVulkanHandle (destinationImageHigh, destinationImageLow);
info.dstImageLayout = (VkImageLayout)destinationLayout;
info.regionCount = regionCount;
info.pRegions = regionData.data ();
info.filter = (VkFilter)filter;

vkCmdBlitImage2 (commandBuffer, &info);
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdBlitImage2")),
    ),

    # ------------------------------------------------------------------ 6) resolve
    dict(
        name="cmd_resolve_image_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS
            + _img_pair("sourceImage") + [("int", "sourceLayout", "sourceLayout")]
            + _img_pair("destinationImage") + [("int", "destinationLayout", "destinationLayout")]
            + [("value", "regions", "regions")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 17 ints per VkImageResolve2 - same layout as VkImageCopy2
std::vector<int> packed = Get%%H%%VulkanIntVector (regions);
if (!vkCmdResolveImage2 || !commandBuffer || packed.size () < 17) return false;

uint32_t regionCount = (uint32_t)(packed.size () / 17);
std::vector<VkImageResolve2> regionData (regionCount);
for (uint32_t i = 0; i < regionCount; ++i) {

    int index = (int)(i * 17);
    memset (&regionData[i], 0, sizeof (VkImageResolve2));
    regionData[i].sType = VK_STRUCTURE_TYPE_IMAGE_RESOLVE_2;
    regionData[i].srcSubresource.aspectMask = (VkImageAspectFlags)packed[index + 0];
    regionData[i].srcSubresource.mipLevel = (uint32_t)packed[index + 1];
    regionData[i].srcSubresource.baseArrayLayer = (uint32_t)packed[index + 2];
    regionData[i].srcSubresource.layerCount = (uint32_t)packed[index + 3];
    regionData[i].srcOffset.x = packed[index + 4];
    regionData[i].srcOffset.y = packed[index + 5];
    regionData[i].srcOffset.z = packed[index + 6];
    regionData[i].dstSubresource.aspectMask = (VkImageAspectFlags)packed[index + 7];
    regionData[i].dstSubresource.mipLevel = (uint32_t)packed[index + 8];
    regionData[i].dstSubresource.baseArrayLayer = (uint32_t)packed[index + 9];
    regionData[i].dstSubresource.layerCount = (uint32_t)packed[index + 10];
    regionData[i].dstOffset.x = packed[index + 11];
    regionData[i].dstOffset.y = packed[index + 12];
    regionData[i].dstOffset.z = packed[index + 13];
    regionData[i].extent.width = (uint32_t)packed[index + 14];
    regionData[i].extent.height = (uint32_t)packed[index + 15];
    regionData[i].extent.depth = (uint32_t)packed[index + 16];

}

VkResolveImageInfo2 info;
memset (&info, 0, sizeof (info));
info.sType = VK_STRUCTURE_TYPE_RESOLVE_IMAGE_INFO_2;
info.srcImage = (VkImage)(uintptr_t)CombineVulkanHandle (sourceImageHigh, sourceImageLow);
info.srcImageLayout = (VkImageLayout)sourceLayout;
info.dstImage = (VkImage)(uintptr_t)CombineVulkanHandle (destinationImageHigh, destinationImageLow);
info.dstImageLayout = (VkImageLayout)destinationLayout;
info.regionCount = regionCount;
info.pRegions = regionData.data ();

vkCmdResolveImage2 (commandBuffer, &info);
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdResolveImage2")),
    ),

    # ------------------------------------------------------------------ 7) writeTimestamp2 (synchronization2)
    dict(
        name="cmd_write_timestamp_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS
            + [("int", "stageHigh", "stageHigh"), ("int", "stageLow", "stageLow")]
            + _img_pair("queryPool") + [("int", "query", "query")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
VkQueryPool pool = (VkQueryPool)(uintptr_t)CombineVulkanHandle (queryPoolHigh, queryPoolLow);
if (!vkCmdWriteTimestamp2 || !commandBuffer || !pool) return false;

// VkPipelineStageFlags2 is 64-bit: only the low 32 bits are reachable through
// the Int-based FFI, same limitation as the existing pipelineBarrier2 path.
vkCmdWriteTimestamp2 (commandBuffer,
    (VkPipelineStageFlags2)CombineVulkanHandle (stageHigh, stageLow), pool, (uint32_t)query);
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdWriteTimestamp2")),
    ),
]


EXTRA_HELPERS = ""
