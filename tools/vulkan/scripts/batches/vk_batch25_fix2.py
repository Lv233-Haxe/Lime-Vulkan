# -*- coding: utf-8 -*-
"""批 25 脚本升级为 8 参打包契约 + 补 import re。"""
import io

p = r"D:\Lime-8.4.0-preview\.workbuddy\scripts\vk_batch25.py"
src = io.open(p, encoding="utf-8").read()

src = src.replace("import io, sys", "import io, sys, re", 1)

# ---- 注册模板(Python 源码行) ----
src = src.replace(
    '"\\tDEFINE_PRIME17 (lime_vk_cmd_draw_mesh_tasks_indirect_count_ext);\\n"',
    '"\\tDEFINE_PRIME8 (lime_vk_cmd_draw_mesh_tasks_indirect_count_ext);\\n"')
src = src.replace(
    '"\\tDEFINE_PRIME17 (lime_vk_cmd_draw_mesh_tasks_indirect_count_nv);\\n"',
    '"\\tDEFINE_PRIME8 (lime_vk_cmd_draw_mesh_tasks_indirect_count_nv);\\n"')

HL_OLD = "_TCFFIPOINTER " + " ".join(["_I32"] * 16) + ";"
HL_NEW = "_TCFFIPOINTER " + " ".join(["_I32"] * 6) + " _ARR;"
src = src.replace(
    '"\\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_ext, ' + HL_OLD + '\\n"',
    '"\\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_ext, ' + HL_NEW + '\\n"')
src = src.replace(
    '"\\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_nv, ' + HL_OLD + '\\n"',
    '"\\tDEFINE_HL_PRIM (_BOOL, hl_vk_cmd_draw_mesh_tasks_indirect_count_nv, ' + HL_NEW + '\\n"')

# ---- NativeCFFI 模板 ----
NC17_HAXE = ("@:cffi private static function lime_vk_cmd_draw_mesh_tasks_indirect_count_XX(handle:Dynamic, "
             "instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, commandBufferHigh:Int, commandBufferLow:Int, "
             "bufferHigh:Int, bufferLow:Int, offsetHigh:Int, offsetLow:Int, countBufferHigh:Int, countBufferLow:Int, "
             "countOffsetHigh:Int, countOffsetLow:Int, maxDrawCount:Int, stride:Int):Bool;")
NC8_HAXE = ("@:cffi private static function lime_vk_cmd_draw_mesh_tasks_indirect_count_XX(handle:Dynamic, "
            "instanceHigh:Int, instanceLow:Int, deviceHigh:Int, deviceLow:Int, commandBufferHigh:Int, "
            "commandBufferLow:Int, packed:Array<Dynamic>):Bool;")

for which in ("ext", "nv"):
    old = NC17_HAXE.replace("_XX", "_" + which)
    new = NC8_HAXE.replace("_XX", "_" + which)
    if old in src:
        src = src.replace(old, new)
    else:
        print("MISS cffi", which)

CALL_OLD = ('''	private static var lime_vk_cmd_draw_mesh_tasks_indirect_count_XX = new cpp.Callable<'''
            + "cpp.Object->" + "->".join(["Int"] * 16) + ["Bool"][0]
            + """>(cpp.Prime._loadPrime("lime",
		"lime_vk_cmd_draw_mesh_tasks_indirect_count_XX", "SIG", false));''')

def make_callable_old(which):
    params = "->".join(["Int"] * 16)
    sig = "o" + "i" * 15 + "b"
    return ('''	private static var lime_vk_cmd_draw_mesh_tasks_indirect_count_%s = new cpp.Callable<cpp.Object->%s->Bool>(cpp.Prime._loadPrime("lime",
		"lime_vk_cmd_draw_mesh_tasks_indirect_count_%s", "%s", false));''' % (which, params, which, sig))

def make_callable_new(which):
    return ('''	private static var lime_vk_cmd_draw_mesh_tasks_indirect_count_%s = new cpp.Callable<cpp.Object->Int->Int->Int->Int->Int->Int->cpp.Object->Bool>(cpp.Prime._loadPrime("lime",
		"lime_vk_cmd_draw_mesh_tasks_indirect_count_%s", "oiiiiiibo", false));''' % (which, which))

for which in ("ext", "nv"):
    old = make_callable_old(which)
    if old in src:
        src = src.replace(old, make_callable_new(which))
    else:
        print("MISS callable", which)

src = src.replace('CFFI.load("lime", "lime_vk_cmd_draw_mesh_tasks_indirect_count_ext", 17)',
                  'CFFI.load("lime", "lime_vk_cmd_draw_mesh_tasks_indirect_count_ext", 8)')
src = src.replace('CFFI.load("lime", "lime_vk_cmd_draw_mesh_tasks_indirect_count_nv", 17)',
                  'CFFI.load("lime", "lime_vk_cmd_draw_mesh_tasks_indirect_count_nv", 8)')

for which in ("ext", "nv"):
    old = ('''	@:hlNative("lime", "hl_vk_cmd_draw_mesh_tasks_indirect_count_%s") private static function lime_vk_cmd_draw_mesh_tasks_indirect_count_%s(handle:CFFIPointer, '''
           % (which, which)) + ", ".join("Int" if i not in (0,) else "handle:CFFIPointer" for i in range(1)) + ","
    # 上面拼接方式太脆,改为正则替换
import re
hl_pat = re.compile(
    r'(@:hlNative\("lime", "hl_vk_cmd_draw_mesh_tasks_indirect_count_(?:ext|nv)"\) private static function '
    r'lime_vk_cmd_draw_mesh_tasks_indirect_count_(?:ext|nv)\(handle:CFFIPointer, [^)]*?)maxDrawCount:Int, stride:Int\):Bool',
    re.S)
src, n = hl_pat.subn(
    r'\1packed:hl.NativeArray<Dynamic>):Bool', src)
print("hlNative replaced:", n)

io.open(p, "w", encoding="utf-8", newline="\n").write(src)
print("batch25.py updated")
