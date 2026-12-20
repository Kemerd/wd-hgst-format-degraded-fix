#!/usr/bin/env python3
"""Reserved-area directory (DIR) + allocation table (FAT) decoder.
DIR payload (section+0xa0): u32 count=0xe2, then 16 x {u32 region_start, u32 0x10} (inference: one per head, HC530 has 16 heads),
   then u32 size of an un-numbered first file (1 block), then {u32 file_id, u32 size_blocks} entries (ids even, ascending) until zero.
FAT payload (section+0xa0): u32 n_extents, then {u32 start_block, u32 nblocks} extents.
   Walking the files in DIR order: copy A extents until the file size is reached, then copy B extents likewise. [verified: sums line up for all files]
Addresses of the form 0xE0000000|block seen in IM_EPOL / IM_LGME match these block numbers (inference, supported by hits landing inside extents).
usage: rafs.py            -> table
       rafs.py ADDR...    -> which file contains reserved block ADDR (hex, with or without the E0 prefix)
"""
import sys, struct
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import e6lg
EH='eh/eh_80.bin'
def load(path=EH):
    d,_ = e6lg.get(path,'DIR'); f,_ = e6lg.get(path,'FAT')
    n = struct.unpack_from('<I', d, 0xa0)[0]
    regions = [struct.unpack_from('<II', d, 0xa4+8*i) for i in range(16)]
    p = 0xa4+8*16; files=[[-1, struct.unpack_from('<I', d, p)[0], [], []]]; p += 4
    while p+8 <= len(d):
        fid, sz = struct.unpack_from('<II', d, p); p += 8
        if fid == 0 and sz == 0 and len(files)>1: break
        files.append([fid, sz, [], []])
    if files[-1][1]==0 and files[-1][0]!=0: pass
    nx = struct.unpack_from('<I', f, 0xa0)[0]
    q = 0xa4; ext=[]
    for i in range(nx//2 if False else 100000):
        if q+8 > len(f): break
        s,l = struct.unpack_from('<II', f, q); q += 8
        if s==0 and l==0: break
        ext.append((s,l))
    k=0; ok=True
    for fl in files:
        for copy in (2,3):
            tot=0
            while tot < fl[1] and k < len(ext):
                fl[copy].append(ext[k]); tot += ext[k][1]; k += 1
            if tot != fl[1]: ok=False
    return regions, files, ext, k, ok, n, nx
def find(files, blk):
    for fid, sz, a, b in files:
        for nm, exts in (('A',a),('B',b)):
            off=0
            for s,l in exts:
                if s <= blk < s+l: return fid, nm, off+blk-s, sz
                off += l
    return None
if __name__=='__main__':
    regions, files, ext, used, ok, n, nx = load()
    if len(sys.argv)>1:
        for a in sys.argv[1:]:
            v=int(a,16)&0x1fffffff
            print(a, '->', find(files, v) and 'file id %#x copy %s block offset %#x of %#x' % find(files, v))
    else:
        print('dir count field %#x, files parsed %d, fat count field %#x, extents %d, consumed %d, sums consistent=%s' % (n, len(files), nx, len(ext), used, ok))
        print('regions:', ' '.join('%#x' % r[0] for r in regions))
        for fid, sz, a, b in files:
            print('id %#05x size %#7x  A=%s  B=%s' % (fid, sz, ','.join('%#x+%#x'%e for e in a), ','.join('%#x+%#x'%e for e in b)))
