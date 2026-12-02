#!/usr/bin/env python3
"""Generate a vk_batch module straight from vk.xml.

The hand-written batches (5-16) established the encoding conventions; this turns
them into rules so the remaining few hundred extension commands do not need to be
written one by one:

  * dispatchable AND non-dispatchable handles  -> (high, low) int pair
  * uint64_t / VkDeviceSize / VkDeviceAddress  -> (high, low) int pair
  * uint32_t / int32_t / VkBool32 / enums      -> one int
  * `const T*` struct pointer                  -> `value` carrying a flat int list,
                                                  expanded member by member (recursively)
  * void / VkResult return                     -> bool

Anything it cannot prove safe is REFUSED and reported with a reason, never guessed:
float/double params, strings, out-params, structs with pointer/union members, >16
parameters, instance-only commands, and unknown structure layouts.

Usage:
    python vk_gen_from_xml.py --extensions VK_KHR_a,VK_KHR_b --out vk_batch_ext.py
    python vk_gen_from_xml.py --extensions all-minus-vendor --plan-only
"""

import argparse
import collections
import importlib.util
import io
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))

SCALAR32 = {"uint8_t", "int8_t", "uint16_t", "int16_t", "uint32_t", "int32_t", "VkBool32",
            "VkSampleMask", "int", "unsigned int"}
SCALAR64 = {"uint64_t", "int64_t", "VkDeviceSize", "VkDeviceAddress", "DWORD", "LONG",
            "size_t", "HANDLE"}
UNSUPPORTED = {"double", "char", "void"}
# `float` rides inside the int list as its 4 raw bytes (memcpy in, VulkanFloatBits
# out): this project has no float-to-int CFFI channel, and a bit pattern round-trips
# exactly, which a decimal round trip would not.
FLOAT32 = {"float"}

VENDOR_EXCLUDE_HINT = re.compile(r"^VK_(ARM|INTEL|QCOM|FUCHSIA|AMDX|IMG|VALVE|SEC|VIV|QNX|JUICE|MVK|NN|OHOS|HUAWEI|GOOGLE|ANDROID|GGP|MSFT|SNP)_")


def elname(el):
    """Type names live on the element for <enum>/<struct>, but inside a <name>
    child for <handle>/<bitmask>/<basetype>/<define> in this registry."""
    return el.get("name") or (el.findtext("name") or "").strip()


def snake(name):
    """vkCmdBeginDebugUtilsLabelEXT -> cmd_begin_debug_utils_label_ext

    Acronym runs must survive as one token: a naive `(?=[A-Z])` split turns the
    EXT/KHR/NV suffixes into `_e_x_t`, which is both ugly and inconsistent with
    every hand-written binding in this project.
    """
    is_command = name.startswith("vk")
    base = name[2:] if (name.startswith("vk") or name.startswith("Vk")) else name
    s = base
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", s)          # aB   -> a_B
    s = re.sub(r"(?<=[a-z])(?=[A-Z]{2,})", "_", s)         # sEXT -> s_EXT
    s = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", s)        # ABc  -> A_Bc
    s = re.sub(r"(?<=[A-Za-z])(?=[0-9])", "_", s)          # Copy2 -> Copy_2
    s = re.sub(r"(?<=[0-9])(?=[A-Za-z])", "_", s)
    return s.lower() if is_command else s.upper()


