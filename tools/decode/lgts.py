#!/usr/bin/env python3
"""IM_LGTS decoder: 16-byte records {u32 ts; u16 0; u8 temp; u8 0; u16 type; u48 wallclock_ms (type 2 only)} (same 8-byte prefix as the 32-byte event records).
type 1 = power-up marker (ts matches IM_EPOL type-0x10 records), type 2 = wall-clock stamp (ms since 1970, i.e. ATA SET DATE & TIME value) -- inference."""
import sys, struct, datetime
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import imlog
def recs(path='eh/eh_80.bin'):
    p,h,s = imlog.load(path,'IM_LGTS')
    out=[]
    for i in range(0,len(p)-15,16):
        ts=struct.unpack_from('<I',p,i)[0]; temp=p[i+6]; typ=struct.unpack_from('<H',p,i+8)[0]; wc=int.from_bytes(p[i+10:i+16],'little')
        out.append((ts,typ,wc,temp,i))
    k=max(range(len(out)),key=lambda j:(out[j][0],j))
    return out[k+1:]+out[:k+1]
if __name__=='__main__':
    for ts,typ,wc,temp,i in recs():
        w = datetime.datetime.fromtimestamp(wc/1000, datetime.timezone.utc).isoformat() if typ==2 else ''
        print('%05x ts=%08x %9.3fh type=%d temp=%d %s'%(i,ts,ts/72000,typ,temp,w))
