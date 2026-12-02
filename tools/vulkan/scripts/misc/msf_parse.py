# -*- coding: utf-8 -*-
"""MSF 7.00 (PDB) 解析器 - 提取指定源文件模块的 CodeView 符号与行号
输出: 函数名+行区间清单 (重建 VKRenderer.cpp 骨架的关键)
自校验: 每步打印计数, 解析失败打印原因
"""
import struct, sys, json

MSF_MAGIC = b"Microsoft C/C++ MSF 7.00\r\n\x1aDS\x00\x00\x00"

def read_msf(path):
    d = open(path, 'rb').read()
    assert d[:32] == MSF_MAGIC, "bad magic: %r" % d[:32]
    block_size, free_map, num_blocks, dir_bytes, unk, block_map_addr = struct.unpack_from('<IIIIII', d, 32)
    assert num_blocks * block_size == len(d), "size mismatch %d*%d != %d" % (num_blocks, block_size, len(d))
    nb_map = (dir_bytes + block_size - 1) // block_size
    map_off = block_map_addr * block_size
    dir_blocks = struct.unpack_from('<%dI' % nb_map, d, map_off)
    dir_data = b''.join(d[b*block_size:(b+1)*block_size] for b in dir_blocks)[:dir_bytes]
    (n_streams,) = struct.unpack_from('<I', dir_data, 0)
    sizes = struct.unpack_from('<%dI' % n_streams, dir_data, 4)
    off = 4 + 4*n_streams
    streams = []
    for s in sizes:
        if s == 0xFFFFFFFF:
            streams.append(None); continue
        nb = (s + block_size - 1) // block_size
        blks = struct.unpack_from('<%dI' % nb, dir_data, off)
        off += 4*nb
        data = b''.join(d[b*block_size:(b+1)*block_size] for b in blks)[:s]
        streams.append(data)
    return streams, block_size

# CodeView 符号解析
S_LPROC32=0x110F; S_GPROC32=0x1110; S_LPROC32_ID=0x1145; S_GPROC32_ID=0x1146
S_UDT=0x1108; S_COMPILE=0x0001; S_CONSTANT=0x1007; S_INLINESITE=0x114D

def parse_cv_syms(data):
    out = []
    o = 0; n = len(data)
    bad = 0
    while o + 4 <= n:
        reclen = struct.unpack_from('<H', data, o)[0]
        if reclen < 2 or o + 2 + reclen > n:
            bad += 1; break
        rectyp = struct.unpack_from('<H', data, o+2)[0]
        rec = data[o+4:o+2+reclen]
        if rectyp in (S_LPROC32, S_GPROC32) and len(rec) >= 35:
            parent,pend,pnext,plen,dstart,dend,tidx = struct.unpack_from('<7I', rec, 0)
            seg, offs = struct.unpack_from('<HI', rec, 28)
            nm = rec[34:].split(b'\x00')[0].decode('utf-8','replace')
            out.append(dict(kind='proc', name=nm, seg=seg, off=offs, len=plen,
                            type=tidx, rectyp=rectyp, rec_off=o))
        elif rectyp in (S_LPROC32_ID, S_GPROC32_ID) and len(rec) >= 39:
            parent,pend,pnext,plen,dstart,dend,tidx,iid = struct.unpack_from('<8I', rec, 0)
            seg, offs = struct.unpack_from('<HI', rec, 32)
            nm = rec[38:].split(b'\x00')[0].decode('utf-8','replace')
            out.append(dict(kind='proc', name=nm, seg=seg, off=offs, len=plen,
                            type=iid, rectyp=rectyp, rec_off=o))
        elif rectyp == S_UDT and len(rec) >= 4:
            nm = rec[4:].split(b'\x00')[0].decode('utf-8','replace')
            out.append(dict(kind='udt', name=nm, type=struct.unpack_from('<I',rec,0)[0]))
        elif rectyp == S_INLINESITE:
            pass
        o += 2 + reclen
    return out, bad

def main():
    streams, bs = read_msf(sys.argv[1])
    print("streams: %d (blocksize %d)" % (len(streams), bs))
    # 找 DBI: 试探 version==19990903 或 含 'anon' 符号流引用
    dbi_idx = None
    for i, s in enumerate(streams[:10]):
        if s and len(s) > 100:
            v = struct.unpack_from('<I', s, 4)[0] if len(s) >= 8 else 0
            v0 = struct.unpack_from('<I', s, 0)[0] if len(s) >= 4 else 0
            # DBI: VersHeader=0xffffffff, Version=19990903
            if v0 == 0xFFFFFFFF and v in (19990903, 19981102, 19970605):
                dbi_idx = i; break
    print("dbi stream = %s" % dbi_idx)
    json.dump({ "n_streams": len(streams), "dbi": dbi_idx,
                "stream_sizes": [len(s) if s else 0 for s in streams] },
              open(sys.argv[2], 'w'), indent=1)

if __name__ == '__main__':
    main()
