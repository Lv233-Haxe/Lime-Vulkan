# -*- coding: utf-8 -*-
"""校准: dump 模块符号流头部 + 尝试从流尾反推 C13 大小"""
import struct, sys
from msf_parse import read_msf
from cv import parse_cv_syms

streams, bs = read_msf(sys.argv[1])
dbi = streams[3]
mi = int(sys.argv[2])
rec = dbi[64+mi*64 : 64+mi*64+64]
print("rec u32[0..16]:", struct.unpack_from('<16I', rec, 0))
print("rec u16[0..32]:", struct.unpack_from('<32H', rec, 0))
ss, = struct.unpack_from('<H', rec, 22)
c13sz, = struct.unpack_from('<I', rec, 28)
c11sz, = struct.unpack_from('<I', rec, 24)
print("symstream=%d c11=%d c13=%d" % (ss, c11sz, c13sz))
d = streams[ss]
print("stream len:", len(d))
print("head u32:", struct.unpack_from('<4I', d, 0))
print("head hex:", d[:48].hex())
# 试从尾部切: 假设尾部 c13 = c13sz
cv = d[8:len(d)-c13sz]
syms, bad = parse_cv_syms(cv)
procs = [s for s in syms if s['kind']=='proc']
print("syms=%d bad=%d procs=%d" % (len(syms), bad, len(procs)))
for p in procs[:15]:
    print("  ", p['name'], "off=%d len=%d" % (p['off'], p['length']))
