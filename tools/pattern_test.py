#!/usr/bin/env python3
"""Write or verify an LBA-tagged test pattern on a SCRATCH drive, to check whether a format moves or damages data.
Every 512-byte sector holds 32 copies of: 8-byte hash of (seed, LBA) + the 8-byte LBA. A sector that comes back
at the wrong place is recognised and reported with its offset.
Regions: 32 MiB at 0%, 25%, 50%, 75% and the end of the disk, plus 300 x 1 MiB at random 4K-aligned positions.

usage: sudo python3 pattern_test.py write /dev/disk/by-id/ata-MODEL_SERIAL SERIAL     (DESTROYS data in those regions)
       sudo python3 pattern_test.py read  /dev/disk/by-id/ata-MODEL_SERIAL SERIAL
The SERIAL argument must match the drive (checked) so the wrong disk cannot be written by accident.
"""
import sys, os, hashlib, struct, random, json, mmap
SEED = b"fftest-" + sys.argv[3].encode()
def sector(lba):
    t = hashlib.sha256(SEED + struct.pack("<Q", lba)).digest()[:8] + struct.pack("<Q", lba)
    return t * 32
def regions(nsec):
    R = []
    big = 32 * 2048            # 32 MiB in sectors
    for frac in (0, 0.25, 0.5, 0.75):
        R.append((int(nsec * frac) // 2048 * 2048, big))
    R.append((nsec - big, big))
    rnd = random.Random(1234)
    for _ in range(300):
        R.append((rnd.randrange(big, nsec - 2 * big) // 8 * 8, 2048))   # 1 MiB each, 4K aligned
    return R
def main():
    mode, dev, expect_serial = sys.argv[1], sys.argv[2], sys.argv[3]
    real = os.path.realpath(dev)
    ser = open(f"/sys/block/{os.path.basename(real)}/device/vpd_pg80", "rb").read()[4:].decode().strip()
    assert ser == expect_serial, f"serial mismatch: {ser!r}"
    fd = os.open(real, (os.O_RDWR if mode == "write" else os.O_RDONLY) | os.O_DIRECT)
    nsec = os.lseek(fd, 0, os.SEEK_END) // 512
    bad = 0; tot = 0; shifted = {}; errs = 0
    for start, n in regions(nsec):
        for off in range(0, n, 2048):
            lba0 = start + off
            m = mmap.mmap(-1, 2048 * 512)
            if mode == "write":
                m.write(b"".join(sector(l) for l in range(lba0, lba0 + 2048)))
                os.pwritev(fd, [m], lba0 * 512)
            else:
                try:
                    os.preadv(fd, [m], lba0 * 512)
                except OSError as e:
                    # retry sector-group wise (4K)
                    for g in range(0, 2048, 8):
                        mm = mmap.mmap(-1, 4096)
                        try:
                            os.preadv(fd, [mm], (lba0 + g) * 512); m[g*512:(g+8)*512] = mm[:]
                        except OSError:
                            errs += 8; m[g*512:(g+8)*512] = b"\xee" * 4096
                data = m[:]
                for i in range(2048):
                    s = data[i*512:(i+1)*512]; tot += 1
                    if s != sector(lba0 + i):
                        bad += 1
                        if s[:16] * 32 == s and s[:8] == hashlib.sha256(SEED + s[8:16]).digest()[:8]:
                            d = struct.unpack("<Q", s[8:16])[0] - (lba0 + i); shifted[d] = shifted.get(d, 0) + 1
                        elif len(shifted) < 0 : pass
            m.close()
    if mode == "write":
        os.fsync(fd); print("written sectors:", sum(n for _, n in regions(nsec)), "of", nsec)
    else:
        print(json.dumps({"checked": tot, "mismatch": bad, "read_errors": errs, "shifted_by": dict(sorted(shifted.items(), key=lambda kv: -kv[1])[:10])}))
main()
