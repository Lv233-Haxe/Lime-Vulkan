# -*- coding: utf-8 -*-
import struct, sys
d=open(sys.argv[1],'rb').read()
print('size',len(d))
print('hex head:', d[:32].hex())
m,n=struct.unpack_from('<HH',d,0)
print('machine=%04x nsec=%d'%(m,n))
# /GL obj 特征: 以 4 字节 version(0x0001/0x0002) 开头且非合法 machine
VALID={0x14c:'x86',0x8664:'x64'}
if m not in VALID:
    print('NOT standard COFF (可能 /GL)')
else:
    print('standard COFF', VALID[m])
