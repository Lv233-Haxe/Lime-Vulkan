#!/usr/bin/env python3
"""Batch 12 — Vulkan 1.3 Extended Dynamic State（14 条）。

**背景**：1.3 把 `VK_EXT_extended_dynamic_state` 提升为 core。这批命令让管线状态
（cull mode / front face / 深度模板开关与比较函数 / 图元拓扑 / 光栅化丢弃 /
viewport+scissor 带 count）能在**命令缓冲录制期**改变，从而免去为每种状态组合重建
`VkPipeline` —— 对 2D 批渲染（不同混合/裁剪模式切换）是刚需。

**特性依赖：无**。这 14 条在 1.3 core 里没有对应 feature bit（EXT 形态也无特性门控），
任何 1.3 设备上只要 PFN 拿得到就能直接用，不需要经 `createDeviceWithFeatures` 请求 ——
与 Synchronization2 / PrivateData / Maintenance4 不同（那三组各有 feature bit）。

**签名核对**（`C:\\VulkanSDK\\1.4.357.0\\Include\\vulkan\\vulkan_core.h`）：

    vkCmdSetCullMode                  (VkCommandBuffer, VkCullModeFlags)
    vkCmdSetFrontFace                 (VkCommandBuffer, VkFrontFace)
    vkCmdSetPrimitiveTopology         (VkCommandBuffer, VkPrimitiveTopology)
    vkCmdSetDepthTestEnable           (VkCommandBuffer, VkBool32)
    vkCmdSetDepthWriteEnable          (VkCommandBuffer, VkBool32)
    vkCmdSetDepthCompareOp            (VkCommandBuffer, VkCompareOp)
    vkCmdSetDepthBoundsTestEnable     (VkCommandBuffer, VkBool32)
    vkCmdSetStencilTestEnable         (VkCommandBuffer, VkBool32)
    vkCmdSetStencilOp                 (VkCommandBuffer, VkStencilFaceFlags, VkStencilOp,
                                       VkStencilOp, VkStencilOp, VkCompareOp)
    vkCmdSetRasterizerDiscardEnable   (VkCommandBuffer, VkBool32)
    vkCmdSetDepthBiasEnable           (VkCommandBuffer, VkBool32)
    vkCmdSetPrimitiveRestartEnable    (VkCommandBuffer, VkBool32)
    vkCmdSetViewportWithCount         (VkCommandBuffer, uint32_t, const VkViewport*)
    vkCmdSetScissorWithCount          (VkCommandBuffer, uint32_t, const VkRect2D*)

`VkViewport` = { x, y, width, height, minDepth, maxDepth }（6 float）；
`VkRect2D` = { offset{x,y}, extent{width,height} }（4 int）—— 均按头文件核对。
"""

BASE_PARAMS = [("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow"),
               ("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow"),
               ("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow")]


def _cmd(name, vkfn, extra_params, call):
    """One extended-dynamic-state command: command-buffer handle + scalar params.

    NOTE: plain string .replace(), never %-formatting - a "%%H%%" placeholder
    inside a body must survive as a literal for the generator to substitute.
    """
    body = ("""
PFN_@VF@ @VF@ =
    (PFN_@VF@)GetManagedVulkanDeviceProc (targetWindow, instance, device, "@VF@");
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
if (!@VF@ || !commandBuffer) return false;

@CALL@
lastVKError.clear ();
return true;
""").replace("@VF@", vkfn).replace("@CALL@", call)
    return dict(name=name, kind="bool", hdr="dev", params=BASE_PARAMS + list(extra_params), body=body)


