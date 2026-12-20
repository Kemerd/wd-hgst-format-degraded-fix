# Dumps from the degraded WD141KRYZ

Taken read-only through the vendor tunnel while the drive was in the Format Degraded state (UEC `FF14`), unless noted. They contain firmware logs and the drive's own identity data; no user data.

| File | Contents |
|---|---|
| `tur_sense.bin` | Sense data for TEST UNIT READY: `72 03 31 00`, vendor descriptor `80 02 ff 14` |
| `vpd03_degraded.bin` | INQUIRY VPD 03h while degraded: Operating State 1, Degraded Reason `FF14` |
| `vpd03_after_fix.bin.hex` | The same page after the fast format (hex text): Operating State 5, no degraded reason |
| `vpd03_healthy_WD201KRYZ.bin` | The same page from a healthy WD Gold 20 TB, for comparison |
| `vpd00.bin`, `vpdd1.bin`, `vpdd2.bin` | Supported VPD page list and two vendor pages |
| `modepg0.bin` | Vendor mode page 00h before the fix |
| `directory.bin` | READ BUFFER mode `1Ch` buffer `00h`: the error-history directory |
| `eh_80_seg0.bin.xz` | Error-history buffer `80h`, first (unique) segment, 7.2 MB uncompressed. The main `E6LG` container with about 60 log sections |

The other buffers (`10h`–`1Ah`, about 150 MB) are not included for size. Buffer `80h` holds every section discussed in [docs/log-format.md](../docs/log-format.md) except the full defect list.

```sh
xz -dk eh_80_seg0.bin.xz
python3 ../tools/decode/e6lg.py eh_80_seg0.bin
python3 ../tools/decode/timeline.py IM_LGEV eh_80_seg0.bin | tail
```
