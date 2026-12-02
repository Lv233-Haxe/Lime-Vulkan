#!/usr/bin/env python3
"""Batch 14 — Vulkan 1.3 收尾（第一批）：工具属性 / BindVertexBuffers2 / PrivateData。

1.3 剩余 20 条分若干批消化，本批挑出**结构体负担最轻**的 6 条：

  vkGetPhysicalDeviceToolProperties    无特性依赖
  vkCmdBindVertexBuffers2              无特性依赖
  vkCreatePrivateDataSlot              需 privateData     (DEVICE_FEATURE_PRIVATE_DATA = 45)
  vkDestroyPrivateDataSlot             需 privateData
  vkSetPrivateData                     需 privateData
  vkGetPrivateData                     需 privateData

**签名核对**（`C:\\VulkanSDK\\1.4.357.0\\Include\\vulkan\\vulkan_core.h`）：

    vkGetPhysicalDeviceToolProperties (VkPhysicalDevice, uint32_t*, VkPhysicalDeviceToolProperties*)
    vkCmdBindVertexBuffers2 (VkCommandBuffer, uint32_t firstBinding, uint32_t bindingCount,
                             const VkBuffer*, const VkDeviceSize*, const VkDeviceSize*, const VkDeviceSize*)
    vkCreatePrivateDataSlot (VkDevice, const VkPrivateDataSlotCreateInfo*, const VkAllocationCallbacks*,
                             VkPrivateDataSlot*)
    vkDestroyPrivateDataSlot (VkDevice, VkPrivateDataSlot, const VkAllocationCallbacks*)
    vkSetPrivateData (VkDevice, VkObjectType, uint64_t objectHandle, VkPrivateDataSlot, uint64_t data)
    vkGetPrivateData (VkDevice, VkObjectType, uint64_t objectHandle, VkPrivateDataSlot, uint64_t*)

    typedef struct VkPhysicalDeviceToolProperties {
        VkStructureType    sType;
        void*              pNext;
        char               name[VK_MAX_EXTENSION_NAME_SIZE];
        char               version[VK_MAX_EXTENSION_NAME_SIZE];
        VkToolPurposeFlags purposes;
        char               description[VK_MAX_DESCRIPTION_SIZE];
        char               layer[VK_MAX_EXTENSION_NAME_SIZE];
    } VkPhysicalDeviceToolProperties;

    typedef struct VkPrivateDataSlotCreateInfo {
        VkStructureType                sType;
        const void*                    pNext;
        VkPrivateDataSlotCreateFlags   flags;
    } VkPrivateDataSlotCreateInfo;

    VK_STRUCTURE_TYPE_PRIVATE_DATA_SLOT_CREATE_INFO = 1000295002
    VkPrivateDataSlot = VK_DEFINE_NON_DISPATCHABLE_HANDLE -> uint64_t

**编码约定**（与既有批次一致）：
- 64 位标量（VkDeviceSize / uint64_t / 非分派句柄）在 FFI 边界上拆成 `high`/`low` 两个 Int，
  落地时用 `CombineVulkanHandle` 还原。
- `vkCmdBindVertexBuffers2` 的四个平行数组压缩进一个扁平 Int 列表，每条绑定 8 个 slot：
  bufferHigh, bufferLow, offsetHigh, offsetLow, sizeHigh, sizeLow, strideHigh, strideLow。
- 生成器要替换 `%%N%% / %%A%% / %%H%%` 占位符，所以函数体一律用**字符串 replace**，
  绝不能用 `%` 格式化（会把 `%%N%%` 吃掉一半）。
"""

INST_PARAMS = [("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow")]
PHYS_PARAMS = [("int", "physicalDeviceHigh", "physicalDeviceHigh"), ("int", "physicalDeviceLow", "physicalDeviceLow")]
DEV_PARAMS = [("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow")]
CMD_PARAMS = [("int", "commandBufferHigh", "commandBufferHigh"), ("int", "commandBufferLow", "commandBufferLow")]


def get_proc(pfn, ret_placeholder=None):
    """PFN lookup shared by every device-scope body.

    `ret_placeholder` is the literal string to return when the PFN is missing
    (usually a %%N%% / "false" style placeholder); None skips the early return.
    """
    lines = ["PFN_@P@ @P@ =",
             '    (PFN_@P@)GetManagedVulkanDeviceProc (targetWindow, instance, device, "@P@");']
    if ret_placeholder is not None:
        lines += ["if (!@P@) {", "",
                  '    lastVKError = "@P@ is unavailable";',
                  "    return %s;" % ret_placeholder,
                  "", "}", ""]
    return "\n".join(lines).replace("@P@", pfn)


# every device-scope function opens with the same PFN lookup; @PROC@ keeps the
# %%N%% placeholders intact (%-formatting would collapse them)
def inline(body, pfn, ret_placeholder=None):
    return body.strip("\n").replace("@PROC@", get_proc(pfn, ret_placeholder))


