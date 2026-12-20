# The drive's error-history logs (`E6LG` dumps)

HGST-platform drives keep extensive internal logs. HUGO's `logdump` collects them into a `.bin` for WD support; no public description of the format was found. This is what was worked out from one drive's dumps. Fields marked *inferred* fit the data but are not confirmed.

A sample is in [`dumps/eh_80_seg0.bin.xz`](../dumps/): the main container from the degraded WD141KRYZ.

## Getting the dump without HUGO

`hugo logdump` aborts on a degraded drive. The data is plain SCSI READ BUFFER, mode `1Ch` (error history), sent through the vendor tunnel:

- Buffer ID `00h` returns a directory. Entries start at offset 32, 8 bytes each: buffer ID, three bytes, then a big-endian u32 length. The entry-area length is the big-endian u16 at offset 30.
- Buffer IDs `10h` and up are the logs. Read with CDB `3c 1c <id> <offset:3> <length:3> 00`.

```
sudo python3 tools/hgst_tunnel.py /dev/sgN outdir          # all buffers
sudo python3 tools/hgst_tunnel.py /dev/sgN outdir 80 10    # only these IDs (hex)
```

On the WD141KRYZ the directory listed buffers `10h`–`1Ah` and `80h`, 217 MB in total.

**Known bug in the puller:** the READ BUFFER offset is 24 bits, and the directory lengths are larger than the real content. Past the true end, or past 16 MiB, the drive serves the buffer again from the start with a new sequence counter. Only the first segment of each file is unique. No buffer on this drive was actually longer than 16 MiB.

## Container

Each buffer starts with a 0x50-byte header:

| Offset | Content |
|---|---|
| 0 | Magic `E6LG` |
| 4 | Big-endian u32 segment length |
| 0x0E | `ST`, then firmware revision (`01.01H01`), then serial |
| | A sequence counter, the current UEC (`ff14`), a checksum-like u32, a build tag (`LEE4K`), and the buffer ID in the last byte |

After the header comes a directory of 16-byte entries, ended by zeros:

| Size | Field |
|---|---|
| 8 | Section name, ASCII, space padded |
| 4 | Big-endian offset |
| 4 | Big-endian length |

`tools/decode/e6lg.py file.bin` lists them; `e6lg.py file.bin NAME` dumps one.

## Sections seen (WD141KRYZ, buffer `80h`)

| Section | What it is |
|---|---|
| `IM_LGEV` | Event log: failed host commands, SET FEATURES, periodic records |
| `IM_LGTS` | Power-up markers and host wall-clock stamps |
| `IM_EPOL` | Emergency power-off log: one record per power-up, one more after each unclean one |
| `IM_LGME` | Media error log with LBA and cylinder/head/sector |
| `IM_LGHW`, `IM_LGAR`, `IM_LGAI`, `IM_LGSN`, `IM_LGLO`, `IM_LGFT`, … | Other event logs, not decoded |
| `IM_SVEC`, `IM_LGU2` | Periodic statistics, about every 30 minutes |
| `IM_LGFB` | One 0x1508-byte record per spin-up, 16 per-head blocks |
| `IM_FLLG` | A small table of the unrecovered-read events (not, as first guessed, a flash log) |
| `DIR`, `FAT` | Directory and allocation table of the reserved area |
| `FCOD`, `FIMG` | Format and geometry data (capacity, head map), not flash |
| `PLIST` | Primary defect list (5.4 MB on this drive, in buffer `13h`) |
| `GLIST`, `W2CINFO`, `MISCINFO` | Stubs on the degraded drive (see below) |
| `SANITIZE` | All zero |
| `SNAP` (buffer `11h`) | All zero apart from its header; no RAM snapshot |
| `IDENTIFY`, `INQRYSTD`, `INQEVPD`, `MDSNS03F`, `RDCAP16`, `SMART`, `SMRTATR`, `SMRTLOG` | Copies of standard command outputs |
| `NB_TRKTB`, `NOTCH`, `EVDP`, `IPC1`, `ERPH`, `PERF`, `ZCHS`, `PATT`, `SVHG`, `LCRC`, `WEAR`, `RWRM`, `WLMN`, `LTMN` | Not decoded |

On the degraded drive, sections that depend on the map came back as stubs of the form `0a NN 3f 03 08 20 20 00` with `NN` counting up. *Inferred*: per-attempt collection-failure tokens. A healthy drive's `W2CINFO` was 0x3844 bytes of data.

## The `IM_LGxx` log header

These sections share a sub-header at section offset 0x80, with the payload from 0xA8:

