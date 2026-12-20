# What didn't work, and what was ruled out

Recorded so nobody repeats it.

## Wrong theories

| Theory | Why it was wrong |
|---|---|
| Sector 0 or the partition table is corrupt, so Windows can't see the volume | Every LBA failed, not just the first sectors. There was nothing readable to repair. After the fix the partition table turned out to be intact. |
| The 8 pending sectors mean the drive is failing mechanically | They were one long-known 4K sector at 98% of the LBA range. The failures were instant and universal, which media damage never is. |
| The pending sector sits inside the drive's own map area and blocks the rebuild | The logs place it in the user area and show no unrecovered error against the reserved area. |
| Dirty PCB contacts | Cleaning changed nothing. Link error counters were zero throughout. |
| A PCB swap would help | The fault was not on the board in any way a swap fixes, and on these drives the ROM and adaptive data are tied to the unit. Spare boards of a neighbouring generation (`004-0B41714` against the drive's `006-0B40385`) are not interchangeable anyway. |
| The chkdsk at boot, or Secure Boot changes, damaged it | No evidence. The drive's log shows the firmware started refusing commands at a power-up, with no host command preceding it. |

## Things that failed or were refused

- **SMART short self-test:** the drive refused to start it.
- **Spin down and up by command:** STANDBY IMMEDIATE and IDLE IMMEDIATE were refused.
- **`hugo logdump`:** aborts with "Error code not mapped: -69635", because it stops when TEST UNIT READY fails. The same data was pulled with READ BUFFER mode `1Ch` directly.
- **HUGO in general:** it has no command to dump ROM or flash, and none to rebuild the map other than the format.
- **Reading the SATA Sector Configuration log (`2Fh`):** refused, which rules out the SATA-native fast-format command.
- **READ LONG, READ DEFECT DATA, LOG SENSE through the tunnel:** refused.

## Ideas considered and not pursued

- **Dumping the board's SPI flash with a CH341A** to inspect the emergency power-off area. It became unnecessary. The plan was: dump, power-cycle, dump again, and diff. The log sections first assumed to describe the flash (`FIMG`, `FCOD`, `IM_FLLG`) turned out to be geometry data and an error table.
- **Forging an emergency power-off record** that tells the firmware the last shutdown was clean. The record format is undocumented, WD's code list implies Reed-Solomon protection ("Flash RS Syndrome") and a sequence ID that must match the on-disk copy ("Context Sequence ID Mismatch"). Not attempted.
- **Reading user sectors by physical address** to bypass the map. Only the firmware can move the heads, and it was refusing.

## Searches that came up empty

- No public description of the `E6LG` log format.
- No public explanation of `FF14` or `FF68` beyond the one-line entries in WD's specification.
- No open-source tool for service-area or map repair on the HGST helium platform. The open scripts that exist target older WD "ROYL" drives.
- Commercial recovery suites advertise a one-click "WD/HGST translator recovery" for this exact symptom on this exact model. What they send is not published. Whether it is the same fast format is unknown, but the symptom and the 90-second fix are consistent with it.

## A cautionary counter-example

openSeaChest issue 393 describes a Seagate drive reporting `3/31/00` after a power loss. A quick format brought it back with only the first 18% readable. Different vendor, different firmware, same sense code. It is the reason the format was tested on scratch drives before being sent to a drive with data on it.