class Registry(object):
    def __init__(self, xml_path):
        root = ET.parse(xml_path).getroot()
        self.root = root
        self.alias = {c.get("name"): c.get("alias")
                      for c in root.findall("commands/command") if c.get("alias")}
        self.commands = self._commands()
        self.structs = self._structs()
        self.enum_types = self._enum_types()
        self.handles = self._handles()
        self._macros = None          # #define table from vulkan_core.h, read on demand

    # ---------------- raw tables ----------------
    def _commands(self):
        out = {}
        for c in self.root.findall("commands/command"):
            proto = c.find("proto")
            if proto is None:
                continue          # pure alias (e.g. vkBindBufferMemory2KHR): resolved via canon()
            # this registry puts the name on <proto>, not on <command> (that one only
            # carries the `alias` attribute for the promoted spelling)
            name = c.get("name") or (proto.findtext("name") or "").strip()
            if not name:
                continue
            ret = (proto.findtext("type") or "").strip()
            params = []
            seen_params = set()
            for p in c.findall("param"):
                t = (p.findtext("type") or "").strip()
                pname = ":".join(p.itertext())
                pname = re.sub(r".*?(\w+)\s*$", r"\1", (p.findtext("name") or "").strip())
                # SDK 1.4.357 ships vkCreateSwapchainKHR / vkCreateSharedSwapchainsKHR
                # with one <param> duplicated (pCreateInfo / pCreateInfos) - a registry
                # typo the spec does not have. Keep the first occurrence, drop the rest,
                # or the CFFI signature gets the same parameter twice.
                if pname in seen_params:
                    continue
                seen_params.add(pname)
                full = "".join(p.itertext())
                is_ptr = "*" in full
                is_const = "const" in full.split(t)[0] if t in full else ("const" in full)
                arr = re.search(r"\[(\d+)\]", full)
                # len/altlen/optional: a pointer can borrow its length from another
                # parameter instead of a sibling `...Count` (vkCmdSetSampleMaskEXT sizes
                # pSampleMask as ceil(samples / 32)); dropping these attributes made the
                # length look underivable, which is what invited the by-value shortcut.
                params.append(dict(type=t, name=pname, ptr=is_ptr, const=is_const,
                                   array=int(arr.group(1)) if arr else None, raw=full,
                                   len=p.get("len"), altlen=p.get("altlen"),
                                   optional=p.get("optional")))
            out[name] = dict(return_type=ret, params=params)
        return out

    def _structs(self):
        out = {}
        for t in self.root.findall("types/type"):
            if t.get("category") != "struct":
                continue
            members = []
            for m in t.findall("member"):
                vals = m.get("values")
                mname = (m.findtext("name") or "").strip()
                mtype = (m.findtext("type") or "").strip()
                raw = "".join(m.itertext())
                # fixed-size members are spelled `float color[4]`: the subscript lives in
                # the tail text, NOT in <name> (which is just `color`) - reading only the
                # name silently gave every such member one slot instead of N.
                # The bound is not always numeric: `uint32_t presentMask[VK_MAX_DEVICE_GROUP_SIZE]`
                # and `uint8_t key[VK_MAX_PIPELINE_BINARY_KEY_SIZE_KHR]` use a macro. Missing
                # those made the array look like a scalar member, and encoding it emitted
                # `(int)member` - a pointer truncated to an int (MSVC C4311).
                arr = (re.search(r"\[(\d+)\]", mname) or re.search(r"\[(\d+)\]", raw)
                       or re.search(r"\[([A-Z][A-Z0-9_]*)\]", mname)
                       or re.search(r"\[([A-Z][A-Z0-9_]*)\]", raw))
                mname = re.sub(r"\[.*?\]", "", mname)
                members.append(dict(type=mtype, name=mname, raw=raw,
                                    ptr="*" in raw, const="const" in raw, enum=vals,
                                    # `void* const*` style members are pointer-to-pointer:
                                    # the star count tells the byte-buffer / array paths
                                    # apart from a single-level pointer they must refuse
                                    stars=raw.count("*"),
                                    array=arr.group(1) if arr else None,
                                    # `len="..."` names the member that carries this
                                    # pointer member's element count - the link that
                                    # makes a second-level array derivable at all
                                    len=m.get("len"), optional=m.get("optional")))
            out[t.get("name")] = members
        # SDK 1.4.357 also duplicates *members* in places (VkSwapchainCreateInfoKHR
        # ::oldSwapchain twice) - same registry-typo family as the duplicated
        # vkCreateSwapchainKHR parameters. Keep the first occurrence of each name.
        for sname in list(out.keys()):
            seen = set()
            deduped = []
            for m in out[sname]:
                if m["name"] in seen:
                    continue
                seen.add(m["name"])
                deduped.append(m)
            out[sname] = deduped
        return out

    def _enum_types(self):
        s = set()
        for t in self.root.findall("types/type"):
            if t.get("category") in ("enum", "bitmask"):
                if elname(t):
                    s.add(elname(t))
                for child in t.findall("type"):
                    s.add((child.text or "").strip())
                # companion *FlagBits -> *Flags
                nm = elname(t)
                if nm and not nm.endswith("Flags") and nm.endswith("FlagBits"):
                    s.add(nm.replace("FlagBits", "Flags"))
        return s

    def _handles(self):
        out = {}
        for t in self.root.findall("types/type"):
            if t.get("category") != "handle":
                continue
            m = re.search(r"VK_DEFINE(_NON_DISPATCHABLE)?_HANDLE\s*\(\s*(\w+)\s*\)", "".join(t.itertext()))
            if m:
                out[m.group(2)] = m.group(1) is None
            elif elname(t):
                out[elname(t)] = True
        return out

    # ---------------- expansion ----------------
    def is_handle(self, t):
        return t in self.handles

    def is_struct(self, t):
        return t in self.structs

    def slots_of(self, t):
        """int slots a scalar/handle of this type occupies; None = unsupported."""
        if t in SCALAR64 or self.is_handle(t):
            return 2
        if t in SCALAR32 or t in self.enum_types or t in FLOAT32:
            return 1
        return None

    def member_skip(self, m, sname=None, in_element=False):
        """Members that occupy no slot in the flat int list.

        - `pNext` is always NULL in this binding, like every hand-written batch.
        - a non-const `void*` is user data (`VkAllocationCallbacks::pUserData`); this
          project never passes one, so it stays NULL.
        - a `char*` string is carried by its own CFFI parameter (see `struct_extras`).
        - a **const** `void*` data member (VkPushConstantsInfo::pValues,
          VkDebugUtilsObjectTagInfoEXT::pTag, ...) is carried by its own Bytes CFFI
          parameter (see `struct_extras`): the C++ side derives the pointer from the
          Bytes, while a sibling size member (when one exists) still rides the flat
          int list, so the two stay in sync by the caller's discipline - same shape
          as the descriptorUpdateTemplate blob call.
        - a **const** pointer to a scalar/handle/struct whose element count is
          derivable (`len=` member, or a single element) is a *second-level array*:
          it rides its own flat-list CFFI parameter and the C++ side points the
          member at a std::vector built from it (see `struct_extras`).
        - the `len=` target member itself is dropped: its value is the parameter
          length, so the C++ side writes it back after decoding the array.

        Inside an array element (`in_element`) two things differ: a `void*` member is
        *not* skipped - it costs 2 slots carrying a byte offset into the array's base
        Bytes parameter - and a count member stays in the flat list because it is
        what the element's own array split is sized from.
        """
        if m["name"] == "pNext":
            return True
        if m["ptr"]:
            # a multi-star member (`void* const* pParams`, `const char* const*
            # ppEnabledExtensionNames`) is pointer-to-pointer: none of the channels
            # below can carry it, so it must fall through and be refused
            if m.get("stars", 1) != 1:
                return False
            if m["type"] == "char":
                return True
            if m["type"] in ("void", "void*") and m["name"] == "pUserData":
                # the one sanctioned opaque-pointer member; this project never
                # attaches user data, so it stays NULL (same as VkAllocationCallbacks)
                return True
            if m["type"] in ("void", "void*"):
                if in_element:
                    return False        # 2-slot byte offset, decoded by expand_struct
                return bool(m["const"])  # const void* -> own Bytes parameter
            if m["const"] and self._extras_capable(m):
                return True
            return False
        if not in_element and sname is not None and self._is_count_of(sname, m["name"]):
            return True
        return False

    def _extras_capable(self, m):
        """A const pointer member that can ride its own flat-list CFFI parameter."""
        t = m["type"]
        return self.slots_of(t) is not None or self.is_struct(t)

    def _is_count_of(self, sname, name):
        """True when `name` is the `len=` target of some pointer member of `sname`."""
        cached = getattr(self, "_count_members", None)
        if cached is None:
            cached = {}
            self._count_members = cached
        if sname not in cached:
            targets = set()
            for mm in self.structs[sname]:
                if mm["ptr"] and mm["const"] and mm.get("len"):
                    targets.add(mm["len"].split(",")[0].strip())
            cached[sname] = targets
        return name in cached[sname]

    def _len_member_of(self, m):
        """The count member this pointer member's length comes from, or None.

        vk.xml sometimes spells compound expressions (`len="latexmath:[2 x
        VK_UUID_SIZE]"`, `codeSize over 4`): only a plain identifier is
        machine-derivable. Anything else leaves the count in the flat int list,
        where the caller keeps it in sync - the emit must NOT write a member
        assignment for it, or C++ sees a member literally named `latexmath`.
        """
        ln = (m.get("len") or "").split(",")[0].strip()
        return ln if re.fullmatch(r"[A-Za-z_]\w*", ln) else None

    def struct_extras(self, sname, prefix="", depth=0):
        """Extra CFFI parameters a struct needs beyond its flat int list.

        Returns entries `dict(path, kind, ...)` where kind is

          * `"string"`       - a `char*` member (own Haxe String parameter)
          * `"bytes"`        - a struct-level `const void*` member (own Bytes parameter)
          * `"array"`        - a const pointer member with a derivable element count
                               (own flat-list parameter; `len_member` is the sibling
                               count member the C++ side writes back, `split_by` marks
                               an array that belongs to an element and is cut per
                               element from the element's own count member)
          * `"bytes_offset"` - a `void*` member *inside* an array element: 2 flat slots
                               carry a byte offset into the array's base Bytes

        Only non-array paths qualify at the top level (an array of structs cannot take
        one parameter per element), but an array's element type *is* walked so its own
        pointer members can be carried by parameters.
        """
        if depth > 3:
            raise ValueError("member nesting too deep in %s" % sname)
        entries = []
        in_element = depth > 0
        for m in self.structs[sname]:
            if m["name"] == "pNext":
                continue                  # always NULL, never a parameter
            path = prefix + "." + m["name"]
            if not self.member_skip(m, sname, in_element):
                if m["ptr"] and m["type"] in ("void", "void*") and in_element:
                    # inside an array element a void* is *not* skipped - it costs 2
                    # slots carrying a byte offset into the array's base Bytes
                    entries.append(dict(path=path, kind="bytes_offset", depth=depth))
                    continue
                if m["ptr"] or m["type"] in ("void", "void*"):
                    continue
                if self.is_struct(m["type"]) and not m["array"]:
                    entries.extend(self.struct_extras(m["type"], path, depth + 1))
                continue
            if m["ptr"] and m["type"] == "char":
                if in_element:
                    raise ValueError("string member inside an array element (%s)" % path)
                entries.append(dict(path=path, kind="string", depth=depth))
                continue
            if m["ptr"] and m["type"] in ("void", "void*"):
                if in_element:
                    entries.append(dict(path=path, kind="bytes_offset", depth=depth))
                elif m["const"]:
                    entries.append(dict(path=path, kind="bytes", depth=depth))
                continue
            if m["ptr"] and m["const"] and self._extras_capable(m):
                elem = m["type"]
                is_struct = self.is_struct(elem)
                entries.append(dict(path=path, kind="array", elem=elem, is_struct=is_struct,
                                    slots=(self.struct_slots(elem, in_element=True, include_stype=False) if is_struct
                                           else self.slots_of(elem)),
                                    len_member=self._len_member_of(m),
                                    split_by=None, depth=depth))
                if is_struct:
                    for sub in self.struct_extras(elem, path, depth + 1):
                        if sub["kind"] == "array":
                            # the element carries its own count member, so the array
                            # is cut per element instead of sized from a parameter list
                            sub["split_by"] = sub["len_member"]
                        entries.append(sub)
                continue
        return entries

    def extras_kind(self, sname, path):
        """"string" or "bytes" - what the CFFI parameter for a struct_extras path carries.

        The path walks nested value members; the leaf's pointer element type decides.
        """
        node = sname
        for part in path.strip(".").split("."):
            member = next(m for m in self.structs[node] if m["name"] == part)
            if member["type"] == "char":
                return "string"
            node = member["type"]
        return "bytes"

    def expand_struct(self, sname, var, base, idx, lines, depth=0, in_element=False, byte_base=None):
        """Emit member assignments for `sname var`, pulling ints from `base`[idx]. Returns new idx."""
        lines.append("%smemset (&%s, 0, sizeof (%s));" % ("\t" * depth, var, var))
        for m in self.structs[sname]:
            if self.member_skip(m, sname, in_element):
                continue                      # no slot: NULL, or set from its own parameter
            if m["ptr"] or m["type"] in ("void", "void*"):
                if m["type"] in ("void", "void*") and in_element:
                    # 2 slots carry a byte offset into the array's base Bytes parameter
                    target = "%s.%s" % (var, m["name"])
                    if byte_base:
                        lines.append("%s%s = (void*)(%s + (size_t)CombineVulkanHandle (%s[%d], %s[%d]));"
                                     % ("\t" * depth, target, byte_base, base, idx, base, idx + 1))
                    else:
                        lines.append("%s%s = 0;" % ("\t" * depth, target))
                    idx += 2
                    continue
                raise ValueError("pointer member %s.%s" % (sname, m["name"]))
            if m["name"] == "sType" and m["type"] == "VkStructureType":
                if not m["enum"]:
                    # without a registry `values` there is no constant to fill the
                    # member with - refuse rather than emit a struct the driver
                    # would reject (or worse, read garbage through)
                    raise ValueError("sType of %s has no `values` in the registry" % sname)
                lines.append("%s%s.sType = %s;" % ("\t" * depth, var, m["enum"]))
                continue
            if m["array"] and not m["array"].isdigit():
                # a macro-sized array can only be read element by element at run time, while
                # the flat index below is computed per member offset at generation time - so
                # the input path refuses it rather than emitting a wrong index
                raise ValueError("macro-sized array member %s.%s on the input path" % (sname, m["name"]))
            rep = self.member_rep(m)
            for r in range(rep):
                target = "%s.%s" % (var, m["name"]) if not m["array"] else "%s.%s[%d]" % (var, m["name"], r)
                n = self.slots_of(m["type"])
                if n is None:
                    if self.is_struct(m["type"]):
                        idx = self.expand_struct(m["type"], target, base, idx, lines, depth,
                                                 in_element, byte_base)
                        continue
                    raise ValueError("unsupported member type %s (%s.%s)" % (m["type"], sname, m["name"]))
                if m["type"] in FLOAT32:
                    # float: four raw bytes straight out of the int list
                    lines.append("%smemcpy (&%s, &%s[%d], sizeof (%s));"
                                 % ("\t" * depth, target, base, idx, target))
                    idx += 1
                    continue
                if n == 2:
                    lines.append("%s%s = (%s)CombineVulkanHandle (%s[%d], %s[%d]);"
                                 % ("\t" * depth, target, m["type"], base, idx, base, idx + 1))
                    idx += 2
                else:
                    cast = "" if m["type"] in ("uint32_t", "int32_t") else "(%s)" % m["type"]
                    lines.append("%s%s = %s%s[%d];" % ("\t" * depth, target, cast, base, idx))
                    idx += 1
        return idx

    def macro_value(self, name):
        """Numeric value of a `#define` from vulkan_core.h.

        vk.xml carries no macro values, but a macro-sized member still needs a slot count
        for the flat list, so the header is the only authority.
        """
        if self._macros is None:
            self._macros = {}
            header = os.path.join(os.environ.get("VULKAN_SDK", r"C:\VulkanSDK\1.4.357.0"),
                                  "Include", "vulkan", "vulkan_core.h")
            if os.path.exists(header):
                for line in io.open(header, encoding="utf-8-sig", errors="replace"):
                    m = re.match(r"\s*#define\s+([A-Z][A-Z0-9_]*)\s+\(?\s*(\d+)\s*[uUlL]*\s*\)?\s*$", line)
                    if m:
                        self._macros[m.group(1)] = int(m.group(2))
        if name not in self._macros:
            raise ValueError("array bound %s is not a numeric #define in vulkan_core.h" % name)
        return self._macros[name]

    def check_output_struct(self, sname, depth=0):
        """Out structs have no pUserData exemption: the driver WRITES through every
        pointer member (VkCheckpointDataNV::pCheckpointMarker,
        VkHostAddressRangeEXT::address), so a silently-NULLed member means the
        driver writes to NULL. Refuse instead.
        """
        if depth > 3:
            return
        for m in self.structs.get(sname, []):
            if m["name"] == "pNext":
                continue
            if m["ptr"]:
                raise ValueError("pointer member %s.%s is a driver write target on the output path"
                                 % (sname, m["name"]))
            if self.is_struct(m["type"]):
                self.check_output_struct(m["type"], depth + 1)

    def member_rep(self, m):
        """Element count of one member: 1 for a plain scalar, N for `type name[N]`."""
        if not m["array"]:
            return 1
        if m["array"].isdigit():
            return int(m["array"])
        return self.macro_value(m["array"])

    def struct_slots(self, sname, in_element=False, include_stype=True):
        """Flat-list slot count for `sname`.

        `include_stype=False` is the *input* convention: the sType member is filled
        by the C++ side from the registry `values` (or refused), so it occupies no
        slot in the caller's flat list - this is what the hand-written bindings and
        every real-machine-verified generated command use (17 ints for VkImageCopy2,
        not 18). The output path keeps sType counted: there the list is *produced*
        by encode_struct, whose shape must not change behind existing commands.
        """
        total = 0
        for m in self.structs[sname]:
            if not include_stype and m["name"] == "sType" and m["type"] == "VkStructureType":
                continue
            if self.member_skip(m, sname, in_element):
                continue
            if m["ptr"]:
                if m["type"] in ("void", "void*") and in_element:
                    total += 2                 # byte offset into the array's base Bytes
                    continue
                raise ValueError("pointer member %s.%s" % (sname, m["name"]))
            rep = self.member_rep(m)
            n = self.slots_of(m["type"])
            if n is None:
                if not self.is_struct(m["type"]):
                    # union / funcpointer / unresolved: refuse instead of silently
                    # counting 0 slots, which would shift every later member
                    raise ValueError("unsupported member type %s (%s.%s)" % (m["type"], sname, m["name"]))
                n = self.struct_slots(m["type"], in_element)
            total += rep * n
        return total


    def encode_struct(self, sname, var, lines, indent="", in_element=False):
        """Reverse of expand_struct: reproduce one struct value as flat ints.

        Appends `outData.push_back (...)` lines. Mirrors expand_struct member by
        member so the two directions cannot drift apart - and it refuses exactly the
        same member types, which is what keeps a decoded struct and an encoded struct
        the same shape.
        """
        for m in self.structs[sname]:
            if self.member_skip(m, sname, in_element):
                continue
            if m["ptr"] or m["type"] in ("void", "void*"):
                if m["type"] in ("void", "void*") and in_element:
                    # element-level byte offset: round-trips as two zero slots (the
                    # driver never rewrites a host pointer it was handed)
                    lines.append("%soutData.push_back (0);" % indent)
                    lines.append("%soutData.push_back (0);" % indent)
                    continue
                raise ValueError("pointer member %s.%s" % (sname, m["name"]))
            if m["array"] and not m["array"].isdigit():
                # macro-sized array (`uint32_t presentMask[VK_MAX_DEVICE_GROUP_SIZE]`): emit a
                # loop over the #define. Treating it as a scalar member is what produced
                # `outData.push_back ((int)value.presentMask)` - a pointer truncated to int.
                n = self.slots_of(m["type"])
                if n is None:
                    raise ValueError("unsupported member type %s (%s.%s)" % (m["type"], sname, m["name"]))
                if n != 1:
                    raise ValueError("macro-sized array of %d slots (%s.%s) is not automated"
                                     % (n, sname, m["name"]))
                lines.append("%sfor (int i = 0; i < (int)%s; ++i) {" % (indent, m["array"]))
                lines.append("")
                if m["type"] in FLOAT32:
                    lines.append("%s\toutData.push_back (VulkanFloatBits (%s.%s[i]));"
                                 % (indent, var, m["name"]))
                else:
                    lines.append("%s\toutData.push_back ((int)%s.%s[i]);" % (indent, var, m["name"]))
                lines.append("")
                lines.append("%s}" % indent)
                continue
            rep = self.member_rep(m)
            for r in range(rep):
                target = "%s.%s" % (var, m["name"]) if not m["array"] else "%s.%s[%d]" % (var, m["name"], r)
                n = self.slots_of(m["type"])
                if n is None:
                    if self.is_struct(m["type"]):
                        self.encode_struct(m["type"], target, lines, indent, in_element)
                        continue
                    raise ValueError("unsupported member type %s (%s.%s)" % (m["type"], sname, m["name"]))
                if m["type"] in FLOAT32:
                    lines.append("%soutData.push_back (VulkanFloatBits (%s));" % (indent, target))
                    continue
                if n == 2:
                    for expr in split64(target, self.is_handle(m["type"])):
                        lines.append("%soutData.push_back (%s);" % (indent, expr))
                else:
                    lines.append("%soutData.push_back ((int)%s);" % (indent, target))


