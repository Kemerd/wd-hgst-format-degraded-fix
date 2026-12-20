#!/usr/bin/env python3
"""List IM_* log sub-headers (first segment only) for a dump file."""
import sys, struct
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import e6lg
for path in sys.argv[1:]:
    data = open(path,'rb').read()
    print('==', path)
    for s in e6lg.sections(data):
        if s['seg'] != 0 or s['len'] == 0: continue
        b = data[s['off']:s['off']+min(s['len'],0x100)]
        if s['name'].startswith('IM_'):
            print('%-8s off=%#x len=%#x  first16=%s' % (s['name'], s['off'], s['len'], b[:16].hex()))
            print('     @0x80: %s' % b[0x80:0xa8].hex(' '))
