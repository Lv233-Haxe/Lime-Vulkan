# -*- coding: utf-8 -*-
"""CodeView 符号解析 (共享)"""
import struct
S_LPROC32=0x110F; S_GPROC32=0x1110; S_GPROC32_ID=0x1146; S_LPROC32_ID=0x1145
S_UDT=0x1108; S_COMPILE=0x0001; S_CONSTANT=0x1007; S_INLINESITE=0x114D

def parse_cv_syms(data):
    out=[]; o=0; n=len(data); bad=0
    while o+4<=n:
        reclen=struct.unpack_from('<H',data,o)[0]
        if reclen<2 or o+2+reclen>n:
            bad+=1; break
        rectyp=struct.unpack_from('<H',data,o+2)[0]
        rec=data[o+4:o+2+reclen]
        if rectyp in (S_LPROC32,S_GPROC32) and len(rec)>=35:
            seg,offs=struct.unpack_from('<HI',rec,28)
            nm=rec[34:].split(b'\x00')[0].decode('utf-8','replace')
            out.append(dict(kind='proc',name=nm,seg=seg,off=offs,
                            length=struct.unpack_from('<I',rec,12)[0],
                            type=struct.unpack_from('<I',rec,24)[0]))
        elif rectyp in (S_LPROC32_ID,S_GPROC32_ID) and len(rec)>=39:
            seg,offs=struct.unpack_from('<HI',rec,32)
            nm=rec[38:].split(b'\x00')[0].decode('utf-8','replace')
            out.append(dict(kind='proc',name=nm,seg=seg,off=offs,
                            length=struct.unpack_from('<I',rec,12)[0],
                            type=struct.unpack_from('<I',rec,28)[0]))
        elif rectyp==S_UDT and len(rec)>=4:
            nm=rec[4:].split(b'\x00')[0].decode('utf-8','replace')
            out.append(dict(kind='udt',name=nm,type=struct.unpack_from('<I',rec,0)[0]))
        elif rectyp==S_COMPILE and len(rec)>=8:
            out.append(dict(kind='compile',name=rec[8:].split(b'\x00')[0].decode('ascii','replace')))
        o+=2+reclen
    return out,bad
