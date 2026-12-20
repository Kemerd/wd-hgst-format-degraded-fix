#!/usr/bin/env python3
"""Read-only pull of the drive's error-history buffers (SCSI READ BUFFER mode 1Ch)
through the HGST ATA vendor tunnel (ATA command C3h). Sends no write/format commands.
usage: hgst_tunnel.py /dev/sgN outdir [bufid_hex ...]
"""
import ctypes, fcntl, os, struct, sys, time

SG_IO = 0x2285
SG_DXFER_NONE, SG_DXFER_TO_DEV, SG_DXFER_FROM_DEV = -1, -2, -3


class SgIoHdr(ctypes.Structure):
    _fields_ = [("interface_id", ctypes.c_int), ("dxfer_direction", ctypes.c_int),
                ("cmd_len", ctypes.c_ubyte), ("mx_sb_len", ctypes.c_ubyte),
                ("iovec_count", ctypes.c_ushort), ("dxfer_len", ctypes.c_uint),
                ("dxferp", ctypes.c_void_p), ("cmdp", ctypes.c_void_p),
                ("sbp", ctypes.c_void_p), ("timeout", ctypes.c_uint),
                ("flags", ctypes.c_uint), ("pack_id", ctypes.c_int),
                ("usr_ptr", ctypes.c_void_p), ("status", ctypes.c_ubyte),
                ("masked_status", ctypes.c_ubyte), ("msg_status", ctypes.c_ubyte),
                ("sb_len_wr", ctypes.c_ubyte), ("host_status", ctypes.c_ushort),
                ("driver_status", ctypes.c_ushort), ("resid", ctypes.c_int),
                ("duration", ctypes.c_uint), ("info", ctypes.c_uint)]


def sg(fd, cdb, direction, data=b"", rlen=0):
    cdb_b = ctypes.create_string_buffer(bytes(cdb), len(cdb))
    sense = ctypes.create_string_buffer(64)
    if direction == SG_DXFER_TO_DEV:
        buf = ctypes.create_string_buffer(data, len(data)); n = len(data)
    elif direction == SG_DXFER_FROM_DEV:
        buf = ctypes.create_string_buffer(rlen); n = rlen
    else:
        buf = None; n = 0
    h = SgIoHdr(interface_id=ord('S'), dxfer_direction=direction, cmd_len=len(cdb),
                mx_sb_len=64, dxfer_len=n,
                dxferp=ctypes.cast(buf, ctypes.c_void_p) if buf else None,
                cmdp=ctypes.cast(cdb_b, ctypes.c_void_p),
                sbp=ctypes.cast(sense, ctypes.c_void_p), timeout=30000)
    fcntl.ioctl(fd, SG_IO, h)
    ok = (h.status == 0 and h.host_status == 0 and h.driver_status == 0)
    return ok, (buf.raw[:n - h.resid] if direction == SG_DXFER_FROM_DEV else b""), sense.raw[:h.sb_len_wr]


def tun_init(fd):
    sg(fd, [0x85, 0x06, 0, 0, 0x05, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xc3, 0], SG_DXFER_NONE)


def tun_read(fd, scsi_cdb, nbytes):
    """send a SCSI CDB (<=12 bytes) through the tunnel and fetch nbytes of data-in"""
    cdb12 = bytes(scsi_cdb) + bytes(12 - len(scsi_cdb))
    ok, _, s = sg(fd, [0x85, 0x0c, 0x06, 0, 0x01, 0, 0x01, 0, 0x0c, 0, 0, 0, 0, 0, 0xc3, 0], SG_DXFER_TO_DEV, cdb12)
    if not ok:
        return None, "cdb-send failed " + s.hex()
    secs = (nbytes + 511) // 512
    ok, d, s = sg(fd, [0x85, 0x0c, 0x0e, 0, 0x02, (secs >> 8) & 0xff, secs & 0xff, 0, 0, 0, 0, 0, 0, 0, 0xc3, 0],
                  SG_DXFER_FROM_DEV, rlen=secs * 512)
    if not ok:
        _, sd, _ = sg(fd, [0x85, 0x0c, 0x0e, 0, 0x03, 0, 0x01, 0, 0xfc, 0, 0, 0, 0, 0, 0xc3, 0], SG_DXFER_FROM_DEV, rlen=252)
        return None, "data fetch failed ata=" + s.hex() + " scsi=" + sd[:4].hex() + " uec=" + sd[50:52].hex()
    return d[:nbytes], None


def main():
    dev, outdir = sys.argv[1], sys.argv[2]
    want = [int(x, 16) for x in sys.argv[3:]]
    os.makedirs(outdir, exist_ok=True)
    fd = os.open(dev, os.O_RDWR)
    tun_init(fd)
    d, err = tun_read(fd, [0x3c, 0x1c, 0x00, 0, 0, 0, 0, 0x02, 0x00, 0], 512)
    if err:
        sys.exit("directory: " + err)
    open(os.path.join(outdir, "directory.bin"), "wb").write(d)
    dlen = struct.unpack(">H", d[30:32])[0]
    entries = []
    for i in range(32, 32 + dlen, 8):
        bid, _, _, _, ln = struct.unpack(">BBBBI", d[i:i + 8])
        entries.append((bid, ln))
    print("directory:", ", ".join(f"{b:02x}h={l}" for b, l in entries), flush=True)
    CH = 0x8000
    for bid, ln in entries:
        if want and bid not in want:
            continue
        path = os.path.join(outdir, f"eh_{bid:02x}.bin")
        t0 = time.time(); got = 0
        with open(path, "wb") as f:
            off = 0
            while off < ln:
                n = min(CH, ln - off)
                cdb = [0x3c, 0x1c, bid, (off >> 16) & 0xff, (off >> 8) & 0xff, off & 0xff,
                       (n >> 16) & 0xff, (n >> 8) & 0xff, n & 0xff, 0]
                d, err = tun_read(fd, cdb, n)
                if err:
                    print(f"  buffer {bid:02x}h offset {off}: {err}", flush=True)
                    break
                f.write(d); got += len(d); off += n
        print(f"buffer {bid:02x}h: {got}/{ln} bytes in {time.time() - t0:.1f}s -> {path}", flush=True)
    os.close(fd)


if __name__ == "__main__":
    main()