LEN_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
LEN_OK_RE = re.compile(r"^[0-9A-Za-z_ +\-*/()]+$")


def derive_length(ps, p, index):
    r"""Element count expression for a pointer that has no sibling count parameter.

    Returns (expression|None, refusal reason|None). None without a reason means "one
    element", which is the ordinary "pointer to a single value" case.

    The registry's `altlen` is the machine-readable spelling (`(samples + 31) / 32`);
    the `len` attribute is often a LaTeX blob (`latexmath:[\lceil{...}`) that cannot be
    evaluated, so a pointer carrying only that is refused rather than guessed - guessing
    a length is how a driver ends up reading past our buffer.
    """
    expr = p.get("altlen") or p.get("len")
    if not expr:
        return None, None
    if p.get("altlen") is None and not LEN_OK_RE.match(expr):
        return None, "len=%r is not evaluable" % expr[:40]
    if not LEN_OK_RE.match(expr):
        return None, "altlen=%r is not evaluable" % expr[:40]

    names = {q["name"]: q for q in ps}
    unknown = sorted({i for i in LEN_IDENT_RE.findall(expr) if i not in names})
    if unknown:
        return None, "references %s" % ", ".join(unknown[:3])
    if not LEN_IDENT_RE.search(expr):
        return None, "no parameter in %r" % expr[:40]

    # the referenced values are plain ints in the CFFI signature already, except
    # 64-bit ones, which arrive split and are `Combine`d into a local of the same name
    body = LEN_IDENT_RE.sub(lambda m: "((uint64_t)%s)" % m.group(0) if
                            ps[[q["name"] for q in ps].index(m.group(0))]["type"] in SCALAR64
                            else "(%s)" % m.group(0), expr)
    return body, None


