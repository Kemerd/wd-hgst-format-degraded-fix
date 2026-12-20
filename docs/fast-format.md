# The fast format: what is sent, and how it was tested

## What WD's documentation says

From the Ultrastar DC HC530 SAS OEM specification (the SATA drives share the firmware platform):

- A drive whose format was interrupted or failed "enters a degraded mode of operation in which reading and writing are prohibited. To exit the degraded mode, another FORMAT UNIT command must be sent by the Initiator and completed successfully by the Target."
- Fast format: "The device server initializes the medium without overwriting the medium (i.e., resources for managing medium access are initialized and the medium is not written)."
- The vendor mode page bit: "FFMT (Fast Format Enable) bit allows the formatting of the drive without any writes to the customer media."
- The two named hazards: an unrecoverable read "will most likely happen if the block size is changed as every LBA will contain data of an incorrect length and apparently an incorrect starting point. It is also possible to generate an uncorrectable data error without changing block sizes if the defect list is shortened and previously bad blocks become visible in the customer address space."
- And the blanket warning: "ALL DATA ON THE DRIVE WILL BE LOST as the result of any format operation."

The SATA specification's own format command, ATA `F7h` Format Unit, "initializes all user data sectors". That one is destructive and is **not** what is used here. The SATA-native fast-format path is SET SECTOR CONFIGURATION EXT (`B2h`), which needs the Sector Configuration log (`2Fh`); that log was unreadable on the degraded drive. HUGO sidesteps both by sending the SCSI FORMAT UNIT through the vendor tunnel.

## What HUGO actually sends

`hugo format -s <serial> --fastformat -b 512`, traced with `strace -f -e trace=ioctl -v -x -s 1200`. Everything goes through the ATA `C3h` tunnel ([vendor-tunnel.md](vendor-tunnel.md)). The decoded trace is in [`traces/hugo_fastformat_decoded.txt`](../traces/hugo_fastformat_decoded.txt).

### 1. Identify the firmware

```
INQUIRY VPD 03h        12 01 03 00 c0 00
```

### 2. Read the vendor mode page

```
MODE SENSE(10)         5a 10 00 00 00 00 00 00 00 00      (no data requested)
MODE SENSE(6)          1a 00 00 ff 02 00                  -> 1d 00 00 00
MODE SENSE(6)          1a 00 00 ff 1e 00                  -> 30 bytes:
   1d 00 10 08                      mode parameter header, 8-byte block descriptor follows
   ff ff ff ff 00 00 02 00          block descriptor: block length 0x200 = 512
   c0 ff 00 0e                      page 00h, subpage FFh, 14 bytes
   00 00 00 02 00 00 00 00 00 78 16 14 00 00
```

### 3. Write the page back with fast format enabled

```
MODE SELECT(10)        55 10 00 00 00 00 00 00 2a 00      (PF=1, 42 bytes)
   00 00 00 00 01 00 00 10          header: LONGLBA=1, 16-byte block descriptor
   00 00 00 06 5d e0 00 00          number of blocks (here 27,344,764,928: the drive's current size)
   00 00 00 00 00 00 02 00          block length 512
   c0 ff 00 0e
   00 00 00 02 00 00 00 00 00 78 16 14 08 00
                                         ^^ was 00: bit 3 = FFMT, fast format enable
```

The block count and block length are restated exactly as the drive already reports them. Nothing about the geometry changes.

### 4. Format

```
FORMAT UNIT            04 18 00 00 00 00
   parameter list:     00 b2 00 00
```

| Field | Value | Meaning |
|---|---|---|
| CDB byte 1 = `18h` | FMTDATA = 1 | A parameter list follows |
| | CMPLST = 1 | The existing grown defect list (GList) is discarded |
| | Defect list format = 0 | No defect descriptors |
| Header byte 1 = `B2h` | FOV = 1 | Use the option bits below |
| | DPRY = 0 | Primary (factory) defect list is used |
| | DCRT = 1 | No certification pass |
| | STPF = 1 | Stop on a defect-list error |
| | IMMED = 1 | Return at once, format runs in the background |
| Header bytes 2–3 = 0 | | Defect list length zero |

### 5. Poll

REQUEST SENSE data is fetched once a second. While formatting it reads `72 02 04 04` (Not Ready, Format In Progress, UEC `F504`), then `72 00 00 00`.

| Drive | Time to complete |
|---|---|
| WD120EFAX (healthy) | 47 s |
| WD120EFBX (helium-depleted) | 146 s |
| WD141KRYZ (degraded, `FF14`) | 89 s |

## The defect-list question

The drive keeps two lists:

- **PList**: factory defects. This fixes the layout, meaning where each logical sector physically sits. The format keeps it.
- **GList**: sectors reallocated in service. Each entry redirects one sector to a spare. It does not move anything else.

HUGO's default discards the GList. Observed effect:

- The helium-depleted test drive had 10 fresh reallocations near LBA 0 before the format. Afterwards the reallocated count read 0, those sectors were unreadable, and the backup GPT header on the **last** sector of the disk was still in the correct place. So discarding grown defects did not shift the layout.
- On the recovered 14 TB, the reallocated count went from 1 to 0 and the data stayed in place.

`--merge` folds the GList into the PList. By the specification's description that changes the layout, so it was not used and should not be for data recovery.

## Tests on scratch drives

Both test drives were WD Red 12 TB, HGST platform, internal code branch `ccb7` (the 14 TB is `ccb7t`).

### Test 1: WD120EFBX-68B0EN0, helium level 1 (failed)

The drive could read but not write: the first pattern write failed and it reallocated 10 sectors in seconds. It was still useful:

- The trace captured the full command sequence.
- The format completed and the drive returned to normal state.
- An existing backup GPT header at the last LBA survived in place.

### Test 2: WD120EFAX-68UNTN0, healthy

1. Wrote an LBA-tagged pattern with `tools/pattern_test.py`: 942,080 sectors in 305 regions. Five 32 MiB regions at 0%, 25%, 50%, 75% and the end of the disk, plus 300 one-megabyte regions at random 4K-aligned positions. Each 512-byte sector holds its own LBA and a hash of it, so a shifted sector is identifiable by how far it moved.
2. Read back with caches dropped: 0 mismatches.
3. Fast format with HUGO: success in 47 s.
4. Read back: **0 mismatches, 0 read errors, 0 shifted**.
5. Unplugged and replugged the drive (power cycle count 2 to 3). Read back: **0 mismatches**.

### Then the degraded drive

Pre-flight, read-only: the drive answered every query HUGO makes before a format, reported 512-byte blocks and the correct block count, and showed the fast-format bit off. Then the format. Afterwards:

- VPD 03h: Operating State 5, Degraded Reason 0.
- LBA 0: protective MBR. LBA 1: GPT header, CRC valid. Partition entries CRC valid. Backup header at the last LBA, correct.
- NTFS boot sector at the partition start; volume mounted read-only with `ntfs-3g -o ro,norecover`.

## Sending it without HUGO

The sequence is three SCSI commands over the tunnel, so it can be scripted with `tools/hgst_tunnel.py` plus a data-out helper. No such script is included, on purpose: HUGO is the tool that was tested, and a typo in a hand-rolled MODE SELECT (wrong block count or block size) is exactly the mistake the specification warns will make data unreadable. If you do script it, read the page first and write back the same bytes with only the FFMT bit changed.
