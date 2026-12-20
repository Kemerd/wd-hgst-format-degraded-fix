#!/usr/bin/env python3
"""E6LG container parser for WD/HGST error-history buffers (READ BUFFER 1Ch dumps).
usage: e6lg.py file.bin            -> list segments + sections
       e6lg.py file.bin NAME [n]   -> hexdump section NAME (n-th occurrence, default 0) to stdout (raw with -r)
Importable: segments(data), sections(data), get(path, name, idx=0)
"""
import struct, sys

def segments(data):
    """yield (seg_off, seg_len, header_dict). Segments are back to back; each starts with E6LG."""
    off = 0
    while off + 0x50 <= len(data) and data[off:off+4] == b'E6LG':
        ln = struct.unpack('>I', data[off+4:off+8])[0]
        h = dict(off=off, len=ln,
                 f08=struct.unpack('>I', data[off+8:off+12])[0],
                 f0c=struct.unpack('>I', data[off+12:off+16])[0],
                 fw=data[off+0x12:off+0x1a].decode('latin1'),
                 serial=data[off+0x1a:off+0x22].decode('latin1'),
                 raw=data[off:off+0x50])
        yield off, ln, h
        if ln == 0: break
        off += ln
        # segments may be padded; search forward for next magic on 16-byte alignment
        if data[off:off+4] != b'E6LG':
            nxt = data.find(b'E6LG', off)
            if nxt < 0: break
            off = nxt

def sections(data):
    """yield dict(seg, name, off(abs), len, avail) for every directory entry of every segment"""
    for si, (so, sl, h) in enumerate(segments(data)):
        p = so + 0x80
        while p + 16 <= len(data):
            e = data[p:p+16]
            if e[:8] == b'\0'*8: break
            name = e[:8].decode('latin1').rstrip()
            o, l = struct.unpack('>II', e[8:])
            yield dict(seg=si, name=name, off=so+o, len=l, avail=max(0, min(l, len(data)-(so+o))))
            p += 16

def get(path, name, idx=0):
    data = open(path, 'rb').read()
    hits = [s for s in sections(data) if s['name'] == name]
    s = hits[idx]
    return data[s['off']:s['off']+s['len']], s

def hexdump(b, base=0):
    prev = None; star = False
    for i in range(0, len(b), 16):
        row = b[i:i+16]
        if row == prev and i + 16 < len(b):
            if not star: print('*'); star = True
            continue
        star = False; prev = row
        print('%08x: %-48s %s' % (base+i, row.hex(' '), ''.join(chr(c) if 32 <= c < 127 else '.' for c in row)))

if __name__ == '__main__':
    data = open(sys.argv[1], 'rb').read()
    if len(sys.argv) == 2:
        for so, sl, h in segments(data):
            print('SEG off=%#x len=%#x hdr=%s' % (so, sl, h['raw'].hex()))
        for s in sections(data):
            print('  seg%d %-8s off=%#010x len=%#x%s' % (s['seg'], s['name'], s['off'], s['len'], '' if s['avail']==s['len'] else ' TRUNC avail=%#x' % s['avail']))
    else:
        raw = '-r' in sys.argv
        args = [a for a in sys.argv[2:] if a != '-r']
        b, s = get(sys.argv[1], args[0], int(args[1]) if len(args) > 1 else 0)
        if raw: sys.stdout.buffer.write(b)
        else: hexdump(b)
