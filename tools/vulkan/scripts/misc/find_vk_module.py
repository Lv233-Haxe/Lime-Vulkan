# -*- coding: utf-8 -*-
"""遍历所有模块符号流, 按函数名特征锁定 VKRenderer.cpp 模块并导出完整符号+行号"""
import struct, sys, json
from msf_parse import read_msf
from cv import parse_cv_syms  # 复用

def main():
    streams, bs = read_msf(sys.argv[1])
    dbi = streams[3]
    modinfo_sz = struct.unpack_from('<I', dbi, 9*4)[0]
    n = modinfo_sz // 64
    mods = []
    for i in range(n):
        rec = dbi[64 + i*64 : 64 + i*64 + 64]
        symstream, = struct.unpack_from('<H', rec, 22)
        c13, = struct.unpack_from('<I', rec, 32)
        if symstream != 0xFFFF and symstream > 0:
            mods.append((i, symstream, c13))
    print("valid modules: %d" % len(mods))
    hits = []
    for idx, (mi, ss, c13sz) in enumerate(mods):
        if ss >= len(streams) or streams[ss] is None:
            continue
        data = streams[ss]
        if len(data) < 12:
            continue
        # 符号区: 8字节头后, 到流尾减去 c13 大小
        cvdata = data[8:len(data)-c13sz] if c13sz and c13sz < len(data) else data[8:]
        if len(cvdata) < 16:
            continue
        # 快速预筛: 前 64KB 内是否有 VulkanResult / VulkanRenderer
        probe = cvdata[:65536]
        if b'VulkanResultToString' in data[:200000] or b'VulkanRenderer' in probe:
            syms, bad = parse_cv_syms(cvdata)
            procs = [s for s in syms if s['kind'] == 'proc']
            hits.append((mi, ss, len(procs), procs[0]['name'] if procs else ''))
            print("HIT module=%d stream=%d procs=%d first=%s" % (mi, ss, len(procs), procs[0]['name'] if procs else '?'))
    json.dump([h[0:3] for h in hits], open(sys.argv[2],'w'))
    print("total hits:", len(hits))

if __name__ == '__main__':
    main()
