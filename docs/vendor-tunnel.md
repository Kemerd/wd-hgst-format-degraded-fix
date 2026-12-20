# The ATA C3h vendor tunnel

HGST-platform SATA drives speak SCSI internally. They expose a vendor ATA command, `C3h`, that carries SCSI commands to a SATA drive. HUGO uses it for almost everything. This was worked out by running HUGO under `strace` and reading its `SG_IO` calls; it is not documented publicly as far as could be found.

The tunnel is what makes the diagnosis possible: a degraded drive refuses nearly every normal ATA command, but still answers SCSI INQUIRY, MODE SENSE, REQUEST SENSE and READ BUFFER through it.

## The four sub-commands

All are ATA command `C3h`, sent with the SAT ATA PASS-THROUGH(16) CDB (`85h`). The ATA **feature** register selects the step.

| Feature | Direction | Purpose | ATA PASS-THROUGH(16) CDB |
|---|---|---|---|
| `05h` | none | Initialise the tunnel | `85 06 00 00 05 00 00 00 00 00 00 00 00 00 c3 00` |
| `01h` | data-out, 12 bytes | Send a SCSI CDB (padded to 12 bytes) | `85 0c 06 00 01 00 01 00 0c 00 00 00 00 00 c3 00` |
| `02h` | data-in | Execute and fetch the data-in; sector count = sectors wanted | `85 0c 0e 00 02 HH LL 00 00 00 00 00 00 00 c3 00` |
| `02h` | data-out | Execute and send data-out (parameter lists) | `85 0c 06 00 02 00 01 00 00 00 00 00 00 00 c3 00` |
| `02h` | none | Execute a command with no data phase | `85 06 00 00 02 00 00 00 00 00 00 00 00 00 c3 00` |
| `03h` | data-in, 252 bytes | Fetch SCSI sense data for the last command | `85 0c 0e 00 03 00 01 00 fc 00 00 00 00 00 c3 00` |

`HH LL` is the sector count, high and low byte (512-byte sectors).

A command is: init (once per open), send CDB, execute. If the execute step returns an ATA error, fetch the sense.

## Sense data

Sense comes back in descriptor format (`72h`). The sense key, ASC and ASCQ are bytes 1 to 3. The drive's two-byte **unit error code (UEC)** is at bytes 50 and 51 of the 252-byte block; a short vendor descriptor `80 02 xx xx` carries the same code.

On the degraded drive, TEST UNIT READY returned:

```
72 03 31 00 ...  80 02 ff 14
```

That is Medium Error, *Medium Format Corrupted*, UEC `FF14`.

## With sg_raw

```sh
D=/dev/sg4
# init
sg_raw $D 85 06 00 00 05 00 00 00 00 00 00 00 00 00 c3 00
# send a 12-byte SCSI CDB held in cdb.bin (here INQUIRY VPD 03h: 12 01 03 00 ff 00 ...)
sg_raw -s 12 -i cdb.bin $D 85 0c 06 00 01 00 01 00 0c 00 00 00 00 00 c3 00
# execute, fetch one sector of data-in
sg_raw -r 512 -o out.bin $D 85 0c 0e 00 02 00 01 00 00 00 00 00 00 00 c3 00
# on error, fetch sense
sg_raw -r 252 -o sense.bin $D 85 0c 0e 00 03 00 01 00 fc 00 00 00 00 00 c3 00
```

## In Python

`tools/hgst_tunnel.py` implements `tun_init(fd)` and `tun_read(fd, cdb, nbytes)` over the `SG_IO` ioctl. `tools/drive_state.py` is a 30-line example that uses them.

## What worked through the tunnel on a degraded drive

| SCSI command | Result |
|---|---|
| INQUIRY (standard, and VPD 00, 03, 80, 83, 86, 87, 88, 8A, 8D, 90, 91, B0, B1, B2, D1, D2) | works |
| MODE SENSE (6 and 10) | works |
| READ CAPACITY(10) | works |
| REQUEST SENSE | works |
| READ BUFFER, descriptor mode | works |
| READ BUFFER mode `1Ch` (error history) | works; this is how the logs were pulled |
| MODE SELECT, FORMAT UNIT | work (this is the fix) |
| TEST UNIT READY | fails with `03/31/00`, UEC `FF14` |
| READ(10), VERIFY(10), READ LONG(10) | refused, UEC `FF14` |
| LOG SENSE, REPORT SUPPORTED OPERATION CODES | refused, UEC `FF14` |
| READ DEFECT DATA(10) | `05/24/00`, UEC `F823` |

## INQUIRY VPD page 03h: the drive's own account of its state

This page is described in WD's SAS OEM specification for the Ultrastar DC HC530. On the SATA drives it has the same layout.

| Offset | Size | Field |
|---|---|---|
| `0x18` | 8 | Firmware revision, ASCII |
| `0x24` | 12 | Internal build ID, ASCII |
| `0x34` | 18 | Build date and time, ASCII |
| `0xA8` | 4, big-endian | **Operating State** |
| `0xAC` | 4, big-endian | Functional Mode |
| `0xB0` | 4, big-endian | **Degraded Reason** (a UEC) |
| `0xB4` | 4, big-endian | **Broken Reason** (a UEC) |
| `0xB8` | 4, big-endian | Code Mode |

Operating State values, from the spec:

| Value | Name | Meaning |
|---|---|---|
| 0 | OM_BROKEN | Hardware failure detected |
| 1 | OM_DEGRADED | Soft failure, i.e. incomplete format. Motor still spinning |
| 2 | OM_INACCESSIBLE | Drive is good but motor is stopped |
| 3 | OM_STARTING | Motor is starting |
| 4 | OM_SPINNING | Motor started, reserved area not loaded yet |
| 5 | OM_NORMAL | Spinning and ready to read and write |
| 6 | OM_POWERSAVE | Ready, but in power save |
| 7 | OM_STOPPED | Came ready, now stopped |

Values seen:

| Drive | Operating State | Degraded Reason | Broken Reason |
|---|---|---|---|
| WD141KRYZ, before the fix | 1 (6 when idle) | `0000FF14` | 0 |
| WD141KRYZ, after the fix | 5 | 0 | 0 |
| Healthy WD201KRYZ, WD120EFAX, WD120EFBX | 5 | 0 | 0 |

A non-zero **Broken Reason** would mean the firmware believes there is a hardware fault. That is a different situation from the one described here.