FUNCS = [
    _cmd("cmd_set_cull_mode", "vkCmdSetCullMode", [("int", "cullMode", "cullMode")],
         "vkCmdSetCullMode (commandBuffer, (VkCullModeFlags)cullMode);"),
    _cmd("cmd_set_front_face", "vkCmdSetFrontFace", [("int", "frontFace", "frontFace")],
         "vkCmdSetFrontFace (commandBuffer, (VkFrontFace)frontFace);"),
    _cmd("cmd_set_primitive_topology", "vkCmdSetPrimitiveTopology", [("int", "primitiveTopology", "primitiveTopology")],
         "vkCmdSetPrimitiveTopology (commandBuffer, (VkPrimitiveTopology)primitiveTopology);"),
    _cmd("cmd_set_depth_test_enable", "vkCmdSetDepthTestEnable", [("int", "depthTestEnable", "depthTestEnable")],
         "vkCmdSetDepthTestEnable (commandBuffer, depthTestEnable ? VK_TRUE : VK_FALSE);"),
    _cmd("cmd_set_depth_write_enable", "vkCmdSetDepthWriteEnable", [("int", "depthWriteEnable", "depthWriteEnable")],
         "vkCmdSetDepthWriteEnable (commandBuffer, depthWriteEnable ? VK_TRUE : VK_FALSE);"),
    _cmd("cmd_set_depth_compare_op", "vkCmdSetDepthCompareOp", [("int", "depthCompareOp", "depthCompareOp")],
         "vkCmdSetDepthCompareOp (commandBuffer, (VkCompareOp)depthCompareOp);"),
    _cmd("cmd_set_depth_bounds_test_enable", "vkCmdSetDepthBoundsTestEnable", [("int", "depthBoundsTestEnable", "depthBoundsTestEnable")],
         "vkCmdSetDepthBoundsTestEnable (commandBuffer, depthBoundsTestEnable ? VK_TRUE : VK_FALSE);"),
    _cmd("cmd_set_stencil_test_enable", "vkCmdSetStencilTestEnable", [("int", "stencilTestEnable", "stencilTestEnable")],
         "vkCmdSetStencilTestEnable (commandBuffer, stencilTestEnable ? VK_TRUE : VK_FALSE);"),
    _cmd("cmd_set_stencil_op", "vkCmdSetStencilOp",
         [("int", "faceMask", "faceMask"), ("int", "failOp", "failOp"), ("int", "passOp", "passOp"),
          ("int", "depthFailOp", "depthFailOp"), ("int", "compareOp", "compareOp")],
         "vkCmdSetStencilOp (commandBuffer, (VkStencilFaceFlags)faceMask, (VkStencilOp)failOp, "
         "(VkStencilOp)passOp, (VkStencilOp)depthFailOp, (VkCompareOp)compareOp);"),
    _cmd("cmd_set_rasterizer_discard_enable", "vkCmdSetRasterizerDiscardEnable",
         [("int", "rasterizerDiscardEnable", "rasterizerDiscardEnable")],
         "vkCmdSetRasterizerDiscardEnable (commandBuffer, rasterizerDiscardEnable ? VK_TRUE : VK_FALSE);"),
    _cmd("cmd_set_depth_bias_enable", "vkCmdSetDepthBiasEnable", [("int", "depthBiasEnable", "depthBiasEnable")],
         "vkCmdSetDepthBiasEnable (commandBuffer, depthBiasEnable ? VK_TRUE : VK_FALSE);"),
    _cmd("cmd_set_primitive_restart_enable", "vkCmdSetPrimitiveRestartEnable",
         [("int", "primitiveRestartEnable", "primitiveRestartEnable")],
         "vkCmdSetPrimitiveRestartEnable (commandBuffer, primitiveRestartEnable ? VK_TRUE : VK_FALSE);"),

    # ---- viewport / scissor with count: arrays arrive as one flat value list ----
    dict(
        name="cmd_set_viewport_with_count",
        kind="bool",
        hdr="dev",
        params=BASE_PARAMS + [("value", "viewports", "viewports")],
        body="""
PFN_vkCmdSetViewportWithCount vkCmdSetViewportWithCount =
    (PFN_vkCmdSetViewportWithCount)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdSetViewportWithCount");
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 6 doubles per VkViewport: x, y, width, height, minDepth, maxDepth
std::vector<double> packed = Get%%H%%VulkanDoubleVector (viewports);
if (!vkCmdSetViewportWithCount || !commandBuffer || packed.size () < 6) return false;

uint32_t count = (uint32_t)(packed.size () / 6);
if (count > 16) count = 16;

VkViewport viewportData[16];
memset (viewportData, 0, sizeof (viewportData));
for (uint32_t i = 0; i < count; ++i) {

    viewportData[i].x = (float)packed[i * 6 + 0];
    viewportData[i].y = (float)packed[i * 6 + 1];
    viewportData[i].width = (float)packed[i * 6 + 2];
    viewportData[i].height = (float)packed[i * 6 + 3];
    viewportData[i].minDepth = (float)packed[i * 6 + 4];
    viewportData[i].maxDepth = (float)packed[i * 6 + 5];

}

vkCmdSetViewportWithCount (commandBuffer, count, viewportData);
lastVKError.clear ();
return true;
""",
    ),
    dict(
        name="cmd_set_scissor_with_count",
        kind="bool",
        hdr="dev",
        params=BASE_PARAMS + [("value", "scissors", "scissors")],
        body="""
PFN_vkCmdSetScissorWithCount vkCmdSetScissorWithCount =
    (PFN_vkCmdSetScissorWithCount)GetManagedVulkanDeviceProc (targetWindow, instance, device, "vkCmdSetScissorWithCount");
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 4 ints per VkRect2D: offset.x, offset.y, extent.width, extent.height
std::vector<int> packed = Get%%H%%VulkanIntVector (scissors);
if (!vkCmdSetScissorWithCount || !commandBuffer || packed.size () < 4) return false;

uint32_t count = (uint32_t)(packed.size () / 4);
if (count > 16) count = 16;

VkRect2D scissorData[16];
memset (scissorData, 0, sizeof (scissorData));
for (uint32_t i = 0; i < count; ++i) {

    scissorData[i].offset.x = packed[i * 4 + 0];
    scissorData[i].offset.y = packed[i * 4 + 1];
    scissorData[i].extent.width = (uint32_t)(packed[i * 4 + 2] < 0 ? 0 : packed[i * 4 + 2]);
    scissorData[i].extent.height = (uint32_t)(packed[i * 4 + 3] < 0 ? 0 : packed[i * 4 + 3]);

}

vkCmdSetScissorWithCount (commandBuffer, count, scissorData);
lastVKError.clear ();
return true;
""",
    ),
]

EXTRA_HELPERS = ""
