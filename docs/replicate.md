# Reproducing this, step by step

Everything up to step 6 is read-only. Device names below are examples; find yours with `lsscsi -g` and always confirm the serial before sending anything.

## 0. Setup

```sh
sudo apt install smartmontools sg3-utils lsscsi strace
```

Connect the drive to a plain SATA port or a SAS HBA in IT mode. USB docks often do not pass ATA commands through.

## 1. Stop the kernel hammering the drive

```sh
lsscsi -g                      # note H:C:T:L and the /dev/sgN for the drive
echo -n 11:0:0:0 | sudo tee /sys/bus/scsi/drivers/sd/unbind
echo running | sudo tee /sys/class/scsi_generic/sg4/device/state   # only if it shows "offline"
```

## 2. Confirm the symptom

```sh
sudo smartctl -i -H -A /dev/sg4
# READ VERIFY SECTORS EXT of 1 sector at LBA 0; repeat with other LBAs
sudo sg_raw /dev/sg4 85 07 20 00 00 00 01 00 00 00 00 00 00 40 42 00
```

On the affected drive every such command returned at once with ATA status `51`, error `40`.

## 3. Read the drive's state

```sh
sudo python3 tools/drive_state.py /dev/sg4
```

- `op state 1` with a non-zero `degraded` code and `broken 0x0000`: the situation described here.
- `broken` non-zero, or the tunnel does not answer: something else. Stop.

Look the code up in a WD OEM specification that lists unit error codes. The Ultrastar DC HC530 **SAS** manual has the full table; search it for the four hex digits.

## 4. Save the logs (optional, recommended)

```sh
sudo python3 tools/hgst_tunnel.py /dev/sg4 eh_dump
python3 tools/decode/e6lg.py eh_dump/eh_80.bin
python3 tools/decode/timeline.py IM_LGEV eh_dump/eh_80.bin | tail -50
```

This is read-only and gives you a record of the drive's state before you change it.

## 5. Get HUGO

HUGO 7.4.5 for Linux was used (archive.org item `hugo-7.4.5`). On a current distribution it needs two library symlinks next to its own libraries:

```sh
cd hugo-7.4.5.x86_64/opt/wdc/hugo/lib
ln -s /lib/x86_64-linux-gnu/libncurses.so.6 libncurses.so.5
ln -s /lib/x86_64-linux-gnu/libtinfo.so.6  libtinfo.so.5
cd ../../../..
sudo env HGST_LICENSE_ACCEPTED=1 ./hugo show      # setting the variable means you accept WD's licence
```

The drive must be listed with manufacturer `HGST`.

## 6. Test on a scratch drive first, if you have one

Use a drive of the same family that holds nothing you want.

```sh
D=/dev/disk/by-id/ata-WDC_WD120EFAX-68UNTN0_XXXXXXXX
sudo python3 tools/pattern_test.py write $D XXXXXXXX
echo 3 | sudo tee /proc/sys/vm/drop_caches
sudo python3 tools/pattern_test.py read  $D XXXXXXXX      # expect "mismatch": 0

sudo env HGST_LICENSE_ACCEPTED=1 strace -f -tt -e trace=ioctl -v -x -s 1200 -o trace.txt \
     ./hugo format -s XXXXXXXX --danger-zone --hide-progress --fastformat -b 512

echo 3 | sudo tee /proc/sys/vm/drop_caches
sudo python3 tools/pattern_test.py read  $D XXXXXXXX      # expect "mismatch": 0 again
# power-cycle the drive, then read once more
```

`--danger-zone` only suppresses HUGO's confirmation prompt.

## 7. The degraded drive

Check the logical block size (`smartctl -i`, "Sector Sizes") and pass the same value to `-b`. Then:

```sh
sudo env HGST_LICENSE_ACCEPTED=1 ./hugo format -s <SERIAL> --danger-zone --hide-progress --fastformat -b 512
sudo python3 tools/drive_state.py /dev/sg4        # expect op state 5, degraded 0x0000
```

Do not interrupt it and do not cut power. It took 47 to 146 seconds on the three drives formatted here.

## 8. Look before you mount

Read the partition table through the pass-through device, without attaching the disk:

```sh
sudo sg_dd if=/dev/sg4 of=first34.bin bs=512 count=34
xxd -s 512 -l 96 first34.bin        # "EFI PART" = GPT header is there
```

## 9. Attach read-only and copy

On a desktop system, auto-mount will happily mount NTFS read-write and replay its journal. Block that first:

```sh
echo 'ACTION=="add|change", SUBSYSTEM=="block", ENV{ID_SERIAL_SHORT}=="<SERIAL>", ENV{UDISKS_IGNORE}="1", RUN+="/usr/sbin/blockdev --setro /dev/%k"' \
  | sudo tee /etc/udev/rules.d/61-recovered-readonly.rules
sudo udevadm control --reload
echo -n 11:0:0:0 | sudo tee /sys/bus/scsi/drivers/sd/bind
lsblk -o NAME,SIZE,RO,FSTYPE,LABEL
sudo mount -t ntfs-3g -o ro,norecover,noatime /dev/sdX2 /mnt/recovered
```

Copy everything you care about to another drive. Only after that let Windows see the disk or run `chkdsk`.

### Was any partition recovery needed?

No. On this drive the partition table and filesystem were exactly where they had been: the GPT header and its backup were valid at both ends of the disk and the NTFS volume mounted straight away. Nothing was rebuilt with TestDisk or similar.

If a partition table had been damaged, the backup GPT at the end of the disk (`sgdisk -e`, or TestDisk) would be the first thing to try.

### Keeping Windows from writing to it

Optional. Setting GPT attribute bit 60 marks the partition read-only for Windows:

```sh
sudo sgdisk --backup=gpt_before.bin /dev/sdX
sudo sgdisk -A 2:set:60 /dev/sdX        # clear later with 2:clear:60
```

This writes to the partition table, so take the backup first.

## 10. Clean up

Remove the udev rule when you are finished.
