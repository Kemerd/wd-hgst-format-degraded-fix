# Diagnosis

## The drive and how it failed

- WD Gold 14 TB, `WDC WD141KRYZ-01C66B0`, firmware `01.01H01`, internal build 07/16/19, code branch `ccb7t/R240/LEE4K`. About 40,265 power-on hours and 2,500 power cycles.
- It was a plain NTFS data drive in a Windows PC.
- Over one session the PC was hard-restarted 30 to 40 times while BIOS settings were being changed and a RAID card was being cross-flashed to an IT-mode HBA.
- Afterwards Windows no longer mounted it and offered to initialise it.

Test setup: Linux, the drive on an LSI SAS3008 HBA in IT mode (`mpt3sas`). The same symptoms appeared on a motherboard SATA port.

## Step 1: keep the operating system off it

When the kernel attaches the disk it tries to read the partition table, the read fails, and the HBA resets the drive and may mark it offline. To work with it:

```sh
# detach the sd driver from this one device (H:C:T:L from lsscsi)
echo -n 11:0:0:0 | sudo tee /sys/bus/scsi/drivers/sd/unbind
# if the device was marked offline
echo running | sudo tee /sys/class/scsi_generic/sg4/device/state
```

Everything after that goes through the pass-through device (`/dev/sgN`).

## Step 2: what works and what doesn't

| Works | Fails with ATA status `0x51`, error `0x40`, in ~30 ms |
|---|---|
| IDENTIFY DEVICE | Every READ and READ VERIFY, at 20+ LBAs across the disk |
| CHECK POWER MODE | FLUSH CACHE EXT |
| SMART RETURN STATUS (healthy) | READ NATIVE MAX ADDRESS EXT |
| SMART READ DATA (attributes) | SANITIZE STATUS |
| READ BUFFER | STANDBY IMMEDIATE, IDLE IMMEDIATE |
| GP logs `10h`, `11h`, `30h` | SMART self-test start, SMART thresholds, SMART log directory |
| | GP logs `04h`, `2Fh` |

SMART attributes: 1 reallocated, 8 pending (one 4K physical sector), helium 100, zero CRC errors, zero link errors on the HBA.

Three things in that table point away from hardware:

- The failures take 30 ms. Real read errors take seconds of retries.
- They are identical at every LBA.
- Commands that touch no media at all, like FLUSH and STANDBY, fail the same way.

Sector 0 was not the problem, and neither was the partition table: nothing on the disk could be read, so there was nothing to repair at the filesystem level.

## Step 3: ask the firmware

WD's HUGO utility lists the drive as an HGST device. Tracing HUGO showed it talks to the drive through ATA vendor command `C3h`, a tunnel for SCSI commands ([vendor-tunnel.md](vendor-tunnel.md)). Through that tunnel:

- **TEST UNIT READY** → sense `72 03 31 00`, vendor descriptor `80 02 ff 14`. Medium Error, *Medium Format Corrupted*, unit error code `FF14`.
- **INQUIRY VPD 03h** → Operating State 1 (`OM_DEGRADED`), Degraded Reason `0xFF14`, Broken Reason 0.

A healthy WD Gold 20 TB in the same machine reported Operating State 5 and zeros.

The codes, from WD's Ultrastar DC HC530 SAS OEM specification:

| UEC | Text | Sense |
|---|---|---|
| `FF68` | EpoMgr: Flash Header Not Written | `03/31/01` Indirection System Failure |
| `FF14` | IndSys: Drive Not Loaded - IM Format Failed | `03/31/00` Medium Format Corrupted |

The neighbouring codes read like the steps of a rebuild: `FF12` Layout Failed, `FF13` DMM Format Failed, `FF14` IM Format Failed, `FF15` Pseudo Write Failed, `FF16` Full drop Failed, `FF17` EPO Format Failed, `FF18` Set IM Valid Failed, `FF19` Bring Online failed. `FF60`–`FF68` are flash errors in the emergency power-off manager.

## Step 4: pull the drive's own logs

HUGO's `logdump` aborts on a degraded drive (it stops when TEST UNIT READY fails). The same data can be read directly with SCSI READ BUFFER mode `1Ch` (error history): buffer ID `00h` is a directory, and IDs `10h`–`EFh` are the log buffers. `tools/hgst_tunnel.py` does this read-only. The container and record formats are in [log-format.md](log-format.md).

## The timeline in the logs

Timestamps are power-on time in 50 ms ticks. Hours below are power-on hours.

| Hours | What the logs show |
|---|---|
| 32,297.6 | First unrecovered read at LBA `0x64BC2B720` (cyl 503695, head 9, sector 96), found by background scan. This is the long-standing pending sector, in the user area at about 98% of the LBA range. It recurs about every 1,000 hours and is unrelated to the failure. |
| 40,257.99 | Last power-up with a normal emergency-power-off (EPO) record. The drive is still doing work half an hour later. |
| 40,258.67 | Next power-up: no EPO record, and none on any of the 53 power-ups after it. Other logs keep being written. |
| 40,258.69 | Oldest surviving event-log entry. Already `FF68`, sense `03/31/01`, on ordinary boot-time commands. |
| 40,260.47 | One boot reports `FF14`, sense `03/31/00`. |
| 40,260.51 | Back to `FF68` for 37 power-ups. |
| 40,264.98 | `FF14` on every boot from here until the fix. |

Other findings:

- **Dirty power-offs alone were routine.** The drive had logged about 730 unclean power-ups in its life and recovered from every one. The last EPO record is structurally the same as 54 earlier ones that were followed by normal operation.
- **No host command triggered the rebuild.** In this state every command fails and is logged. No format, sanitize or security command appears before the first `FF14`.
- **No unrecovered error is logged against the reserved area.** The few reserved-area entries near the failure are recovered ones (shock sensor `17B4`, read/write abort `1EF6`).
- **The two codes alternate.** `FF68` and `FF14` look like two outcomes of the same power-up sequence, not a one-way progression. What selects between them was not determined.
- **The factory defect list was fully readable** (5.4 MB returned), which showed early on that the heads and the reserved area were working.

## Conclusion, and how sure it is

Established:

- The drive was in WD's Format Degraded state with reason `FF14`, by its own report.
- No hardware fault was indicated: Broken Reason 0, clean link, readable reserved area, SMART healthy.
- A fast format cleared the state and the user data was where it had been.

Inferred, not proven:

- That the root cause was an emergency power-off save to flash that never completed during one of the hard restarts. This rests on the meaning of `FF68` and on the EPO log going silent at exactly that power-up.
- That the internal map only tracks exceptions (data staged in a cache area), which is why rebuilding it empty lost nothing visible. WD does not document the indirection system for these CMR drives.

Not determined:

- Why the firmware's own rebuild attempts kept failing when the same rebuild, requested by a format command, succeeded at the first try.
- The state of the EPO area in the board's flash. The board was never read with a programmer.
