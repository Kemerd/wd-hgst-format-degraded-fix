#!/usr/bin/env python3
"""Read-only: ask a WD/HGST-firmware SATA drive for its internal state through the
ATA C3h SCSI tunnel (INQUIRY VPD page 03h). Sends no write or format command.
usage: sudo python3 drive_state.py /dev/sgN
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hgst_tunnel as t

OPSTATE = {0: "OM_BROKEN (hardware failure)", 1: "OM_DEGRADED (soft failure, e.g. incomplete format)",
           2: "OM_INACCESSIBLE (motor stopped)", 3: "OM_STARTING", 4: "OM_SPINNING (reserved area not loaded)",
           5: "OM_NORMAL", 6: "OM_POWERSAVE (ready, idle)", 7: "OM_STOPPED"}

fd = os.open(sys.argv[1], os.O_RDWR)
t.tun_init(fd)
d, err = t.tun_read(fd, [0x12, 0x00, 0x00, 0x00, 0x60, 0x00], 96)
if err:
    sys.exit("standard INQUIRY through the tunnel failed (not HGST firmware?): " + err)
print("drive      :", bytes(c if 32 <= c < 127 else 46 for c in d[8:44]).decode())
d, err = t.tun_read(fd, [0x12, 0x01, 0x03, 0x00, 0xff, 0x00], 512)
if err:
    sys.exit("VPD 03h failed: " + err)
be = lambda o: int.from_bytes(d[o:o + 4], "big")
print("firmware   :", bytes(c if 32 <= c < 127 else 46 for c in d[24:32]).decode(),
      "| build", bytes(c if 32 <= c < 127 else 32 for c in d[52:70]).decode().strip())
print("op state   : %d  %s" % (be(0xa8), OPSTATE.get(be(0xa8), "?")))
print("func mode  : 0x%08x" % be(0xac))
print("degraded   : 0x%04x  %s" % (be(0xb0), "(none)" if not be(0xb0) else "<- unit error code, look it up in the WD OEM spec"))
print("broken     : 0x%04x" % be(0xb4))
d, err = t.tun_read(fd, [0x5a, 0x10, 0x00, 0xff, 0, 0, 0, 0, 0x40, 0], 512)
if not err:
    print("blocks     : %d x %d bytes" % (int.from_bytes(d[8:16], "big"), int.from_bytes(d[20:24], "big")))
