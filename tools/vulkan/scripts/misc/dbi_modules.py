# -*- coding: utf-8 -*-
"""DBI 模块枚举 v2: 修正 ModInfo 布局 + 启发式定位 File Info"""
import struct, sys, json
from msf_parse import read_msf

def main():
    streams, bs = read_msf(sys.argv[1])
    dbi = streams[3]
    (vhdr, ver, age, gs, build, ps, pdbver, symrec, pdbrbld,
     modinfo_sz, seccont_sz, secmap_sz, srcinfo_sz, ec_sz,
     flags, machine, reserved) = struct.unpack_from('<iIIHHHHHHIIIIIHHI', dbi, 0)
    n_mods_expect = modinfo_sz // 64
    print("modinfo_sz=%d => %d modules | seccont=%d secmap=%d srcinfo=%d" % (
        modinfo_sz, n_mods_expect, seccont_sz, secmap_sz, srcinfo_sz))
    mods = []
    for i in range(n_mods_expect):
        off = 64 + i*64
        rec = dbi[off:off+64]
        sec, pad1, coff, csize, cchar = struct.unpack_from('<HHIII', rec, 4)
        flags, symstream = struct.unpack_from('<HH', rec, 20)
        c11, c13, nfiles, u4, nameoffs, srcidx, pdbidx = struct.unpack_from('<IIIIIII', rec, 24)
        mods.append(dict(i=i, symstream=symstream, symbytes=c11, c13=c13, nfiles=nfiles, name_off=nameoffs))
    valid = [m for m in mods if m['symstream'] != 0xFFFF and m['symstream'] > 0]
    print("modules with symstream: %d" % len(valid))
    # 启发式找 file info 头: 在 seccont+secmap 之后的 srcinfo 区内找第一个 u32 == n_mods_expect
    base = 64 + modinfo_sz + seccont_sz + secmap_sz
    region = dbi[base:base+srcinfo_sz]
    found = None
    for o in range(0, min(len(region)-16, 64), 1):
        x = struct.unpack_from('<I', region, o)[0]
        if x == n_mods_expect:
            found = o; break
    print("fileinfo header at +%d (abs %d)" % (found if found is not None else -1, (base+found) if found is not None else -1))
    if found is None:
        json.dump(mods[:50], open(sys.argv[2],'w'), indent=0); return
    o2 = found + 4
    nfiles = struct.unpack_from('<I', region, o2)[0]; o2 += 4
    print("nfiles =", nfiles)
    # llvm: NumModules(4) NumSourceFiles(4) Padding(2) ModIndicesSize?? -> 实际接着是一堆小字段, 找 mod name offsets 数组:
    # 稳妥: 名表在末尾 strb 字节, 先在 region 末尾找 strings: 顺序: header, mod_indices[nmods], mod_name_offsets[nmods], file_indices[?], file_name_offsets[nfiles], strings
    # 直接试: mod_name_offs 在 found+8 之后某处; 用验证法: 值必须 < len(strings)
    # 更稳: 跳到 srcinfo 区末尾, strings 大小可从最后字段推; 先把整个 region dump 供人工核对
    open('/tmp/dbi_fileinfo_head.bin','wb').write(region[:256])
    # 尝试 llvm 布局: NumModules(4) NumSourceFiles(4) Padding(2) unknown(2) ModIndices(2)?.. 直接列前 12 个 u16
    print("u16 dump:", [struct.unpack_from('<H', region, found+8+k*2)[0] for k in range(12)])
    print("u32 dump:", [struct.unpack_from('<I', region, found+8+k*4)[0] for k in range(8)])
    json.dump(mods, open(sys.argv[2],'w'), indent=0)

if __name__ == '__main__':
    main()
