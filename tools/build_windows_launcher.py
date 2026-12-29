"""Compile the native Windows GUI launcher with GCC's Microsoft x64 ABI.

The linked position-independent object is emitted as a PE32+ image with normal
Win32 import and icon resource directories. No third-party launcher stub.
Build tools: GCC, GNU ld, Pillow (Linux x86-64). No runtime Python bundled.
"""
from pathlib import Path
import struct
import subprocess
import tempfile
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
NATIVE=ROOT/"launcher"/"native"
def align(n,b): return (n+b-1)//b*b

def read_elf(path):
    b=Path(path).read_bytes()
    assert b[:6]==b"\x7fELF\x02\x01"
    entry=struct.unpack_from("<Q",b,24)[0]
    table=struct.unpack_from("<Q",b,40)[0]
    size,num,names=struct.unpack_from("<HHH",b,58)
    hs=[struct.unpack_from("<IIQQQQIIQQ",b,table+i*size) for i in range(num)]
    _,_,_,_,offset,sz,*_=hs[names]
    strings=b[offset:offset+sz]
    sections={}
    for name,typ,flags,addr,offset,sz,*_ in hs:
        text=strings[name:].split(b"\0",1)[0].decode()
        if flags&2:sections[text]=(addr,sz,b"" if typ==8 else b[offset:offset+sz])
    assert set(sections)=={".text",".rdata",".jimp",".rsrc",".bss"},sections.keys()
    return entry,sections

def imports(rva, size):
    b=bytearray(size)
    # IAT slots exactly match launcher.c indexes, with null terminators.
    dlls=[("KERNEL32.dll",0,["GetModuleFileNameW","GetFileAttributesW","SearchPathW","CreateProcessW","CloseHandle","ExitProcess"]),
          ("USER32.dll",7,["MessageBoxW"])]
    base=0x100; ptr=0x180
    for k,(dll,start,names) in enumerate(dlls):
        ptr=align(ptr,8);ilt=ptr;ptr+=8*(len(names)+1)
        name_pos=ptr
        name_bytes=dll.encode()+b"\0";b[ptr:ptr+len(name_bytes)]=name_bytes;ptr+=len(name_bytes)
        ptr=align(ptr,2)
        for i,name in enumerate(names):
            pos=ptr
            value=b"\x00\x00"+name.encode()+b"\0";b[ptr:ptr+len(value)]=value;ptr=align(ptr+len(value),2)
            struct.pack_into("<Q",b,ilt+8*i,rva+pos)
            struct.pack_into("<Q",b,(start+i)*8,rva+pos)
        struct.pack_into("<IIIII",b,base+20*k,rva+ilt,0,0,rva+name_pos,rva+8*start)
    assert ptr<size
    return bytes(b),(rva+base,60),(rva,72)

