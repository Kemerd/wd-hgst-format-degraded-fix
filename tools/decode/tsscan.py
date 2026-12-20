#!/usr/bin/env python3
"""Scan every section (first segment) of the dump files for LE u32 values in a timestamp window.
usage: tsscan.py LO HI [files...]   (hex). Timestamps are power-on time in 50 ms ticks (ts/72000 = hours)."""
import sys, struct, glob
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import e6lg
lo, hi = int(sys.argv[1],16), int(sys.argv[2],16)
files = sys.argv[3:] or sorted(glob.glob('eh/eh_*.bin'))
for path in files:
    data = open(path,'rb').read()
    for s in e6lg.sections(data):
        if s['seg'] or not s['len']: continue
        b = data[s['off']:s['off']+s['len']]
        hits=[]
        # only need byte 3 == 0xac style prefilter: brute force over all offsets
        hb = struct.pack('<I', lo)[3]
        i = b.find(bytes([hb]), 3)
        while i >= 0:
            v = struct.unpack_from('<I', b, i-3)[0]
            if lo <= v <= hi: hits.append((i-3, v))
            i = b.find(bytes([hb]), i+1)
        if hits:
            al = sum(1 for o,v in hits if o%4==0)
            print('%s %-8s hits=%d aligned4=%d min=%08x max=%08x first_off=%#x last_off=%#x' % (path.split('/')[-1], s['name'], len(hits), al, min(v for o,v in hits), max(v for o,v in hits), hits[0][0], hits[-1][0]))
