# WD / HGST helium drive: detected, SMART "healthy", but every sector unreadable

A WD Gold 14 TB stopped being readable after a string of hard power-offs. It still identified, still passed SMART, and Windows offered to "Initialize disk". Every read at every LBA failed instantly. No public write-up explained it, and the usual advice was a data-recovery lab.

It turned out to be a firmware state, and it was fixed at home in 90 seconds with Western Digital's own free tool, with the data intact. This repository documents the diagnosis, the fix, the tests that were run on scratch drives first, and the tools written along the way.

> **Read this before you run anything.**
> The fix is a FORMAT command. It worked here and left the data in place, on **one** degraded drive, after being tested on two healthy drives of the same firmware family. That is the whole evidence base. WD's manual says, in capitals, that all data is lost by any format. If your data matters, read [What is and isn't proven](#what-is-and-isnt-proven), and test on a scratch drive of the same family first if you have one.

## Is this your problem?

All of these were true on the affected drive:

| Check | Result |
|---|---|
| Drive spins up, is detected, reports correct model and capacity | yes |
| SMART overall health | PASSED |
| Windows | "You must initialize a disk before Logical Disk Manager can access it" |
| Any read, any LBA (start, middle, end) | fails in about 30 ms with ATA status `0x51`, error `0x40` (UNC) |
| `FLUSH CACHE`, `STANDBY IMMEDIATE`, `READ NATIVE MAX`, SMART self-test start | also refused |
| `IDENTIFY`, SMART attributes, a few logs | work |
| Different cable, port, controller, cleaned PCB contacts | no change |

The tell is that the failures are **instant and universal**. A drive with real media damage retries for seconds and fails only in places. This drive was refusing on purpose.

The affected drive was a **WD Gold WD141KRYZ-01C66B0** (firmware 01.01H01). It is an HGST design, the same platform as the Ultrastar DC HC530. The method should apply to WD/HGST helium drives that HUGO lists with manufacturer "HGST", which includes many WD Gold, Ultrastar, and WD Red 8 TB and larger models. It does not apply to Seagate, Toshiba, or older non-HGST WD drives.

## What was wrong

The drive was in what WD calls **Format Degraded** mode. You can ask it directly through a vendor channel (details in [docs/vendor-tunnel.md](docs/vendor-tunnel.md)):

```
$ sudo python3 tools/drive_state.py /dev/sg4
drive      : WDC WD  141KRYZ-01C66B0 W2409RHG55WL
op state   : 1  OM_DEGRADED (soft failure, e.g. incomplete format)
degraded   : 0xff14  <- unit error code, look it up in the WD OEM spec
broken     : 0x0000
```

The SCSI sense behind every refusal was `03/31/00`, *Medium Format Corrupted*. WD's OEM specification lists the unit error codes:

- `FF68` — "EpoMgr: Flash Header Not Written"
- `FF14` — "IndSys: Drive Not Loaded - IM Format Failed"

In plain terms: these drives keep an internal map (WD's "indirection system") and save its in-flight state to flash on the circuit board when power drops. After one particular power cut, that save was missing or unusable. From then on the firmware refused to trust its own map, tried to rebuild it at each power-up, failed, and blocked all access to the platters. The user data was never touched. The full reasoning and the timeline recovered from the drive's logs are in [docs/diagnosis.md](docs/diagnosis.md).

## The fix

WD's manual says the only way out of Format Degraded mode is a format that completes successfully. A **fast format** "initializes the medium without overwriting the medium": it rebuilds the drive's access structures and does not write the user area.

1. Get **HUGO**, WD's drive utility (version 7.4.5 was used; it is archived on archive.org as item `hugo-7.4.5`). It is not redistributed here.
2. Confirm HUGO sees the drive as HGST firmware:
   ```
   sudo ./hugo show
   ```
3. Send the fast format, keeping the drive's current logical block size (512 here; check yours):
   ```
   sudo ./hugo format -s <SERIAL> --fastformat -b 512
   ```
   It took 89 seconds on the 14 TB.
4. Check the state again. It should read `OM_NORMAL` with no degraded reason.
5. **Attach the drive read-only and copy your data off before anything else.** Mount NTFS without journal replay (`mount -t ntfs-3g -o ro,norecover`). Do not let Windows run `chkdsk` on it until you have a copy.

The exact commands HUGO sends, byte for byte, are in [docs/fast-format.md](docs/fast-format.md), with a decoded trace in [traces/](traces/). They are three standard SCSI commands, so the same thing can be sent without HUGO.

**Do not** add `--merge`, and do not change the block size. Both alter the drive's layout, and WD's manual names both as ways a fast format makes existing data unreadable.

### Result here

- State went from `OM_DEGRADED / FF14` to `OM_NORMAL`.
- GPT intact at both ends of the disk, checksums valid.
- NTFS volume mounted read-only, 13 TB of files present.
- A random sample of files read cleanly and two zip archives passed a full integrity test.

### Did the partition need recovering?

No. Nothing was rebuilt. The GPT, its backup at the end of the disk, and the NTFS volume were exactly where they had been, and the volume mounted read-only straight away. Windows had only offered to "initialize" the disk because it could not read a single sector, not because the partition table was gone. **Do not click Initialize, and do not create a new partition table, on a drive in this state.**

## What is and isn't proven

**Tested**

- Two healthy WD Red 12 TB drives of the same firmware branch (`ccb7`) were fast-formatted with the same command. One had an LBA-tagged pattern written to 942,080 sectors across 305 regions beforehand. After the format, and again after a power cycle, every sector matched and none had moved. See [docs/fast-format.md](docs/fast-format.md).
- One degraded drive (the 14 TB Gold) was recovered with data in place.

**Not tested, or known limits**

- Only one drive that was actually in the degraded state. Other error codes, other firmware, or a drive degraded for a different reason may behave differently.
- The file check on the recovered drive was a sample, not a full verification.
- HUGO's format discards the grown defect list. Sectors that had been reallocated go back to pointing at their original bad locations, so expect those few sectors to be unreadable afterwards.
- Anything the drive was holding in its internal staging area when it failed is lost. On an idle drive that is little or nothing.
- A Seagate user who ran a quick format for a similar-looking symptom got back only the first 18% of the drive (openSeaChest issue 393). Different vendor and firmware, but it shows the outcome is not guaranteed.
- A format that is interrupted leaves the drive degraded again. Do not cut power while it runs.

## Repository contents

| Path | What it is |
|---|---|
| [docs/diagnosis.md](docs/diagnosis.md) | Symptoms, every check that was run, the state page, error codes, and the failure timeline from the drive's logs |
| [docs/vendor-tunnel.md](docs/vendor-tunnel.md) | The ATA `C3h` vendor command that carries SCSI commands to a SATA drive, reverse-engineered from HUGO |
| [docs/fast-format.md](docs/fast-format.md) | The exact format command sequence, what each flag means, and the scratch-drive tests |
| [docs/log-format.md](docs/log-format.md) | The `E6LG` error-history dump format and the log record layouts decoded so far |
| [docs/replicate.md](docs/replicate.md) | Step-by-step commands to reproduce the diagnosis and the tests |
| [docs/dead-ends.md](docs/dead-ends.md) | What was tried or considered and didn't pan out |
| [tools/](tools/) | Python tools: state check, log puller, pattern test, log decoders |
| [traces/](traces/) | Decoded trace of HUGO's fast format on a test drive and on the degraded drive |
| [dumps/](dumps/) | State page, sense data and the main error-history log from the degraded drive, for anyone who wants to decode further |

## Search terms

For anyone arriving from a search engine, these all describe this problem:

- WD Gold / Ultrastar / WD Red helium drive detected but not readable, "You must initialize a disk", disk shows as "Not Initialized" or "Unknown" with the correct capacity
- Hard drive SMART passed but every sector is a bad sector; all LBAs return UNC; `status 0x51 error 0x40` on every read; "full of bad sectors, no sectors are accessible"
- `Medium format corrupted`, sense `03/31/00` or `3/31/0`; `Indirection system failure`, sense `03/31/01`; Format Degraded mode
- WD/HGST unit error code `FF14` "IndSys: Drive Not Loaded - IM Format Failed"; `FF68` "EpoMgr: Flash Header Not Written"
- Drive stopped working after power loss, power cut, forced shutdown, hard reset, or repeated restarts
- WD141KRYZ, WD121KRYZ, WUH721414ALE6L4, HUH721212ALE600, Ultrastar DC HC520 / HC530 / HC550, WD120EFAX, WD120EFBX, WD140EDGZ, WD140EFFX (HGST "CCB" firmware platform)
- HGST translator recovery, translator regeneration, firmware repair without PC-3000 / MRT / DFL
- HUGO fast format, `hugo format --fastformat`, `sg_format --ffmt`, FFMT, FORMAT UNIT without overwriting data
- HGST ATA vendor command `C3h`, SCSI over ATA pass-through, `E6LG` log dump format, HUGO logdump

Only the WD141KRYZ was recovered this way; the other model numbers are listed because they share the platform, not because they were tested (WD120EFAX and WD120EFBX were tested as healthy drives).

## Requirements

Linux, Python 3, root, `sg3-utils` and `smartmontools`. The drive must be on a controller that passes ATA commands through (a plain SATA port, or a SAS HBA in IT mode; a USB dock may not).

## Disclaimer

This is one person's recovery, written up so the next person has somewhere to start. Not affiliated with Western Digital. No warranty. Formatting a drive can destroy the data on it.