def plan_command(reg, cname):
    """Decide whether one command can be auto-generated, and in what shape.

    Returns (ok, reason, meta). `ops` mirrors the Vulkan parameter order exactly:
    argument order is part of the ABI, and commands like
    vkBuildAccelerationStructuresKHR(deferredOperation, device, ...) put another
    dispatch handle in front of `device`, so handles are never hoisted.
    """
    if cname not in reg.commands:
        return False, "not in registry", None
    c = reg.commands[cname]
    ps = c["params"]
    types = [p["type"] for p in ps]

    if "VkDevice" in types or "VkCommandBuffer" in types or "VkQueue" in types:
        scope = "dev"
    elif "VkPhysicalDevice" in types:
        scope = "inst"
    elif "VkInstance" in types:
        scope = "instance"          # create/destroy surface + debug messenger
    else:
        return False, "no instance/device/command-buffer/queue/physical-device scope", None

    ret = c["return_type"]
    rkind = None                    # None -> bool
    if ret in ("void", "VkResult"):
        pass
    elif ret == "VkBool32":
        rkind = "bool32"
    elif ret in SCALAR32:
        rkind = "scalar"            # returned as a one-element int array
    elif ret in SCALAR64 or reg.is_handle(ret):
        rkind = "obj"
    else:
        return False, "return type %s not automated" % ret, None

    ops = []
    for i, p in enumerate(ps):
        t, n = p["type"], p["name"]
        if t in ("VkInstance", "VkDevice", "VkPhysicalDevice", "VkCommandBuffer", "VkQueue"):
            ops.append(dict(kind="handle_arg", type=t, name=n))
            continue

        # The project never passes allocators - every hand-written create_* call site
        # uses `0` - so the parameter is dropped instead of being modelled.
        if t == "VkAllocationCallbacks":
            ops.append(dict(kind="ignore", type=t, name=n))
            continue

        if p["array"]:
            elem = reg.slots_of(t)
            if elem is None:
                return False, "by-value array of unsupported type %s (%s)" % (t, n), None
            for r in range(p["array"]):
                # one CFFI parameter per element, but the *call* still gets a single
                # argument: a by-value array decays to a pointer in C
                ops.append(dict(kind="scalar", type=t, name="%s%d" % (n, r), slots=elem,
                                byval_group=n, byval_index=r, byval_len=p["array"]))
            continue

        if p["ptr"]:
            if t == "char" and p["const"]:
                ops.append(dict(kind="string", type=t, name=n))
                continue
            if t == "void" and p["const"]:
                # byte buffer (`const void* pData`). When the XML `len` attribute names
                # a parameter carrying the byte size, that parameter is folded into the
                # Bytes argument below (kind len_of_bytes) - one Bytes yields both
                # pointer and length, so the two cannot disagree. Without a len link
                # (template-driven data: vkUpdateDescriptorSetWithTemplate,
                # vkCmdPushDescriptorSetWithTemplate) only the pointer is passed - the
                # driver's read size comes from the descriptor update template layout,
                # which is exactly how the hand-written binding is used today.
                len_name = (p.get("len") or "").split(",")[0].strip()
                lens = [q for q in ps if q is not p and q["name"] == len_name
                        and not q["ptr"] and q["type"] in (SCALAR32 | SCALAR64)]
                op = dict(kind="bytes", type="void", name=n)
                if lens:
                    op["len_name"] = len_name
                    op["len_type"] = lens[0]["type"]
                ops.append(op)
                continue
            if t == "void":
                # `void** ppData` is an out address (vkMapMemory2): the driver stores
                # a 64-bit pointer through it, carried back as two flat slots
                if p["raw"].count("*") >= 2 and not p["const"]:
                    ops.append(dict(kind="out_scalar", type="void*", name=n, slots=2))
                    continue
                return False, "void pointer %s (not a derivable out address)" % n, None
            if t == "char":
                return False, "char pointer %s" % n, None
            elem_struct = reg.is_struct(t)
            if elem_struct:
                try:
                    slots = reg.struct_slots(t, include_stype=False)
                    if not p["const"]:
                        # the driver writes through pointer members of out structs
                        reg.check_output_struct(t)
                except ValueError as e:
                    return False, "struct %s: %s" % (t, e), None
                if slots == 0 and not reg.struct_extras(t):
                    # zero flat slots is fine when every member rides its own
                    # parameter (pure second-level-array structs like
                    # VkRenderingAttachmentLocationInfo); empty otherwise
                    return False, "struct %s has no flat members" % t, None
            else:
                slots = reg.slots_of(t)
                if slots is None:
                    return False, "unsupported pointer target %s (%s)" % (n, t), None

            # length link: either a plain `uint32_t xxxCount` (in) or the classic
            # two-call `uint32_t* pXxxCount` (out). Anything else - a count hiding
            # inside another struct - is not derivable and must be refused.
            count = None
            for prev in reversed(ps[:i]):
                if prev["type"] not in SCALAR32 or prev["type"] == "VkBool32":
                    continue
                if prev["ptr"] and prev["const"]:
                    continue
                if prev["name"].lower().endswith("count"):
                    count = prev["name"]
                    break

            if not p["const"]:
                if count:
                    # canonical `uint32_t* pCount, T* pArray`: the capacity is the flat
                    # list length and the driver lowers pCount to what it wrote
                    ops.append(dict(kind="out_array", type=t, name=n, slots=slots, count=count))
                    continue
                if elem_struct:
                    # One element of storage. Only safe when the driver writes exactly
                    # one - if another out pointer already appeared, this one is most
                    # likely an array sized from inside it, and we would overflow our
                    # own buffer. Refuse rather than guess.
                    for prev in ps[:i]:
                        if prev["ptr"] and not prev["const"] and prev["name"] != n:
                            return False, "out struct %s has no length link (overflow risk)" % n, None
                    ops.append(dict(kind="out_struct", type=t, name=n, slots=slots))
                    continue
                ops.append(dict(kind="out_scalar", type=t, name=n, slots=slots))
                continue

            if elem_struct:
                op = dict(kind="struct_array" if count else "struct", type=t, name=n,
                          slots=slots, count=count)
                try:
                    entries = reg.struct_extras(t)
                except ValueError as e:
                    return False, "struct %s: %s" % (t, e), None
                if count:
                    # the entries describe the *element* type here, so each array
                    # member is sized by the element's own count member
                    for e in entries:
                        if e["kind"] == "array" and e["len_member"]:
                            e["split_by"] = e["len_member"]
                if count and entries:
                    # an array of structs cannot take one parameter per element - only
                    # its own *array* members can ride along, as one parameter shared
                    # by every element and cut per element from the element's count
                    # member (VkWriteDescriptorSet::descriptorCount). Anything else
                    # would silently stay NULL: exactly the bug class behind the 14
                    # dropped commands.
                    bad = [e for e in entries if e["kind"] != "array" or not e.get("split_by")]
                    if bad:
                        return False, ("struct array %s[%s] has per-element members (%s)"
                                       % (t, count, ", ".join(sorted({e["kind"] for e in bad})))), None
                if entries:
                    op["extras"] = entries
                ops.append(op)
                for e in op.get("extras", []):
                    if e["kind"] == "bytes_offset":
                        continue          # folded into its array's 2-slot offsets
                    nm = e["path"].strip(".").replace(".", "_")
                    o2 = dict(kind=("array_member" if e["kind"] == "array" else e["kind"]),
                              type=(e["elem"] if e["kind"] == "array" else "void"),
                              name=nm, path=e["path"], entry=e)
                    if count:
                        # the element decode happens in the struct_array loop itself,
                        # so this op only declares the vector + cut cursor
                        o2["element_of_param"] = True
                        e["element_of_param"] = True
                    if e["kind"] == "string":
                        o2["type"] = "char"
                    elif e["kind"] == "bytes":
                        o2["type"] = "void"
                    else:                            # second-level array
                        o2["type"] = e["elem"]
                        o2["slots"] = e["slots"]
                        kids = [x for x in entries if x["kind"] == "bytes_offset"
                                and x["path"].startswith(e["path"] + ".")]
                        if kids:
                            # element-level void* members need a base Bytes to offset into
                            e["base_name"] = nm + "HostData"
                            o2["base_name"] = e["base_name"]
                            ops.append(o2)
                            ops.append(dict(kind="bytes_base", type="void", name=e["base_name"],
                                            array_path=e["path"], entry=e))
                            continue
                    ops.append(o2)
            else:
                # A pointer is never passed by value: without a sibling count the storage
                # is one element (the driver reads one) unless the parameter carries a
                # derivable length expression - see derive_length below.
                op = dict(kind="scalar_array", type=t, name=n, slots=slots, count=count)
                if not count:
                    expr, why = derive_length(ps, p, i)
                    if why:
                        return False, "pointer %s has no usable length (%s)" % (n, why), None
                    op["count_expr"] = expr
                ops.append(op)
            continue

        nslots = reg.slots_of(t)
        if nslots is None:
            return False, "unsupported scalar type %s (%s)" % (t, n), None
        ops.append(dict(kind="scalar", type=t, name=n, slots=nslots))

    # byte buffers: fold the length parameter's own op. It keeps its slot in the
    # *call* argument order (the driver still takes the size as a parameter) but
    # leaves the CFFI signature - build() emits the length from the Bytes instead.
    for o in ops:
        if o["kind"] == "bytes" and o.get("len_name"):
            match = [q for q in ops if q["kind"] == "scalar" and not q.get("byval_group")
                     and q["name"] == o["len_name"]]
            if not match:
                return False, "len %s of %s has no scalar op to fold" % (o["len_name"], o["name"]), None
            match[0]["kind"] = "len_of_bytes"
            match[0]["len_type"] = o["len_type"]
            match[0]["bytes_name"] = o["name"]

    # ---- parameter budget: vk_gen emits DEFINE_PRIME(argc), argc = params + 1 ----
    np = 2                                              # instanceHigh / instanceLow
    if scope == "dev":
        np += 2
    elif scope == "inst":
        np += 2                                         # physicalDeviceHigh / Low
    for o in ops:
        k = o["kind"]
        if k == "handle_arg":
            if o["type"] in ("VkCommandBuffer", "VkQueue"):
                np += 2
        elif k == "scalar":
            np += o["slots"]
        elif k == "len_of_bytes" or k == "out_scalar" or k == "ignore":
            np += 0                                     # folded into the Bytes / implied
        elif k == "string" or k == "bytes":
            np += 1
        else:
            np += 1                                     # one `value` for the struct/array
    if np > 15:
        return False, "would need %d+1 CFFI arguments (DEFINE_PRIME16 limit)" % np, None

    # ---- invariants: they encode the two mistakes that reached a compiler ----------
    # (a) a pointer parameter must never be emitted as a by-value int (C2664)
    by_value = {o["name"] for o in ops
                if o["kind"] == "scalar" and "byval_group" not in o}
    for p in ps:
        if p["ptr"] and p["type"] not in ("void", "char") and not reg.is_struct(p["type"]):
            if p["name"] in by_value:
                raise SystemExit("%s: pointer %s planned as a by-value scalar"
                                 % (cname, p["name"]))
    # (b) every pointer parameter must reach the call as an address-like expression
    for o in ops:
        if o["kind"] in ("scalar_array", "struct", "struct_array", "out_array", "out_struct"):
            if not o.get("slots"):
                # a struct whose *entire* flat list is empty is legitimate when every
                # member rides its own parameter (pure second-level-array structs);
                # anything else would silently decode nothing
                if not (o["kind"] in ("struct", "struct_array") and o.get("extras")):
                    raise SystemExit("%s: %s has no slots" % (cname, o["name"]))

    return True, "", dict(command=c, ops=ops, scope=scope, rkind=rkind)


