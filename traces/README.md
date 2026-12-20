# Traces

| File | Contents |
|---|---|
| `hugo_fastformat_decoded.txt` | The SCSI commands HUGO sent through the ATA `C3h` tunnel for `format --fastformat -b 512`, decoded, on the healthy test drive and on the degraded drive |
| `raw_strace_WD120EFAX_fastformat.txt.xz` | Raw `strace` of that run on the healthy WD120EFAX |
| `raw_strace_WD120EFBX_fastformat.txt.xz` | Raw `strace` on the helium-depleted WD120EFBX |
| `raw_strace_WD141KRYZ_fastformat.txt.xz` | Raw `strace` of the run that recovered the degraded WD141KRYZ |
| `raw_strace_WD141KRYZ_hugo_logdump_fails.txt.xz` | Raw `strace` of `hugo logdump` failing on the degraded drive; this is the trace the tunnel protocol was worked out from |

Raw traces were captured with `strace -f -tt -e trace=ioctl -v -x -s 1200`. HUGO scans every drive in the machine at start-up, so the raw files also contain its identify queries to the other disks that were attached. In the decoded file, a few INQUIRY responses near the top belong to those other drives for the same reason.
