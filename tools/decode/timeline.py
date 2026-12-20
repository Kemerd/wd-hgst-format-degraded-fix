#!/usr/bin/env python3
"""Time-ordered dump of any 32-byte-record IM log (IM_LGEV, IM_EPOL, IM_LGME, IM_LGHW, IM_LGLI ...).
usage: timeline.py SECTION [file]      default file eh_80.bin
Record: u32 ts (50 ms ticks of power-on time; ts/72000 = hours), u16 UEC, u8 temp(?), u8 type, 24 data bytes.
Known types (see report for evidence level):
 IM_LGEV 0x0d failed host cmd: d[0:3]=sense key/asc/ascq, d[4:8]=LBA lo, d[10:12]=ATA status/error, d[12]=ATA cmd, d[13]=device, d[16:20]=LBA lo, d[20:22]=count
 IM_LGEV 0x0f d[0]=0x1e: host SET FEATURES (d[1]=subcommand, d[2]=count): 03 46=UDMA6, 03 0c=PIO4, 03 00=PIO default (host/BIOS boot),
              02=write cache on, 82=off, aa=read look-ahead on, 10 02=SATA DMA auto-activate, 90 03=DIPM off, 05 fe=APM, 66=keep settings, c3=sense data reporting
 IM_LGEV 0x05 result of a vendor-tunnel SCSI command
 IM_EPOL 0x10 power-up record: d[0:4]=dirty-shutdown (EPO) counter, d[8:12]=flags (00040004 clean, c0xx30xx after EPO), d[12:16]=u16 range advancing by 0x20
 IM_EPOL 0x11 after a dirty shutdown: d[0:4],d[4:8]=location in flight (0xE0000000|reserved block, or user LBA lo / PBA lo), d[18]=SCSI-style opcode (2a write, 28 read, ff none)
 IM_LGME 0x20 media error: d[0]=opcode (28 host read, ff/f8/fb internal), d[4:8]=LBA lo, d[8:12]=PBA lo, d[12]=LBA bits 32+, d[16:20]=cylinder, d[20]=head, d[22:24]=sector
"""
import sys
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import imlog
sec = sys.argv[1]; path = sys.argv[2] if len(sys.argv) > 2 else 'eh/eh_80.bin'
p, h, s = imlog.load(path, sec)
rs = [r for r in imlog.recs32(p)]
k = max(range(len(rs)), key=lambda j: (rs[j][1], j))
for r in rs[k+1:] + rs[:k+1]:
    if r[1]: print('%9.3fh ' % (r[1]/72000), imlog.fmt(*r))