# --------------------------------------------------------------------------
# emission
# --------------------------------------------------------------------------

EXTRA_HELPERS = """
\tstatic value CreateVulkanIntVectorValue (const std::vector<int>& values) {

\t\tvalue result = alloc_array ((int)values.size ());
\t\tfor (size_t i = 0; i < values.size (); ++i) {

\t\t\t// hxcpp stores boxed values in a Haxe Array, so an int has to be allocated
\t\t\tval_array_set_i (result, (int)i, alloc_int (values[i]));

\t\t}

\t\treturn result;

\t}


\t// out-parameter commands hand back one flat int list instead of many out objects:
\t// every query keeps the same shape on the Haxe side, and a count that the driver
\t// lowered is simply the first int of the returned list.
\tstatic hl_varray* HLCreateVulkanIntVectorValue (const std::vector<int>& values) {

\t\thl_varray* result = (hl_varray*)hl_alloc_array (&hlt_i32, (int)values.size ());
\t\tint* data = hl_aptr (result, int);
\t\tfor (size_t i = 0; i < values.size (); ++i) {

\t\t\tdata[i] = values[i];

\t\t}

\t\treturn result;

\t}


\t// `float` has no direct CFFI channel in this project's subset, so it travels as its
\t// four raw bytes inside the int list - a bit pattern round-trips exactly, a decimal
\t// conversion does not.
\tstatic float VulkanIntFloat (int bits) {

\t\tfloat value = 0;
\t\tmemcpy (&value, &bits, sizeof (value));
\t\treturn value;

\t}


\tstatic int VulkanFloatBits (float value) {

\t\tint bits = 0;
\t\tmemcpy (&bits, &value, sizeof (bits));
\t\treturn bits;

\t}


\tstatic const char* GetVulkanString (HxString value) {

\t\treturn value.c_str () ? hxs_utf8 (value, nullptr) : 0;

\t}


\tstatic const char* GetHLVulkanString (hl_vstring* value) {

\t\treturn value ? (const char*)hl_to_utf8 ((const uchar*)value->bytes) : 0;

\t}

"""

OK_RESULTS = ("VK_SUCCESS", "VK_INCOMPLETE", "VK_SUBOPTIMAL_KHR", "VK_TIMEOUT", "VK_NOT_READY")


def split64(expr, is_handle):
    """Two int expressions reproducing a 64-bit value, low word first."""
    u = ("(uint64_t)(uintptr_t)(%s)" % expr) if is_handle else ("(uint64_t)(%s)" % expr)
    return ["(int)(uint32_t)(%s)" % u, "(int)(uint32_t)((%s) >> 32)" % u]