FUNCS = [
    # ------------------------------------------------------------------
    # 1) vkGetPhysicalDeviceToolProperties - no feature dependency
    # ------------------------------------------------------------------
    dict(
        name="get_physical_device_tool_properties",
        kind="array",
        hdr="inst",
        params=INST_PARAMS + PHYS_PARAMS,
        body="""
PFN_vkGetPhysicalDeviceToolProperties vkGetPhysicalDeviceToolProperties = (PFN_vkGetPhysicalDeviceToolProperties)vkGetInstanceProcAddr (instance, "vkGetPhysicalDeviceToolProperties");
if (!vkGetPhysicalDeviceToolProperties) {

    lastVKError = "vkGetPhysicalDeviceToolProperties is unavailable";
    return %%A%%;

}

uint32_t toolCount = 0;
VkResult result = vkGetPhysicalDeviceToolProperties (physicalDevice, &toolCount, 0);
if (result != VK_SUCCESS) {

    lastVKError = "vkGetPhysicalDeviceToolProperties failed";
    return %%A%%;

}

std::vector<VkPhysicalDeviceToolProperties> tools (toolCount);
for (uint32_t i = 0; i < toolCount; ++i) {

    memset (&tools[i], 0, sizeof (VkPhysicalDeviceToolProperties));
    tools[i].sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_TOOL_PROPERTIES;

}

if (toolCount > 0) {

    uint32_t written = toolCount;
    result = vkGetPhysicalDeviceToolProperties (physicalDevice, &written, tools.data ());
    if (result != VK_SUCCESS && result != VK_INCOMPLETE) {

        lastVKError = "vkGetPhysicalDeviceToolProperties failed";
        return %%A%%;

    }
    toolCount = written;

}

lastVKError.clear ();
return %%H%%CreateVulkanToolPropertiesArray (tools.data (), toolCount);
""",
    ),

    # ------------------------------------------------------------------
    # 2) vkCmdBindVertexBuffers2 - no feature dependency
    # ------------------------------------------------------------------
    dict(
        name="cmd_bind_vertex_buffers_2",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + CMD_PARAMS + [
            ("int", "firstBinding", "firstBinding"), ("value", "bindings", "bindings")],
        body="""
@PROC@
VkCommandBuffer commandBuffer = (VkCommandBuffer)(uintptr_t)CombineVulkanHandle (commandBufferHigh, commandBufferLow);
// 8 ints per binding: bufferHigh, bufferLow, offsetHigh, offsetLow, sizeHigh, sizeLow, strideHigh, strideLow
std::vector<int> packed = Get%%H%%VulkanIntVector (bindings);
if (!vkCmdBindVertexBuffers2 || !commandBuffer || packed.size () < 8) return false;

uint32_t bindingCount = (uint32_t)(packed.size () / 8);
std::vector<VkBuffer> buffers (bindingCount);
std::vector<VkDeviceSize> offsets (bindingCount);
std::vector<VkDeviceSize> sizes (bindingCount);
std::vector<VkDeviceSize> strides (bindingCount);
for (uint32_t i = 0; i < bindingCount; ++i) {

    int index = (int)(i * 8);
    buffers[i] = (VkBuffer)(uintptr_t)CombineVulkanHandle (packed[index], packed[index + 1]);
    offsets[i] = (VkDeviceSize)CombineVulkanHandle (packed[index + 2], packed[index + 3]);
    sizes[i] = (VkDeviceSize)CombineVulkanHandle (packed[index + 4], packed[index + 5]);
    strides[i] = (VkDeviceSize)CombineVulkanHandle (packed[index + 6], packed[index + 7]);

}

uint32_t firstSlot = (uint32_t)(firstBinding < 0 ? 0 : firstBinding);
vkCmdBindVertexBuffers2 (commandBuffer, firstSlot, bindingCount, buffers.data (), offsets.data (),
    sizes.data (), strides.data ());
lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkCmdBindVertexBuffers2")),
    ),

    # ------------------------------------------------------------------
    # 3-6) PrivateData - needs the privateData feature (id 45)
    # ------------------------------------------------------------------
    dict(
        name="create_private_data_slot",
        kind="obj",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + [("int", "flags", "flags")],
        body="""
@PROC@
VkPrivateDataSlotCreateInfo createInfo;
memset (&createInfo, 0, sizeof (createInfo));
createInfo.sType = VK_STRUCTURE_TYPE_PRIVATE_DATA_SLOT_CREATE_INFO;
createInfo.flags = (VkPrivateDataSlotCreateFlags)flags;

VkPrivateDataSlot slot = 0;
VkResult result = vkCreatePrivateDataSlot (device, &createInfo, 0, &slot);
if (result != VK_SUCCESS) {

    lastVKError = "vkCreatePrivateDataSlot failed";
    return %%N%%;

}

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue ((uint64_t)slot);
""".replace("@PROC@", get_proc("vkCreatePrivateDataSlot", ret_placeholder="%%N%%")),
    ),
    dict(
        name="destroy_private_data_slot",
        kind="void",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + [
            ("int", "slotHigh", "slotHigh"), ("int", "slotLow", "slotLow")],
        body="""
@PROC@
VkPrivateDataSlot slot = (VkPrivateDataSlot)(uintptr_t)CombineVulkanHandle (slotHigh, slotLow);
if (!vkDestroyPrivateDataSlot || !device || !slot) return;

vkDestroyPrivateDataSlot (device, slot, 0);
lastVKError.clear ();
""".replace("@PROC@", get_proc("vkDestroyPrivateDataSlot")),
    ),
    dict(
        name="set_private_data",
        kind="bool",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + [
            ("int", "objectType", "objectType"),
            ("int", "objectHandleHigh", "objectHandleHigh"), ("int", "objectHandleLow", "objectHandleLow"),
            ("int", "slotHigh", "slotHigh"), ("int", "slotLow", "slotLow"),
            ("int", "dataHigh", "dataHigh"), ("int", "dataLow", "dataLow")],
        body="""
@PROC@
VkPrivateDataSlot slot = (VkPrivateDataSlot)(uintptr_t)CombineVulkanHandle (slotHigh, slotLow);
if (!vkSetPrivateData || !device || !slot) return false;

uint64_t objectHandle = CombineVulkanHandle (objectHandleHigh, objectHandleLow);
uint64_t data = CombineVulkanHandle (dataHigh, dataLow);
VkResult result = vkSetPrivateData (device, (VkObjectType)objectType, objectHandle, slot, data);
if (result != VK_SUCCESS) {

    lastVKError = "vkSetPrivateData failed";
    return false;

}

lastVKError.clear ();
return true;
""".replace("@PROC@", get_proc("vkSetPrivateData")),
    ),
    dict(
        name="get_private_data",
        kind="obj",
        hdr="dev",
        params=INST_PARAMS + DEV_PARAMS + [
            ("int", "objectType", "objectType"),
            ("int", "objectHandleHigh", "objectHandleHigh"), ("int", "objectHandleLow", "objectHandleLow"),
            ("int", "slotHigh", "slotHigh"), ("int", "slotLow", "slotLow")],
        body="""
@PROC@
VkPrivateDataSlot slot = (VkPrivateDataSlot)(uintptr_t)CombineVulkanHandle (slotHigh, slotLow);
if (!vkGetPrivateData || !device || !slot) {

    lastVKError = "Missing Vulkan device or private data slot";
    return %%N%%;

}

uint64_t objectHandle = CombineVulkanHandle (objectHandleHigh, objectHandleLow);
uint64_t data = 0;
vkGetPrivateData (device, (VkObjectType)objectType, objectHandle, slot, &data);

lastVKError.clear ();
return %%H%%CreateVulkanHandleValue (data);
""".replace("@PROC@", get_proc("vkGetPrivateData")),
    ),
]


EXTRA_HELPERS = r"""
static value CreateVulkanToolPropertiesArray (const VkPhysicalDeviceToolProperties* tools, uint32_t count) {

    value result = alloc_array (count);
    for (uint32_t i = 0; i < count; ++i) {

        value entry = alloc_empty_object ();
        alloc_field (entry, val_id ("name"), alloc_string (tools[i].name));
        alloc_field (entry, val_id ("version"), alloc_string (tools[i].version));
        alloc_field (entry, val_id ("purposes"), alloc_int ((int)tools[i].purposes));
        alloc_field (entry, val_id ("description"), alloc_string (tools[i].description));
        alloc_field (entry, val_id ("layer"), alloc_string (tools[i].layer));
        val_array_set_i (result, i, entry);

    }
    return result;

}


static hl_varray* HLCreateVulkanToolPropertiesArray (const VkPhysicalDeviceToolProperties* tools, uint32_t count) {

    const int id_name = hl_hash_utf8 ("name");
    const int id_version = hl_hash_utf8 ("version");
    const int id_purposes = hl_hash_utf8 ("purposes");
    const int id_description = hl_hash_utf8 ("description");
    const int id_layer = hl_hash_utf8 ("layer");

    hl_varray* result = (hl_varray*)hl_alloc_array (&hlt_dynobj, count);
    vdynamic** data = hl_aptr (result, vdynamic*);
    for (uint32_t i = 0; i < count; ++i) {

        vdynamic* entry = (vdynamic*)hl_alloc_dynobj ();
        hl_dyn_setp (entry, id_name, &hlt_bytes,
            hl_copy_bytes ((const vbyte*)tools[i].name, (int)std::strlen (tools[i].name) + 1));
        hl_dyn_setp (entry, id_version, &hlt_bytes,
            hl_copy_bytes ((const vbyte*)tools[i].version, (int)std::strlen (tools[i].version) + 1));
        hl_dyn_seti (entry, id_purposes, &hlt_i32, (int)tools[i].purposes);
        hl_dyn_setp (entry, id_description, &hlt_bytes,
            hl_copy_bytes ((const vbyte*)tools[i].description, (int)std::strlen (tools[i].description) + 1));
        hl_dyn_setp (entry, id_layer, &hlt_bytes,
            hl_copy_bytes ((const vbyte*)tools[i].layer, (int)std::strlen (tools[i].layer) + 1));
        *data++ = entry;

    }
    return result;

}
"""
