#!/usr/bin/env python3
"""Generic IM_* log reader.
Sub-header at section+0x80 (verified on LGEV/EPOL/LGME...):
  +00 u32le 0x3a   +04 u32be section length   +08 u32le payload length (= len-0xc)
  +0c u32le log id +10 char[4] tag            +14 u32 ?  +18 u16 ? +1a u16 'kind' (0x20 / 0x01 / 0x21 / 0x25)
  +1c u32le last timestamp?  +20 u32le counter (records ever written?) +24 u32be 0x10
payload at +0x28 (section offset 0xa8).
usage: imlog.py file SECTION [-s]   dump as 32-byte event records (ts,uec,temp,type,data[24]); -s sort by time
"""
import sys, struct
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import e6lg

def load(path, name):
    b, s = e6lg.get(path, name)
    hdr = b[0x80:0xa8]
    return b[0xa8:], hdr, s

def recs32(payload):
    for i in range(0, len(payload) - 31, 32):
        r = payload[i:i+32]
        ts, uec, temp, typ = struct.unpack('<IHBB', r[:8])
        yield i, ts, uec, temp, typ, r[8:]

def fmt(i, ts, uec, temp, typ, d):
    return '%06x ts=%08x uec=%04x t=%02x ty=%02x  %s' % (i, ts, uec, temp, typ, d.hex(' '))

if __name__ == '__main__':
    payload, hdr, s = load(sys.argv[1], sys.argv[2])
    print('# hdr', hdr.hex(' '))
    rs = list(recs32(payload))
    if '-s' in sys.argv:
        rs = [r for r in rs if r[1]]
        rs.sort(key=lambda r: r[1])
    for r in rs: print(fmt(*r))
