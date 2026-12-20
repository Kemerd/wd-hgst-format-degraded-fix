# Tools

Python 3, standard library only. Run as root; the device is the SCSI generic node (`/dev/sgN`).

| Tool | Writes to the drive? | Purpose |
|---|---|---|
| `drive_state.py /dev/sgN` | No | Print the drive's operating state and degraded/broken reason codes |
| `hgst_tunnel.py /dev/sgN outdir [ids]` | No | Pull the error-history buffers; also the importable tunnel library (`tun_init`, `tun_read`) |
| `pattern_test.py write\|read DEV SERIAL` | **`write` overwrites about 460 MiB of the drive** | Lay down and verify an LBA-tagged pattern on a scratch drive |
| `decode/*.py` | No (works on dump files) | Parsers for the `E6LG` dumps; see [docs/log-format.md](../docs/log-format.md) |

There is deliberately no script here that sends the format. Use HUGO for that; see [docs/fast-format.md](../docs/fast-format.md).
