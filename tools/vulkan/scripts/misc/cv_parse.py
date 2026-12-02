# -*- coding: utf-8 -*-
"""MSVC COFF .obj CodeView(.debug$S C13) 解析器
提取: 函数名+行区间、源文件清单、字符串常量、UDT 名单
自校验: 解析失败项静默跳过, 输出计数
"""
import struct, sys, os, json

S_SYMBOLS=0xF1; S_LINES=0xF2; S_STRINGS=0xF3; S_FILECHK=0xF4
S_COMPILE=0x0001; S_LPROC32=0x110F; S_GPROC32=0x1110; S_GPROC32_ID=0x1146; S_LPROC32_ID=0x1145
S_UDT=0x1108; S_CONSTANT=0x1007

def parse_obj(path):
    d=open(path,'rb').read()
    if len(d)<40: return None
    machine, nsec, ts, symtab, nsyms, opt, chars = struct.unpack_from('<HHIIIHH', d, 0)
    secs=[]
    off=20
    for i in range(nsec):
        name=d[off:off+8].rstrip(b'\x00').decode('ascii','replace')
        vsz,va,raw,reloc,ln,nreloc,nln,chars2=struct.unpack_from('<IIIIIIHH',d,off+8)
        secs.append((name,off,raw,raw+rawlen if False else None) if False else secs.append((name,va,raw,reloc,nreloc)))
        off+=40
    return d,machine,nsec,secs

def sections_of(d,nsec):
    out=[]; off=20
    for i in range(nsec):
        name=d[off:off+8].rstrip(b'\x00').decode('ascii','replace')
        vsz,va,raw,reloc,ln,nreloc,nln,chars2=struct.unpack_from('<IIIIIIHH',d,off+8)
        out.append((name,raw,nreloc))
        off+=40
    return out

def parse_debugS(data):
    if len(data)<4: return
    sig=struct.unpack_from('<I',data,0)[0]
    if sig!=4: return
    off=4; syms=None; lines=[]; strings=None; files={}
    while off+8<=len(data):
        kind,ln=struct.unpack_from('<II',data,off)
        body=data[off+8:off+8+ln]
        if kind==S_SYMBOLS and syms is None: syms=body
        elif kind==S_LINES: lines.append(body)
        elif kind==S_STRINGS and strings is None: strings=body
        elif kind==S_FILECHK:
            # entries: len(4) name_off(4) kind(1) checksum[len-5]
            o=0
            while o+8<=len(body):
                el=struct.unpack_from('<I',body,o)[0]
                if el<8 or o+4+el>len(body): break
                nameoff=struct.unpack_from('<I',body,o+4)[0]
                files[o+4]=nameoff
                o+=4+el+((-4-el)%4 if (4+el)%4 else 0)
        off+=8+ln+((4-ln%4)%4)
    procs=[]; udt=[]; consts=[]; compileinfo=None
    if syms:
        o=0; n=len(syms)
        while o+4<=n:
            reclen=struct.unpack_from('<H',syms,o)[0]
            if reclen<2 or o+2+reclen>n: break
            rectyp=struct.unpack_from('<H',syms,o+2)[0]
            rec=syms[o+4:o+2+reclen]
            if rectyp in (S_LPROC32,S_GPROC32,S_GPROC32_ID,S_LPROC32_ID) and len(rec)>=35:
                seg,offs=struct.unpack_from('<HI',rec,32)
                nm=rec[36:].split(b'\x00')[0].decode('ascii','replace')
                procs.append((nm,offs,seg))
            elif rectyp==S_UDT and len(rec)>=4:
                nm=rec[4:].split(b'\x00')[0].decode('ascii','replace')
                udt.append(nm)
            elif rectyp==S_CONSTANT and len(rec)>=8:
                nm=rec[8:].split(b'\x00')[0].decode('ascii','replace')
                consts.append(nm)
            elif rectyp==S_COMPILE and len(rec)>=8:
                compileinfo=rec[8:].split(b'\x00')[0].decode('ascii','replace')
            o+=2+reclen
    # lines: fragment: off(4) sec(2) flags(2) len(4) nlines(4) fileoff(4) entries
    lineblocks=[]
    for b in lines:
        o=0; n=len(b)
        while o+20<=n:
            foff,fsec,fflags,flen,nl=struct.unpack_from('<IHHII',b,o)
            if o+20+4+nl*8>n: break
            fileoff=struct.unpack_from('<I',b,o+20)[0]
            ents=[]
            p=o+24
            ok=True
            for i in range(nl):
                eo,el=struct.unpack_from('<II',b,p+i*8)
                line=el&0x00FFFFFF
                if line>20000: ok=False;break
                ents.append((eo,line,bool(el&0x80000000)))
            if ok and nl>0:
                lineblocks.append((fof,flen,fileoff,ents))
            o=o+24+nl*8
    return dict(procs=procs,udt=udt,consts=consts,lines=lineblocks,files=files,strings=strings,compile=compileinfo)

def main():
    path=sys.argv[1]
    d=open(path,'rb').read()
    machine=struct.unpack_from('<H',d,0)[0]
    nsec=struct.unpack_from('<H',d,2)[0]
    secs=sections_of(d,nsec)
    result={}
    for name,raw,nrel in secs:
        if name in ('.debug$S',) or name.startswith('.debug$S'):
            # 多个 .debug$S? obj 一般一个; 处理 chunk: raw 指向数据
            pass
    # COFF obj: .debug$S 是一个节, 但可能带重定位 -> 需要 apply? 行号/符号里的偏移是节内偏移, 无需重定位
    # 找所有以 .debug$S 开头的节
    import re
    for name,raw,nrel in secs:
        if name=='.debug$S':
            r=parse_debugS(d[raw:])
            if r: result.setdefault('S',r)
    if 'S' not in result:
        print(json.dumps({"error":"no .debug$S"})); return
    r=result['S']
    # strings table -> file names
    files=[]
    st=r['strings'] or b''
    for k in sorted(r['files'].keys()):
        no=r['files'][k]
        if no<len(st):
            fn=st[no:].split(b'\x00')[0].decode('ascii','replace')
            files.append((k,fn))
    fmap={k:fn for k,fn in files}
    out={"machine":machine,"compile":r['compile'],"file_count":len(files),"proc_count":len(r['procs']),
         "procs":[{"name":p[0],"offset":p[1],"seg":p[2]} for p in r['procs']],
         "udt_count":len(r['udt']),"udt_sample":r['udt'][:80],
         "const_count":len(r['consts']),"const_sample":r['consts'][:60],
         "line_blocks":[]}
    for foff,flen,fileoff,ents in r['lines']:
        fn=fmap.get(fileoff,'?off=%d'%fileoff)
        if ents:
            out["line_blocks"].append({"func_off":fof,"len":flen,"file":fn,
                "line_start":ents[0][1],"line_end":ents[-1][1],"n":len(ents)})
    with open(sys.argv[2],'w',encoding='utf-8') as f:
        json.dump(out,f,ensure_ascii=False,indent=1)
    print("procs=%d lineblocks=%d files=%d udt=%d consts=%d"%(len(r['procs']),len(out['line_blocks']),len(files),len(r['udt']),len(r['consts'])))

if __name__=='__main__':
    main()