| Field | Meaning |
|---|---|
| u32 `0x3a` | |
| Big-endian u32 | Section length |
| Little-endian u32 | Payload length |
| Little-endian u32 | Record size or count |
| 4 bytes | Tag: `LGEV`, `EPOL`, `LGFL`, `LGFH`, … |

Payloads are circular buffers. Find the wrap point by timestamp.

## Timestamps

Little-endian u32, **power-on time in 50 ms ticks**. `ticks / 72000` is hours. The newest timestamp in the dump gave 40,265.5 h against SMART power-on hours of 40,265.

## `IM_LGEV` — 32-byte records

| Bytes | Field |
|---|---|
| 0–3 | Timestamp |
| 4–5 | UEC, little-endian |
| 6 | Temperature-like value (*inferred*) |
| 7 | Record type |
| 8– | Type-specific |

| Type | Meaning |
|---|---|
| `0x0d` | Failed host command. Bytes 8–10: sense key, ASC, ASCQ. Bytes 18–19: ATA status and error (`51 40`). Byte 20: ATA command. Byte 21: device. Then LBA and count. |
| `0x0f` | Host SET FEATURES, logged as `1e <subcommand> <value>` |
| `0x05` | Result of a SCSI command sent through the vendor tunnel |
| `0x0c` | Pairs with UEC `1832`, "Power Mode Idle_B By Timer" |
| `0x06`, `0x37` | Periodic statistics |

The `1e xx yy` records match the ATA SET FEATURES subcommand table:

| Code | Meaning |
|---|---|
| `1e 03 46` | Transfer mode UDMA6 |
| `1e 03 0c` | Transfer mode PIO4 |
| `1e 03 00` | PIO default (sent by the BIOS at boot) |
| `1e 02` / `1e 82` | Write cache on / off |
| `1e aa` | Read look-ahead on |
| `1e 10 02` | SATA DMA auto-activate |
| `1e 90 03` | DIPM off |
| `1e 05 fe` | APM level |
| `1e 66` | Keep settings over reset |
| `1e c3 01` | Sense data reporting |

So `1e 03 00` marks a **host boot**, not a drive power-up. Only failed commands are logged, which limits what the log can say about a healthy period.

## `IM_LGTS` — 16-byte records

Timestamp, 0, temperature, 0, u16 type, u48 value.

- Type 1: drive power-up marker.
- Type 2: milliseconds since 1970, i.e. a wall clock set by the host (*inferred* from plausible dates).

## `IM_EPOL` — 32-byte records, same prefix as `IM_LGEV`

- **Type `0x10`**, once per power-up. `d[0:4]` is a counter that increments only on an unclean power-up (739 on this drive). `d[8:12]` is flags: `00040004` for clean, `c0043004` and variants for unclean. `d[12:16]` is a u16 pair advancing by 0x20 per record.
- **Type `0x11`**, about 12 seconds after an unclean power-up. `d[0:8]` is a location: either a reserved-area address `0xE0xxxxxx` twice, or what look like a user LBA and PBA. `d[18]` looks like a SCSI opcode (`2a`, `28` or `ff`).

Reading "unclean" as an emergency power-off and "location" as the operation in flight is *inferred*.

## `IM_LGME` — media errors

Type `0x20`: `d[0]` opcode (`28` host read; `ff`, `f8`, `fb`, `f5` internal), `d[4:8]` LBA low, `d[8:12]` PBA low, `d[12]` LBA high bits, `d[16:20]` cylinder, `d[20]` head, `d[22:24]` sector. Field assignment is *inferred*, cross-checked against the capacity in `FCOD` and a matching cylinder/head/sector elsewhere in the dump.

## `DIR` and `FAT` — the reserved area

- `DIR`: 16 region base addresses, then 227 files as {even numeric ID, size in blocks}. No names.
- `FAT`: {start, length} extents; copy A extents then copy B extents for each file. All extents account for all file sizes.
- Copy A is mostly in region 0, copy B in region 8.
- Addresses of the form `0xE0xxxxxx` in other logs land inside these extents. `tools/decode/rafs.py` maps an address to a file and copy.

Which file IDs hold the indirection map was not determined.

## Decoder scripts

All in `tools/decode/`. Paths default to `eh/eh_80.bin`; pass your own file where an argument is accepted.

| Script | Purpose |
|---|---|
| `e6lg.py` | Container: list segments and sections, dump a section |
| `imhdr.py` | List the `IM_` sub-headers in a file |
| `imlog.py` | Sub-header and 32-byte record reader |
| `timeline.py` | Time-ordered dump of any 32-byte-record log |
| `lgts.py` | Power-up and wall-clock log |
| `rafs.py` | `DIR`/`FAT` decoder |
| `tsscan.py` | Find timestamps in a window across all sections |