def dib_icon(image,size):
    rgba=image.resize((size,size),Image.Resampling.LANCZOS).convert("RGBA")
    raw=rgba.load();mask_stride=((size+31)//32)*4; pixels=bytearray();mask=bytearray()
    for y in reversed(range(size)):
        line=bytearray(mask_stride)
        for x in range(size):
            r,g,b,a=raw[x,y];pixels+=bytes((b,g,r,a))
            if a==0:line[x//8]|=1<<(7-x%8)
        mask+=line
    return struct.pack("<IiiHHIIiiII",40,size,size*2,1,32,0,len(pixels),0,0,0,0)+pixels+mask

def resources(rva,size):
    image=Image.open(ROOT/"jul_transcripts"/"assets"/"jul-transcripts.png")
    icons=[(i+1,s,dib_icon(image,s)) for i,s in enumerate((16,32,48))]
    group=struct.pack("<HHH",0,1,len(icons))+b"".join(
        struct.pack("<BBBBHHIH",s,s,0,0,1,32,len(blob),i) for i,s,blob in icons)
    tree={3:{i:{1033:blob} for i,_,blob in icons},14:{101:{1033:group}}}
    b=bytearray(size);ptr=0;payloads=[]
    def reserve(n,alignment=4):
        nonlocal ptr
        ptr=align(ptr,alignment);result=ptr;ptr+=n
        assert ptr<=size
        return result
    def walk(mapping):
        start=reserve(16+8*len(mapping))
        struct.pack_into("<IIHHHH",b,start,0,0,0,0,0,len(mapping))
        for i,(key,value) in enumerate(sorted(mapping.items())):
            if isinstance(value,dict): target=walk(value)|0x80000000
            else:
                target=reserve(16)
                payloads.append((target,value))
            struct.pack_into("<II",b,start+16+8*i,key,target)
        return start
    assert walk(tree)==0
    for data_entry,blob in payloads:
        pos=reserve(len(blob));b[pos:pos+len(blob)]=blob
        struct.pack_into("<IIII",b,data_entry,rva+pos,len(blob),0,0)
    return bytes(b),(rva,ptr)

def build():
    with tempfile.TemporaryDirectory() as temp:
        obj=Path(temp)/"launch.o";elf=Path(temp)/"launch.elf"
        subprocess.run(["gcc","-c","-O2","-mabi=ms","-fshort-wchar","-fPIE","-ffreestanding",
            "-fno-builtin","-fno-stack-protector","-fno-asynchronous-unwind-tables",
            "-fno-unwind-tables","-fno-ident","-o",str(obj),str(NATIVE/"launcher.c")],check=True)
        subprocess.run(["ld","-T",str(NATIVE/"launcher.ld"),"-o",str(elf),str(obj)],check=True)
        entry,sections=read_elf(elf)
    rva,sz,_=sections[".jimp"]; imp,impdir,iatdir=imports(rva,sz)
    sections[".jimp"]=(rva,sz,imp)
    rva,sz,_=sections[".rsrc"]; res,resdir=resources(rva,sz);sections[".rsrc"]=(rva,sz,res)
    # All instructions and data accesses are RIP-relative; an empty ABSOLUTE
    # relocation block permits normal loader relocation without changing code.
    reloc_rva=align(max(a+s for a,s,_ in sections.values()),0x1000)
    reloc=struct.pack("<IIHH",0x1000,12,0,0)
    sections[".reloc"]=(reloc_rva,len(reloc),reloc)
    flags={".text":0x60000020,".rdata":0x40000040,".jimp":0xC0000040,
           ".rsrc":0x40000040,".bss":0xC0000080,".reloc":0x42000040}
    n=len(sections);peoff=0x80;header_size=align(peoff+4+20+240+40*n,512)
    hdr=bytearray(header_size);hdr[:2]=b"MZ";struct.pack_into("<I",hdr,60,peoff)
    hdr[peoff:peoff+4]=b"PE\x00\x00"
    # executable, large address aware; no COFF symbol table.
    struct.pack_into("<HHIIIHH",hdr,peoff+4,0x8664,n,0,0,0,240,0x22)
    opt=peoff+24
    struct.pack_into("<HBB",hdr,opt,0x20b,1,0)
    codesize=align(sections[".text"][1],512)
    initialized=sum(align(len(v[2]),512) for k,v in sections.items() if k not in (".text",".bss"))
    struct.pack_into("<IIIIIQII",hdr,opt+4,codesize,initialized,sections[".bss"][1],entry,sections[".text"][0],0x140000000,4096,512)
    struct.pack_into("<HHHHHH",hdr,opt+40,6,0,1,0,6,0)
    struct.pack_into("<IIII",hdr,opt+52,0,align(reloc_rva+len(reloc),4096),header_size,0)
    struct.pack_into("<HH",hdr,opt+68,2,0x8160) # GUI; ASLR, high entropy, NX, terminal server aware
    struct.pack_into("<QQQQII",hdr,opt+72,1048576,4096,1048576,4096,0,16)
    for idx,directory in [(1,impdir),(2,resdir),(5,(reloc_rva,len(reloc))),(12,iatdir)]:
        struct.pack_into("<II",hdr,opt+112+idx*8,*directory)
    out=bytearray(hdr);section_table=opt+240
    for i,(name,(addr,vsize,data)) in enumerate(sections.items()):
        rawsize=align(len(data),512);rawptr=len(out) if data else 0
        struct.pack_into("<8sIIIIIIHHI",out,section_table+40*i,name.encode(),vsize,addr,rawsize,rawptr,0,0,0,0,flags[name])
        if data:out.extend(data+bytes(rawsize-len(data)))
    exe=ROOT/"Jul-Transcripts.exe";exe.write_bytes(out)
    print(exe,len(out),"bytes")

if __name__=="__main__": build()
