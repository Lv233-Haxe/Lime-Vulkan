# -*- coding: utf-8 -*-
"""提取模块 C13: 行号块(函数→行区间) + 源文件清单"""
import struct, sys
sys.path.insert(0, '.')
from msf_parse import read_msf
from cv import parse_cv_syms

S_SYMBOLS=0xF1; S_LINES=0xF2; S_STRINGS=0xF3; S_FILECHK=0xF4

def parse_c13(data):
    if len(data) < 4: return {}
    sig = struct.unpack_from('<I', data, 0)[0]
    o = 4 if sig == 4 else 0
    syms=b''; lines=[]; strings=b''; files=b''
    n=len(data)
    while o+8 <= n:
        kind, ln = struct.unpack_from('<II', data, o)
        body = data[o+8:o+8+ln]
        if kind == S_SYMBOLS and not syms: syms = body
        elif kind == S_LINES: lines.append(body)
        elif kind == S_STRINGS and not strings: strings = body
        elif kind == S_FILECHK and not files: files = body
        o += 8 + ln + ((4 - ln % 4) % 4)
    return dict(syms=syms, lines=lines, strings=strings, files=files)

def parse_lineblocks(body):
    """LINES 子节: 连续 block: off(4) sec(2) flags(2) len(4) nlines(4) fileoff(4) entries[n]"""
    out=[]; o=0; n=len(body)
    while o+20 <= n:
        foff, fsec, fflags, flen, nl = struct.unpack_from('<IHHII', body, o)
        if o+20+4+nl*8 > n: break
        fileoff = struct.unpack_from('<I', body, o+20)[0]
        ents=[]
        p=o+24; ok=True
        for i in range(nl):
            eo, el = struct.unpack_from('<II', body, p+i*8)
            line = el & 0x00FFFFFF
            if line > 50000: ok=False; break
            ents.append((eo, line, bool(el & 0x80000000)))
        if ok and nl>0:
            out.append(dict(off=fof, size=flen, file_off=fileoff, entries=ents))
        o = o + 24 + nl*8
        # 对齐4
        o += (4 - o % 4) % 4 if o % 4 else 0
    return out

def parse_filechk(body):
    """filechecksum entries: len(4) nameoff(4) kind(1) hash[len-5] (+pad4)  -> 返回 {entry_offset_in_filechk: nameoff}"""
    m={}; o=0; n=len(body)
    while o+8 <= n:
        el, = struct.unpack_from('<I', body, o)
        if el < 8 or o+4+el > n: break
        nameoff, = struct.unpack_from('<I', body, o+4)
        m[o] = nameoff
        step = 4 + el
        step += (4 - step % 4) % 4
        o += step
    return m

def main():
    pdb, mi, outfile = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    streams, bs = read_msf(pdb)
    dbi = streams[3]
    rec = dbi[64+mi*64:64+mi*64+64]
    ss, = struct.unpack_from('<H', rec, 22)
    symbytes, = struct.unpack_from('<I', rec, 24)
    c13sz, = struct.unpack_from('<I', rec, 32)
    d = streams[ss]
    c13 = d[4+symbytes:4+symbytes+c13sz]
    r = parse_c13(c13)
    print("c13 parsed: lines=%d strings=%d files=%d bytes" % (len(r['lines']), len(r['strings']), len(r['files'])))
    fmap = parse_filechk(r['files'])
    st = r['strings']
    def fname(foff):
        no = fmap.get(foff)
        if no is None or no >= len(st): return '?%d' % foff
        return st[no:].split(b'\x00')[0].decode('utf-8','replace')
    blocks=[]
    for b in r['lines']:
        blks = parse_lineblocks(b)
        for x in blks:
            x['file'] = fname(x['file_off'])
            e = x['entries']
            x['line_start'] = e[0][1]; x['line_end'] = e[-1][1]
            x['n'] = len(e)
            del x['entries']
        blocks.extend(blks)
    # 函数与行块匹配: 符号流里的 proc (seg 内 offset) ↔ line block off
    syms,_ = parse_cv_syms(r['syms'] if r['syms'] else b'')
    procs=[s for s in syms if s['kind']=='proc']
    print("procs=%d blocks=%d" % (len(procs), len(blocks)))
    # line block off 是相对段的偏移; proc off 也是段内偏移
    out=dict(procs=procs, blocks=blocks)
    json.dump(out, open(outfile,'w',encoding='utf-8'), ensure_ascii=False, indent=0)
    print("saved", outfile)

import json
if __name__ == '__main__':
    main()
