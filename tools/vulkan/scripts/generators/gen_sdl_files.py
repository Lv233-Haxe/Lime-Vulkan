# -*- coding: utf-8 -*-
"""从 obj 编译产物反推 SDL3 源文件清单, 生成 project/lib/sdl-files.xml
Windows 列表 = 2026-09-27 实际编译的 obj 集(编译器验证)
其他平台 = SDL3 源树对应平台目录 best-effort
"""
import os, re, glob

ROOT = r'D:/Lime-8.4.0-preview'
SDL = os.path.join(ROOT, 'project/lib/sdl')
OBJ = os.path.join(ROOT, 'project/obj/msvc1964-vk')
OUT = os.path.join(ROOT, 'project/lib/sdl-files.xml')

# 1. 收集 obj -> 源文件 (不限 SDL_ 前缀: yuv_rgb_*.c / SDL.c 等无前缀文件也在编译集里)
objs = set()
for f in os.listdir(OBJ):
    if not f.endswith('.obj'): continue
    m = re.match(r'^[0-9a-f]{8}_(.+)\.obj$', f)
    if not m: continue
    objs.add(m.group(1))

# 2. 在 SDL 树定位 (obj 无扩展名: 先试 .c, 再试 .cpp)
src_files = {}
all_src = glob.glob(os.path.join(SDL, 'src', '**', '*.*'), recursive=True)
by_name = {}
for p in all_src:
    base = os.path.basename(p)
    if base.endswith(('.c', '.cc', '.m', '.cpp')):
        by_name.setdefault(base, []).append(os.path.relpath(p, SDL).replace('\\', '/'))

missing = []
resolved = {}
multicand = []
def pick(cands):
    """同名多候选: windows > generic > 字典序 (Windows 构建的正确变体)"""
    if len(cands) == 1: return cands[0]
    for pat in ('/windows/', '/generic/'):
        m = sorted(c for c in cands if pat in c)
        if m:
            multicand.append((os.path.basename(cands[0]), m[0], cands))
            return m[0]
    multicand.append((os.path.basename(cands[0]), sorted(cands)[0], cands))
    return sorted(cands)[0]

for name in sorted(objs):
    cands = []
    for ext in ('.c', '.cpp', '.m', '.cc'):
        cands.extend(by_name.get(name + ext, []))
    if cands:
        resolved[name] = pick(cands)
    else:
        missing.append(name)

print("--- 同名多候选解析 ---")
for nm, chosen, all_ in multicand:
    print("  %s -> %s   (候选: %s)" % (nm, chosen, ' | '.join(all_)))

print("objs: %d resolved: %d missing: %d" % (len(objs), len(resolved), len(missing)))
for m in missing[:15]: print("  MISS", m)

# 3. 分类: 公共(平台无关) vs windows 专属
WIN_DIRS = ('/windows/', 'directsound', 'wasapi', 'winmm', 'immdevice', 'xinput',
            'd3d', 'direct3d', 'mediafoundation', 'gaming_input', 'windows_ioring',
            'hidapi/windows', 'SDL_sysurl', 'SDL_syspower', 'SDL_syslocale',
            'SDL_sysfilesystem', 'SDL_dinputhaptic', 'SDL_dinputjoystick',
            'SDL_windowsjoystick', 'SDL_xinputjoystick', 'SDL_dumb')
def is_windows(rel):
    return any(w.lower() in rel.lower() for w in WIN_DIRS)

common, winonly = [], []
for name, rel in sorted(resolved.items(), key=lambda kv: kv[1]):
    (winonly if is_windows(rel) else common).append(rel)

print("common: %d, windows-only: %d" % (len(common), len(winonly)))

# 4. depends 头文件 (SDL3 include 树)
headers = sorted(os.path.relpath(p, SDL).replace('\\', '/')
                 for p in glob.glob(os.path.join(SDL, 'include', 'SDL3', '*.h')))
headers += ['include/SDL3/SDL_revision.h'] if 'include/SDL3/SDL_revision.h' not in headers else []
bc = glob.glob(os.path.join(SDL, 'include', 'build_config', '**', '*.h'), recursive=True)
headers += sorted(os.path.relpath(p, SDL).replace('\\', '/') for p in bc)
headers = sorted(set(headers))
print("headers: %d" % len(headers))

# 5. 其他平台 best-effort: SDL 树中对应平台目录的源(排除已用)
used = set(resolved.values())
def plat_files(dirkey, exts=('.c',)):
    out = []
    for p in all_src:
        rel = os.path.relpath(p, SDL).replace('\\', '/')
        if rel in used: continue
        if ('/%s/' % dirkey) in rel.lower() and rel.lower().endswith(exts):
            out.append(rel)
    return sorted(out)

mac   = plat_files('mac') + plat_files('cocoa') + plat_files('metal')
linux_ = plat_files('linux') + plat_files('x11') + plat_files('wayland') + plat_files('dbus') + plat_files('kmsdrm') + plat_files('directfb')
android = plat_files('android')
ios = plat_files('ios') + plat_files('uikit') + plat_files('coreaudio') + plat_files('metal')

def emit(files, ind='\t\t\t'):
    return '\n'.join('%s<file name="${NATIVE_TOOLKIT_PATH}/sdl/%s" />' % (ind, f) for f in files)

hdr_dep = '\n'.join('\t\t<depend name="${NATIVE_TOOLKIT_PATH}/sdl/%s" />' % h for h in headers)

xml = """<xml>

    <!-- SDL 3.4.14 file list (generated from the verified msvc1964-vk object
         list on 2026-10-09; see docs/SDL3-migration.md). Windows section is
         the exact set of sources compiled by SDL3-static on Windows x64.
         macOS/Linux/Android sections are best-effort: regenerate from a CMake
         build on the target platform if they drift:
           cmake -S project/lib/sdl -B build -DSDL_STATIC=ON -DSDL_SHARED=OFF -->

    <files id="native-toolkit-sdl-depends">

%(depends)s

    </files>

    <files id="native-toolkit-sdl" tags="">

        <cache value="1" />

        <depend files="native-toolkit-sdl-depends" />

        <compilerflag value="-DNDEBUG" unless="debug" />
        <compilerflag value="-DSDL_BUILDING_LIBRARY" />
        <compilerflag value="-DHAVE_LIBC" />
        <compilerflag value="-DUSING_GENERATED_CONFIG_H" if="windows" />

        <!-- SDL3 headers + generated build config + internal src includes -->
        <compilerflag value="-I${NATIVE_TOOLKIT_PATH}/sdl/include/" />
        <compilerflag value="-I${NATIVE_TOOLKIT_PATH}/sdl/src/" />
        <compilerflag value="-I${NATIVE_TOOLKIT_PATH}/sdl/src/hidapi/hidapi/" />
        <compilerflag value="-I${NATIVE_TOOLKIT_PATH}/sdl/include/build_config/generated/windows/" if="windows" />

        <section if="windows">

%(winfiles)s

        </section>

        <section unless="windows">

%(commonfiles)s

            <section if="mac">

%(macfiles)s

            </section>

            <section if="linux">

%(linuxfiles)s

            </section>

            <section if="android">

%(androidfiles)s

            </section>

        </section>

    </files>

</xml>
""" % {
    'depends': hdr_dep,
    'winfiles': emit(sorted(set(common) | set(winonly))),
    'commonfiles': emit(common),
    'macfiles': emit(mac),
    'linuxfiles': emit(linux_),
    'androidfiles': emit(android),
}

open(OUT, 'w', encoding='utf-8', newline='\n').write(xml)
print("written:", OUT, len(xml), "bytes")