def build(cname, meta, reg):
    """Emit one FUNCS entry: CFFI parameters plus one body shared by neko and HL.

    Argument order follows the Vulkan prototype exactly (handles included), because
    that order is the ABI. Anything the generator cannot prove safe stays refused.

    Placeholder tokens (__NULL__ / __ARR__ / __HINT__) are turned into the real
    `%%N%%` / `%%A%%` / `%%H%%` markers at the very end: running `%`-formatting over a
    string that already contains `%%` silently eats half of it (learned in batch 14).
    """
    ops = meta["ops"]
    scope = meta["scope"]
    rkind = meta["rkind"]
    has_out = any(o["kind"].startswith("out_") for o in ops)

    if has_out or rkind == "scalar":
        ret_kind, fail = "array", "__ARR__"
    elif rkind == "obj":
        ret_kind, fail = "obj", "__NULL__"
    else:
        ret_kind, fail = "bool", "false"

    count_owner = {}
    for o in ops:
        if o.get("count"):
            count_owner[o["count"]] = o
    byname = {o["name"]: o for o in ops}
    # an out-scalar used as an array length carries no parameter of its own
    folded = {o["name"] for o in ops
              if o["kind"] == "out_scalar" and o["name"] in count_owner}

    params = [("int", "instanceHigh", "instanceHigh"), ("int", "instanceLow", "instanceLow")]
    if scope == "dev":
        params += [("int", "deviceHigh", "deviceHigh"), ("int", "deviceLow", "deviceLow")]
    elif scope == "inst":
        params += [("int", "physicalDeviceHigh", "physicalDeviceHigh"),
                   ("int", "physicalDeviceLow", "physicalDeviceLow")]

    body = []
    body.append("PFN_%s %s =" % (cname, cname))
    if scope == "dev":
        body.append('    (PFN_%s)GetManagedVulkanDeviceProc (targetWindow, instance, device, "%s");' % (cname, cname))
    else:
        body.append('    (PFN_%s)vkGetInstanceProcAddr (instance, "%s");' % (cname, cname))
    body.append("if (!%s) {" % cname)
    body.append("")
    body.append('    lastVKError = "%s is unavailable";' % cname)
    body.append("    return %s;" % fail)
    body.append("")
    body.append("}")
    body.append("__HOISTED__")
    if has_out:
        body.append("std::vector<int> outData;")

    args = []
    out = []
    used = set()

    def uniq(base):
        name, i = base, 2
        while name in used:
            name = "%s%d" % (base, i)
            i += 1
        used.add(name)
        return name

    def from_int(t, expr):
        """int list entry -> declared C++ value of type t."""
        if t in FLOAT32:
            return "VulkanIntFloat (%s)" % expr
        if t in ("uint32_t", "int32_t", "int"):
            return expr
        return "(%s)%s" % (t, expr)

    def to_int(expr, t):
        """declared C++ value -> int list entry."""
        if t in FLOAT32:
            return "VulkanFloatBits (%s)" % expr
        return "(int)(%s)" % expr

    # String members carry their own parameter. The struct op is emitted before its
    # string ops (that is the Vulkan parameter order), so the declarations have to be
    # hoisted above it - otherwise the assignment below would reference a variable that
    # is only declared further down.
    extra_local = {}
    hoisted = []
    for o in ops:
        if o["kind"] == "string":
            o["_local"] = uniq(o["name"] + "Text")
            if o.get("path"):
                extra_local[o["path"]] = o["_local"]
            hoisted.append("const char* %s = Get__HINT__VulkanString (%s);" % (o["_local"], o["name"]))
    for o in ops:
        if o["kind"] == "bytes" and o.get("path"):
            # struct member: the pointer is assigned into the struct below via
            # extra_local, so the unpack must happen above the struct decode;
            # pointer-only (the sibling size member rides the flat int list)
            hoisted.append("%%BPDECL:{}%%".format(o["name"]))
            extra_local[o["path"]] = "%%BPTR:{}%%".format(o["name"])
        # command-level bytes unpack at their own position in the build loop (below)
    for o in ops:
        if o["kind"] == "bytes_base":
            # the base buffer element-level `void*` members offset into
            extra_local["!base:" + o["name"]] = "%%BPTR:{}%%".format(o["name"])
            hoisted.append("%%BDECL:{}%%".format(o["name"]))
    # ---- second-level array members: their own flat list -> std::vector ----
    array_ops = [o for o in ops if o["kind"] == "array_member"]
    array_ops_var = {}
    if array_ops:
        # pass 1: declare every vector first - an element's split code below may
        # reference a deeper vector, so all declarations must precede all loops
        for o in array_ops:
            e = o["entry"]
            var = uniq(re.sub(r"[^A-Za-z0-9_]", "", e["elem"]) + "Items")
            o["_var"] = var
            array_ops_var[o["path"]] = var
            hoisted.append("std::vector<int> packed%s = Get__HINT__VulkanIntVector (%s);" % (var, o["name"]))
            hoisted.append("std::vector<%s> %sStorage (packed%s.size () / %d);" % (e["elem"], var, var, e["slots"]))
            if e.get("split_by"):
                hoisted.append("size_t %sCursor = 0;" % var)
        # pass 2: decode each element, then cut the child arrays this element owns
        for o in array_ops:
            if o.get("element_of_param"):
                continue          # the struct_array loop decodes and cuts this one
            e = o["entry"]
            var = o["_var"]
            base = ("%%BPTR:{}%%".format(e["base_name"])) if e.get("base_name") else None
            hoisted.append("for (uint32_t i = 0; i < %sStorage.size (); ++i) {" % var)
            hoisted.append("")
            hoisted.append("    int index = (int)(i * %d);" % e["slots"])
            hoisted.append("")
            lines = []
            if e["is_struct"]:
                reg.expand_struct(e["elem"], "%sStorage[i]" % var, "packed%s" % var, 0, lines,
                                  depth=1, in_element=True, byte_base=base)
            elif e["slots"] == 2:
                lines.append("\t%sStorage[i] = (%s)CombineVulkanHandle (packed%s[0], packed%s[1]);"
                             % (var, e["elem"], var, var))
            else:
                lines.append("\t%sStorage[i] = %s;" % (var, from_int(e["elem"], "packed%s[0]" % var)))
            for ln in lines:
                ln = re.sub(r"packed%s\[(\d+)\]" % var,
                            lambda m: "packed%s[index]" % var if m.group(1) == "0"
                            else "packed%s[index + %s]" % (var, m.group(1)), ln)
                hoisted.append(ln)
            for child in [x for x in array_ops if x["path"].startswith(e["path"] + ".")]:
                cvar = child["_var"]
                # the child path is prefixed with the parent's, but this code runs
                # inside the element loop - so address the member relative to it
                rel = child["path"][len(e["path"]):]
                if child["entry"].get("split_by"):
                    # cut this element's slice out of the shared child vector, sized
                    # from the element's own count member (VkWriteDescriptorSet
                    # ::descriptorCount for pImageInfo/pBufferInfo/pTexelBufferView)
                    ln = uniq("count")
                    hoisted.append("    uint32_t %s = %sStorage[i].%s;"
                                   % (ln, var, child["entry"]["split_by"]))
                    hoisted.append("    %sStorage[i]%s = %s ? %sStorage.data () + %sCursor : 0;"
                                   % (var, rel, ln, cvar, cvar))
                    hoisted.append("    %sCursor += %s;" % (cvar, ln))
                else:
                    hoisted.append("    %sStorage[i]%s = %sStorage.data ();" % (var, rel, cvar))
            hoisted.append("")
            hoisted.append("}")
    at = body.index("__HOISTED__")
    body[at:at + 1] = hoisted

    count_declared = {}

    def count_for(o, var, size_expr):
        """Declare the length this array is passed with; return the call argument.

        A count can be shared by several arrays (`vkGetCalibratedTimestampsKHR` passes
        `timestampCount` three times), so the local is declared once and later arrays
        only tighten it - redeclaring would not compile, and skipping the tightening
        would hand the driver a length longer than some buffer.
        """
        cname_ = o.get("count")
        if not cname_:
            local = uniq(var + "Count")
            body.append("uint32_t %s = (uint32_t)(%s);" % (local, size_expr))
            o["_count_local"] = local
            return local
        local = cname_ + "Clamped"
        first = cname_ not in count_declared
        if cname_ in folded:
            # out length: capacity comes from the flat list, the driver may lower it
            if first:
                body.append("uint32_t %s = (uint32_t)(%s);" % (local, size_expr))
                count_declared[cname_] = "out"
            o["_count_local"] = local
            return "&%s" % local
        if first:
            body.append("uint32_t %s = (uint32_t)%sIn;" % (local, cname_))
            count_declared[cname_] = "in"
        body.append("if (%s > (%s)) %s = (uint32_t)(%s);" % (local, size_expr, local, size_expr))
        o["_count_local"] = local
        return local

    for o in ops:
        k, t, n = o["kind"], o["type"], o["name"]

        if k == "handle_arg":
            if t == "VkInstance":
                args.append("instance")
            elif t == "VkDevice":
                args.append("device")
            elif t == "VkPhysicalDevice":
                args.append("physicalDevice")
            else:
                params += [("int", n + "High", n + "High"), ("int", n + "Low", n + "Low")]
                body.append("%s %s = (%s)(uintptr_t)CombineVulkanHandle (%sHigh, %sLow);" % (t, n, t, n, n))
                args.append(n)
            continue

        if k == "ignore":
            args.append("0")
            continue

        if k == "string":
            # declaration is hoisted above (see `hoisted`). A *command-level* string is a
            # real Vulkan argument; a struct *member* string is not - it was already
            # assigned into the struct, and appending it here gave the call one argument
            # too many (C2197 on vkCmdBeginDebugUtilsLabelEXT).
            params.append(("HxString", n, n))
            if not o.get("path"):
                args.append(o["_local"])
            continue

        if k == "bytes":
            # one Bytes argument carries pointer + length (see BYTES_EXPR in vk_gen).
            # A *command-level* buffer is a real Vulkan argument; a struct *member*
            # buffer was already assigned into the struct via extra_local.
            params.append(("bytes", n, n))
            if o.get("path"):
                pass
            else:
                body.append("%%BDECL:{}%%".format(n))
                args.append("%%BPTR:{}%%".format(n))
            continue

        if k == "len_of_bytes":
            # folded length: keeps the call-argument slot, but the value is derived
            # from the Bytes instead of being a CFFI parameter of its own
            args.append("({})%%BLEN:{}%%".format(o["len_type"], o["bytes_name"]))
            continue

        if k == "array_member":
            # second-level array member: one flat-list parameter, decoded into the
            # hoisted std::vector the struct member is pointed at
            params.append(("value", n, n))
            continue

        if k == "bytes_base":
            # base buffer for element-level void* offsets (hoisted %%BDECL%%)
            params.append(("bytes", n, n))
            continue

        if k == "scalar":
            if o.get("byval_group"):
                params.append(("int", n, n))
                if o["byval_index"] == 0:
                    group = o["byval_group"]
                    elems = ", ".join(from_int(t, "%s%d" % (group, r)) for r in range(o["byval_len"]))
                    body.append("%s %sValues[%d] = { %s };" % (t, group, o["byval_len"], elems))
                    args.append("%sValues" % group)
                continue

            if n in count_owner:
                params.append(("int", n + "In", n + "In"))
                args.append(n + "Clamped")
            elif o["slots"] == 2:
                params += [("int", n + "High", n + "High"), ("int", n + "Low", n + "Low")]
                body.append("uint64_t %s = CombineVulkanHandle (%sHigh, %sLow);" % (n, n, n))
                args.append("(%s)%s" % (t, n))
            else:
                params.append(("int", n, n))
                args.append(from_int(t, n))
            continue

        if k == "out_scalar":
            if n in folded:
                continue
            local = uniq(n + "Value")
            # `(t)0` rather than plain 0: the type can be an enum
            # (VkAccelerationStructureCompatibilityKHR), which C++ will not
            # implicitly initialize from a literal int
            body.append("%s %s = (%s)0;" % (t, local, t))
            args.append("&%s" % local)
            if o["slots"] == 2:
                for expr in split64(local, reg.is_handle(t)):
                    out.append("outData.push_back (%s);" % expr)
            else:
                out.append("outData.push_back (%s);" % to_int(local, t))
            continue

        if k == "out_struct":
            local = uniq(n + "Value")
            body.append("%s %s;" % (t, local))
            body.append("memset (&%s, 0, sizeof (%s));" % (local, local))
            stype = None
            for m in reg.structs.get(t, []):
                if m["name"] == "sType" and m["enum"]:
                    stype = m["enum"]
            if stype:
                body.append("%s.sType = %s;" % (local, stype))
            args.append("&%s" % local)
            reg.encode_struct(t, local, out)
            continue

        # ------------------------------------------------------------ pointer forms
        if k == "out_array":
            slots = o["slots"]
            var = uniq(re.sub(r"[^A-Za-z0-9_]", "", t) + "Data")
            params.append(("value", n, n))
            body.append("")
            body.append("std::vector<int> packed%s = Get__HINT__VulkanIntVector (%s);" % (var, n))
            body.append("std::vector<%s> %sStorage (packed%s.size () / %d);" % (t, var, var, slots))
            local = count_for(o, var, "%sStorage.size ()" % var)
            if o.get("count"):
                if o["count"] in folded:
                    # `local` is the address for the call; the result carries the value
                    out.append("outData.push_back ((int)%s);" % o["_count_local"])
                    args.append(local)
            else:
                out.append("outData.push_back ((int)%s);" % local)
                args.append(local)
            args.append("%sStorage.data ()" % var)
            guard = uniq(var + "Emitted")
            body.append("uint32_t %s = %s;" % (guard, o["_count_local"]))
            body.append("if (%s > %sStorage.size ()) %s = (uint32_t)%sStorage.size ();" % (guard, var, guard, var))
            body.append("for (uint32_t i = 0; i < %s; ++i) {" % guard)
            body.append("")
            if reg.is_struct(t):
                enc = []
                reg.encode_struct(t, "%sStorage[i]" % var, enc, indent="\t")
                body.extend(enc)
            elif slots == 2:
                for expr in split64("%sStorage[i]" % var, reg.is_handle(t)):
                    body.append("\toutData.push_back (%s);" % expr)
            else:
                body.append("\toutData.push_back (%s);" % to_int("%sStorage[i]" % var, t))
            body.append("")
            body.append("}")
            continue

        if k == "scalar_array":
            slots = o["slots"]
            var = uniq(re.sub(r"[^A-Za-z0-9_]", "", t) + "Data")
            params.append(("value", n, n))
            body.append("")
            body.append("std::vector<int> packed%s = Get__HINT__VulkanIntVector (%s);" % (var, n))
            if o.get("count"):
                local = count_for(o, var, "packed%s.size () / %d" % (var, slots))
                if o["count"] in folded:
                    args.append(local)
                body.append("std::vector<%s> %sValues (%s);" % (t, var, o["_count_local"]))
                body.append("for (uint32_t i = 0; i < %s; ++i) {" % o["_count_local"])
                body.append("")
                if slots == 2:
                    body.append("    %sValues[i] = (%s)CombineVulkanHandle (packed%s[(int)(i * 2)], packed%s[(int)(i * 2) + 1]);"
                                % (var, t, var, var))
                else:
                    body.append("    %sValues[i] = %s;" % (var, from_int(t, "packed%s[(int)i]" % var)))
                body.append("")
                body.append("}")
                args.append("%sValues.data ()" % var)
            elif o.get("count_expr"):
                # length borrowed from another parameter (`pSampleMask` <- ceil(samples/32)):
                # size the storage from that expression, fill what the flat list provides
                # and leave the rest zero - the driver never reads past the expression.
                local = count_for(o, var, o["count_expr"])
                body.append("std::vector<%s> %sValues (%s);" % (t, var, local))
                body.append("for (uint32_t i = 0; i < %s && (int)(i * %d + %d) <= (int)packed%s.size (); ++i) {"
                            % (local, slots, slots, var))
                body.append("")
                if slots == 2:
                    body.append("    %sValues[i] = (%s)CombineVulkanHandle (packed%s[(int)(i * 2)], packed%s[(int)(i * 2) + 1]);"
                                % (var, t, var, var))
                else:
                    body.append("    %sValues[i] = %s;" % (var, from_int(t, "packed%s[(int)i]" % var)))
                body.append("")
                body.append("}")
                args.append("%sValues.data ()" % var)
            else:
                body.append("if (packed%s.size () < %d) { lastVKError = \"%s: flat list too short for %s\"; return %s; }"
                            % (var, slots, cname, n, fail))
                body.append("%s %sValue = %s;" % (t, var,
                            "(%s)CombineVulkanHandle (packed%s[0], packed%s[1])" % (t, var, var) if slots == 2
                            else from_int(t, "packed%s[0]" % var)))
                args.append("&%sValue" % var)
            continue

        if k in ("struct", "struct_array"):
            slots = o["slots"]
            var = uniq(re.sub(r"[^A-Za-z0-9_]", "", t) + "Data")
            params.append(("value", n, n))
            body.append("")
            body.append("std::vector<int> packed%s = Get__HINT__VulkanIntVector (%s);" % (var, n))
            # a struct whose flat list is empty but that still takes string parameters
            # must not divide by zero below, and `storage[0]` must exist
            need = max(slots, 1) if o.get("extras") else slots
            body.append("if (packed%s.size () < %d) { lastVKError = \"%s: flat list too short for %s\"; return %s; }"
                        % (var, need, cname, n, fail))
            if o.get("count"):
                local = count_for(o, var, "packed%s.size () / %d" % (var, slots))
                if o["count"] in folded:
                    args.append(local)
            body.append("std::vector<%s> %sStorage (packed%s.size () / %d);" % (t, var, var, slots))
            if o.get("count"):
                body.append("for (uint32_t i = 0; i < %s; ++i) {" % o["_count_local"])
            else:
                body.append("for (uint32_t i = 0; i < %sStorage.size (); ++i) {" % var)
            body.append("")
            body.append("    int index = (int)(i * %d);" % slots)
            body.append("")
            lines = []
            reg.expand_struct(t, "%sStorage[i]" % var, "packed%s" % var, 0, lines, depth=1)
            for ln in lines:
                ln = re.sub(r"packed%s\[(\d+)\]" % var,
                            lambda m: "packed%s[index]" % var if m.group(1) == "0"
                            else "packed%s[index + %s]" % (var, m.group(1)), ln)
                body.append(ln)
            for e in o.get("extras", []):
                if e["kind"] == "bytes_offset":
                    continue              # the offset is part of the element's slots
                if e.get("depth", 0) != 0:
                    # a member of an array *element*: it is pointed at inside the
                    # element decode loop (array_ops pass 2), not from the struct's
                    # own loop - assigning it here would use the wrong storage
                    continue
                path = e["path"]
                if e["kind"] in ("string", "bytes"):
                    body.append("    %sStorage[i]%s = %s;" % (var, path, extra_local[path]))
                elif e["kind"] == "array":
                    if e.get("split_by") and not e.get("element_of_param"):
                        # nested member array: cut per element in the array_member
                        # element loop above (see `array_ops`), nothing to do here
                        continue
                    av = array_ops_var[path]
                    if e.get("split_by"):
                        ln = uniq("count")
                        body.append("    uint32_t %s = %sStorage[i].%s;" % (ln, var, e["split_by"]))
                        body.append("    %sStorage[i]%s = %s ? %sStorage.data () + %sCursor : 0;"
                                    % (var, path, ln, av, av))
                        body.append("    %sCursor += %s;" % (av, ln))
                    else:
                        body.append("    %sStorage[i]%s = %sStorage.data ();" % (var, path, av))
                        if e["len_member"]:
                            body.append("    %sStorage[i].%s = (uint32_t)%sStorage.size ();"
                                        % (var, e["len_member"], av))
            body.append("")
            body.append("}")
            args.append("%sStorage.data ()" % var)
            continue

        raise ValueError("unhandled op kind %s in %s" % (k, cname))

    body.append("")
    call = "%s (%s)" % (cname, ", ".join(args))

    if has_out:
        if meta["command"]["return_type"] == "VkResult":
            guard = " && ".join("result != %s" % r for r in OK_RESULTS)
            body.append("VkResult result = %s;" % call)
            body.append("if (%s) {" % guard)
            body.append("")
            body.append('    lastVKError = "%s failed";' % cname)
            # return the VkResult itself in the flat list: lastVKError does not
            # survive every backend's string marshalling, the number does
            body.append("    outData.push_back ((int)result);")
            body.append("    return __HINT__CreateVulkanIntVectorValue (outData);")
            body.append("")
            body.append("}")
        else:
            body.append(call + ";")
        body.append("lastVKError.clear ();")
        body.extend(out)
        body.append("return __HINT__CreateVulkanIntVectorValue (outData);")
    elif rkind == "scalar":
        body.append("uint32_t result = %s;" % call)
        body.append("lastVKError.clear ();")
        body.append("std::vector<int> outData;")
        body.append("outData.push_back ((int)result);")
        body.append("return __HINT__CreateVulkanIntVectorValue (outData);")
    elif rkind == "bool32":
        body.append("bool result = (%s) != 0;" % call)
        body.append("lastVKError.clear ();")
        body.append("return result;")
    elif rkind == "obj":
        body.append("uint64_t result = (uint64_t)%s;" % call)
        body.append("lastVKError.clear ();")
        body.append("return __HINT__CreateVulkanHandleValue (result);")
    else:
        body.append(call + ";")
        body.append("lastVKError.clear ();")
        body.append("return true;")

    text = "\n" + "\n".join(body) + "\n"
    text = text.replace("__NULL__", "\x25\x25N\x25\x25").replace("__ARR__", "\x25\x25A\x25\x25") \
               .replace("__HINT__", "\x25\x25H\x25\x25")

    return dict(name=snake(cname), kind=ret_kind, hdr=scope, params=params, body=text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xml", default=os.path.join(os.environ.get("VULKAN_SDK", ""), "share", "vulkan", "registry", "vk.xml"))
    ap.add_argument("--extensions", default="", help="comma list, or 'generic' = all KHR/EXT/NV/AMD")
    ap.add_argument("--out", default="")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--helpers", action="store_true",
                    help="also emit EXTRA_HELPERS used by the out-parameter encoding")
    ap.add_argument("--exclude", default="",
                    help="comma-separated previous vk_batchN.py modules; their commands "
                         "are skipped so a new batch only carries what they do not")
    ap.add_argument("--commands", default="",
                    help="comma-separated command names to force into the plan even when "
                         "they belong to a core version (1.4 promotion gaps)")
    args = ap.parse_args()

    reg = Registry(args.xml)

    root = reg.root
    wanted = set(x for x in args.extensions.split(",") if x)
    ext_cmds = {}
    for e in root.findall("extensions/extension"):
        name = e.get("name")
        # `supported` is a comma list ("vulkan,vulkansc"), not a single token -
        # comparing it to "vulkan" silently dropped every such extension
        if "vulkan" not in (e.get("supported") or "").split(",") or e.get("obsoletedby"):
            continue
        # A platform extension declares its commands inside
        # `#ifdef VK_USE_PLATFORM_<X>_KHR`, and a provisional one inside
        # `#ifdef VK_ENABLE_BETA_EXTENSIONS`. Neither macro is set in this build, so
        # `PFN_vkXxx` and the struct types simply do not exist -> C2065 / C2923.
        # Lime creates its surfaces through SDL, so none of these are needed.
        if e.get("platform"):
            continue
        if (e.get("provisional") or "").lower() == "true":
            continue
        if args.extensions == "generic":
            if VENDOR_EXCLUDE_HINT.match(name):
                continue
        elif wanted and name not in wanted:
            continue
        cs = {c.get("name") for req in e.findall("require")
              if req.get("api") in (None, "vulkan") for c in req.findall("command")}
        if cs:
            ext_cmds[name] = cs

    core = set()
    for f in root.findall("feature"):
        if "VKSC" in (f.get("name") or ""):
            continue
        for req in f.findall("require"):
            core |= {c.get("name") for req in f.findall("require") for c in req.findall("command")}

    def canon(n):
        seen = set()
        while n in reg.alias and n not in seen:
            seen.add(n)
            n = reg.alias[n]
        return n

    todo = sorted({canon(c) for cs in ext_cmds.values() for c in cs} - core)

    if args.exclude:
        inv = {snake(cn): cn for cn in reg.commands}
        done = set()
        for excl in [x.strip() for x in args.exclude.split(",") if x.strip()]:
            ex_path = os.path.join(HERE, excl)
            ex_mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("excl", ex_path))
            importlib.util.spec_from_file_location("excl", ex_path).loader.exec_module(ex_mod)
            done |= {inv[f["name"]] for f in ex_mod.FUNCS if f["name"] in inv}
        before = len(todo)
        todo = [c for c in todo if c not in done]
        print("excluded %d command(s) already covered by %s (%d -> %d)"
              % (before - len(todo), args.exclude, before, len(todo)))

    # explicit command allowlist - core promotion gaps the extension-only todo
    # set never sees (vkCmdBindIndexBuffer2 and friends)
    if args.commands:
        want = [c.strip() for c in args.commands.split(",") if c.strip()]
        unknown = [c for c in want if c not in reg.commands]
        if unknown:
            raise SystemExit("--commands: not in registry: %s" % ", ".join(unknown))
        todo = sorted(set(todo) | set(want))
        print("added %d explicitly requested command(s)" % len(want))
    ok, skipped = [], collections.Counter()
    reasons = {}
    for cname in todo:
        good, why, meta = plan_command(reg, cname)
        if good:
            ok.append(cname)
        else:
            skipped[re.sub(r"\b(Vk\w+|\w+)\b.*", r"\1", why)] += 1
            reasons[cname] = why

    print("extensions considered : %d" % len(ext_cmds))
    print("extension-only cmds   : %d" % len(todo))
    print("auto-generatable      : %d" % len(ok))
    print("skipped               : %d" % sum(skipped.values()))
    for k, v in skipped.most_common(12):
        print("   %-6d %s" % (v, k))
    if args.plan_only:
        for cn in list(reasons)[:15]:
            print("   skip %-52s %s" % (cn, reasons[cn]))
        return

    mods = []
    for cname in ok:
        good, _why, meta = plan_command(reg, cname)
        mods.append(build(cname, meta, reg))
    with open(os.path.join(HERE, args.out), "w", encoding="utf-8", newline="\n") as f:
        f.write('"""Batch generated from vk.xml by vk_gen_from_xml.py - do not hand-edit."""\n\n')
        f.write("FUNCS = [\n")
        for m in mods:
            f.write("    dict(\n        name=%r,\n        kind=%r,\n        hdr=%r,\n        params=%r,\n        body=%r,\n    ),\n"
                    % (m["name"], m["kind"], m["hdr"], m["params"], m["body"]))
        f.write("]\n\nEXTRA_HELPERS = ")
        f.write(("r\"\"\"\n" + EXTRA_HELPERS + "\n\"\"\"\n") if args.helpers else "\"\"\n")
    print("\nwrote %s with %d functions" % (args.out, len(mods)))


if __name__ == "__main__":
    main()
