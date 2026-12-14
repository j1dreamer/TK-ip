#!/usr/bin/env python3
"""Small dependency-free DEX invoke inventory. Supports standard DEX 035-041.

Walks encoded class_data and code_item instruction streams; safely skips packed,
sparse and fill-array payloads. Output is static call-site evidence, not a CFG.
"""
import argparse, json, struct, zipfile
from pathlib import Path

def uleb(b, p):
    v=s=0
    while True:
        x=b[p]; p+=1; v|=(x&127)<<s
        if not x&128: return v,p
        s+=7

def s4(b,p): return struct.unpack_from('<I',b,p)[0]
def s2(b,p): return struct.unpack_from('<H',b,p)[0]

def iw(op):
    if op in (2,5,6,8,19,21,22,25,26,28,31,32,34,35,41): return 2
    if op in (3,9,20,23,27,36,37,38,42,43,44): return 3
    if op==24: return 5
    if 0x2d<=op<=0x3d or 0x44<=op<=0x6d: return 2
    if 0x6e<=op<=0x72 or 0x74<=op<=0x78 or op in (0xfa,0xfc): return 3
    if op in (0xfb,0xfd): return 4
    if op in (0xfe,0xff): return 2
    return 1

def parse(b, label):
    if b[:4] != b'dex\n': raise ValueError(f'{label}: not a DEX')
    nstr, ostr=struct.unpack_from('<II',b,56); ntyp, otyp=struct.unpack_from('<II',b,64)
    npro, opro=struct.unpack_from('<II',b,72); nmeth, ometh=struct.unpack_from('<II',b,88)
    ncls, ocls=struct.unpack_from('<II',b,96)
    strings=[]
    for i in range(nstr):
        off=s4(b,ostr+4*i); _,p=uleb(b,off); end=b.index(0,p)
        strings.append(b[p:end].decode('utf-8','replace'))
    types=[strings[s4(b,otyp+4*i)] for i in range(ntyp)]
    protos=[]
    for i in range(npro):
        _,r,params=struct.unpack_from('<III',b,opro+12*i)
        args=[]
        if params:
            count=s4(b,params)
            args=[types[s2(b,params+4+2*j)] for j in range(count)]
        protos.append('('+''.join(args)+')'+types[r])
    methods=[]
    for i in range(nmeth):
        ci,pi,ni=struct.unpack_from('<HHI',b,ometh+8*i)
        methods.append((types[ci],strings[ni],protos[pi]))
    calls=[]; classnames=[]
    for ci in range(ncls):
        row=struct.unpack_from('<8I',b,ocls+32*ci); cidx,_,_,_,_,_,cdata,_=row
        owner=types[cidx]; classnames.append(owner)
        if not cdata: continue
        p=cdata; sf,p=uleb(b,p); inf,p=uleb(b,p); dm,p=uleb(b,p); vm,p=uleb(b,p)
        for _ in range(sf+inf):
            _,p=uleb(b,p); _,p=uleb(b,p)
        for count in (dm,vm):
            idx=0
            for _ in range(count):
                diff,p=uleb(b,p); idx+=diff; access,p=uleb(b,p); code,p=uleb(b,p)
                if not code: continue
                insns=s4(b,code+12); q=code+16; end=q+insns*2
                while q<end:
                    unit=s2(b,q); op=unit&255; width=1
                    if 0x6e<=op<=0x72 or 0x74<=op<=0x78:
                        mid=s2(b,q+2)
                        if idx < len(methods) and mid < len(methods):
                            calls.append((owner,methods[idx],q-code-16,methods[mid],op))
                        width=3
                    elif op in (0x00,):
                        ident=unit>>8
                        if ident==1: # packed-switch payload
                            width=4+2*s2(b,q+2)
                        elif ident==2: # sparse-switch payload
                            width=2+4*s2(b,q+2)
                        elif ident==3: # fill-array payload
                            elem=s2(b,q+2); size=s4(b,q+4); width=4+(elem*size+1)//2
                    else: width=iw(op)
                    q+=max(1,width)*2
    return classnames,calls

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('apk',type=Path); ap.add_argument('-o','--output',type=Path,default=Path('dex-invokes.json')); args=ap.parse_args()
    allcalls=[]; dexes=[]
    with zipfile.ZipFile(args.apk) as z:
        for name in z.namelist():
            if name.startswith('classes') and name.endswith('.dex'):
                cs, calls=parse(z.read(name),name); dexes.append({'dex':name,'classes':len(cs),'invoke_sites':len(calls)})
                allcalls.extend({'dex':name,'caller_class':c,'caller':m[0]+'.'+m[1]+m[2],'code_offset':off,'callee_class':t[0],'callee':t[0]+'.'+t[1]+t[2],'opcode':hex(op)} for c,m,off,t,op in calls)
    obj={'apk':args.apk.name,'dexes':dexes,'invoke_sites':allcalls}
    args.output.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf-8')
    print(f"DEX files: {len(dexes)}; invoke sites: {len(allcalls)}; wrote {args.output}")
if __name__=='__main__': main()
