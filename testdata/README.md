# Test data

Raw results from the scratch-drive tests and the recovered drive. Method and interpretation are in [docs/fast-format.md](../docs/fast-format.md).

## Drives

| Role | Model | Firmware | Code branch (VPD 03h) | Condition |
|---|---|---|---|---|
| Degraded drive | WD141KRYZ-01C66B0 (WD Gold 14 TB) | 01.01H01 | `ccb7t/R240/LEE4K`, build 07/16/19 | Format Degraded, UEC FF14 |
| Test drive 1 | WD120EFBX-68B0EN0 (WD Red Plus 12 TB, 7200 rpm) | 85.00A85 | `ccb7/R9C0/LHC4K`, build 11/04/20 | SMART failed: helium level 1. Reads, cannot write |
| Test drive 2 | WD120EFAX-68UNTN0 (WD Red 12 TB, 5400 rpm) | 81.00A81 | `ccb7/R630/LHC4K`, build 01/25/19 | Healthy |
| Reference | WD201KRYZ-01BBDB0 (WD Gold 20 TB) | 01.01H01 | `ccb9/R108/PDQ`, build 10/25/21 | Healthy, state page only |

## Results

| Step | WD120EFBX (test 1) | WD120EFAX (test 2) | WD141KRYZ (degraded) |
|---|---|---|---|
| State before (op state / degraded reason) | 5 / 0 | 5 / 0 | 1 / FF14 |
| Pattern written | failed on first write; 10 sectors reallocated, 8 pending | 942,080 sectors, verified 0 mismatches | not applicable |
| HUGO fast format | Success, 146 s | Success, 47 s | Success, 89 s |
| State after | 5 / 0 | 5 / 0 | 5 / 0 |
| Reallocated / pending after | 0 / 0 (grown list discarded) | 0 / 0 | 0 / 0 (was 1 / 8) |
| Pre-existing data after | backup GPT header at last LBA intact and in place; damaged sectors near LBA 0 unreadable | 942,080 of 942,080 sectors match, 0 shifted | GPT valid at both ends, NTFS mounts, sampled files intact |
| After a power cycle | not tested | 942,080 of 942,080 match | not tested at time of writing |

Pattern-check output for test 2, identical after the format and after the power cycle:

```
{"checked": 942080, "mismatch": 0, "read_errors": 0, "shifted_by": {}}
```

## Files

| File | Contents |
|---|---|
| `WD120EFAX_smart_before.txt`, `WD120EFBX_smart_before.txt` | `smartctl -x` before the tests |
| `WD120EFAX_tunnel_before.txt`, `WD120EFBX_tunnel_before.txt` | Standard INQUIRY, VPD 00h and VPD 03h through the tunnel, before the tests |
| `WD141KRYZ_state_after.txt` | `tools/drive_state.py` output after the fix |
| `WD141KRYZ_smart_after.txt` | `smartctl -x` after the fix |
| `WD141KRYZ_after_first34sectors_gpt.bin` | LBA 0–33 after the fix: protective MBR, GPT header and partition entries, read back intact |
