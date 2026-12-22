# Contributing: supporting more dongles safely

The tool deliberately refuses everything it has not been shown to handle correctly. This page explains how to widen that set without risking anybody's hardware: other MS2109 sticks with different EEPROM contents, other USB IDs, other MacroSilicon chips, or other preferred modes.

The rule behind every step is to read and understand first, prove offline second, and write last, always with a verified way back.

Whatever you do with your stick is at your own risk: see the disclaimer in [README.md](README.md). The authors are not responsible for bricked hardware.

## 1. Report a stick read-only first

Everything in this section is read-only. It cannot change the stick.

1. Identify the chip:

   ```bash
   lsusb
   ```

   ```bash
   sudo ./ms-cli --no-patch --log-level=1 --raw-path=/dev/hidrawN list-regions
   ```

   ms-cli prints `Detected MS2106`, `MS2109`, `MS2130` and so on.

2. Try the tool's read-only commands. They also save automatic backups:

   ```bash
   sudo ./ms21xx-edid --ms-cli ./ms-cli info
   ```

   ```bash
   sudo ./ms21xx-edid --ms-cli ./ms-cli backup
   ```

3. If the tool prints `REFUSED`, note the exact message. It names the first assumption that does not hold for your stick.

4. Make a raw dump that the tool does not interpret, read twice and compared:

   ```bash
   sudo ./ms-cli --no-patch --raw-path=/dev/hidrawN read EEPROM 0 --filename=a.bin
   ```

   ```bash
   sudo ./ms-cli --no-patch --raw-path=/dev/hidrawN read EEPROM 0 --filename=b.bin
   ```

   ```bash
   cmp a.bin b.bin
   ```

   If the two reads differ, stop and fix the USB connection first.

Open an issue with:

- the USB ID;
- the chip name ms-cli printed;
- the `REFUSED` message, if any;
- the decoded EDID, from `edid-decode` or a hexdump of the 256 bytes at the EDID offset.

**Do not attach full EEPROM dumps.** They contain the vendor's code, whose license is unknown, and the EDID contains a serial number. If the layout itself is the question, share only:

- the first 0x30 header bytes;
- the 4 trailer bytes;
- the EDID with its serial number bytes (`0x0c..0x0f` of the base block) and any serial string descriptor zeroed;
- the offsets you found.

## 2. Understand the layout offline

Work only on your dump file from here on.

- **Header and trailer.** For the MS2109, the 16-bit length is at `0x02` and the 4-byte trailer is at `0x30 + len`. Check that the trailer equals the two 16-bit sums. If it does not, your chip uses another format; work it out and describe it before going further. Never guess.
- **EDID position.** Search for every `00 ff ff ff ff ff ff 00` header and check each block's checksum. If the EDID is not at `0x182`, or if there is more than one, the code must find it by validated search, not at a new fixed offset.
- **EEPROM size.** Find the true size, for example from the part number printed on the chip. A dump whose two halves are identical means a smaller EEPROM that wraps around.
- **Modes.** If the stick's preferred timing is not exactly the CEA bytes in `MODES`, the round trip back to the original does not hold for it.
  - Add the stick's own timing as a separate named mode.
  - Never silently overwrite timing bytes the tool does not know.

## 3. Change the code

- **Keep every refusal.** Add a new accepted case next to the old ones; never loosen a check for all chips to make one stick pass.
- **Make checks specific.** A new chip or format gets its own validation, keyed on the chip name ms-cli reports.
- **Keep the stray-byte guard.** `set_mode` must still refuse any change outside the bytes it means to touch.
- **Add a test first** in `test_ms21xx_edid.py`, using a synthetic image built in the test, never a real dump:
  - one test that the new case is accepted;
  - one test that the round trip is byte-exact;
  - one or more tests that damaged variants are refused.

Run:

```bash
python3 -m unittest -q test_ms21xx_edid
```

## 4. Prove the edit offline on your own dump

```bash
./ms21xx-edid offline a.bin new.bin 1080p
```

```bash
./ms21xx-edid offline new.bin back.bin 720p
```

```bash
cmp a.bin back.bin
```

- Read every changed byte the tool prints and explain each one.
- Decode `new.bin`'s EDID with an independent decoder, such as `edid-decode` or a display tool. It must agree that the checksums are valid and that the preferred mode is what you intended.

## 5. Only then write, with the tool's own sequence

1. Keep `a.bin` in two places.
2. Run the `--dry-run` form first:

   ```bash
   sudo ./ms21xx-edid --ms-cli ./ms-cli --dry-run set 1080p
   ```

3. Then run it for real, with no `--yes`:

   ```bash
   sudo ./ms21xx-edid --ms-cli ./ms-cli set 1080p
   ```

   The tool backs up the stick, proves the write path by writing the unchanged image back, writes the new image and verifies it. Only answer `yes` if the diff it shows is exactly what you proved offline.

4. Replug the stick and confirm that it still enumerates and captures.
5. Check what a real source now sees. For example, read the mode a Linux source chose with `xrandr` or in its kernel log.
6. Test the way back:

   ```bash
   sudo ./ms21xx-edid --ms-cli ./ms-cli set 720p
   ```

   Or restore the backup. Then replug and confirm the original behavior.

Report all of it in the pull request: the chip, the USB ID, what changed, the offline checks and the live round trip.

## 6. Recovery, should a stick stop enumerating

This cannot happen from EDID-only edits, which never touch the code. If you experiment beyond that:

1. Keep the EEPROM from being read at power-up, for example by bridging its SDA line to GND while plugging the stick in. The chip then starts from its ROM alone.
2. Remove the bridge and write your verified backup with ms-cli:

   ```bash
   sudo ./ms-cli --no-patch --raw-path=/dev/hidrawN write-file --verify EEPROM 0 a.bin
   ```

Describe any recovery you had to do in your report, so the next person knows.

## Other chips

| Chip | Notes |
|---|---|
| MS2106 | Different EEPROM magic and 2 KB maximum. Supported by ms-tools, not handled here. |
| MS2130 (USB 3) | Keeps its full firmware in external flash, with the EDID inside the code area. The `offline` command edits such images; this is **not tested on hardware**, and the tool deliberately does not read or write MS2130 sticks. A hardware report is the most useful contribution here: the stick's USB ID, which flash tool and firmware version you used, the `offline` output, and whether the stick came up with the new preferred mode after flashing. Leave out the dump itself. Adding read/write support needs its own validated path and much more care: a broken flash image can leave the chip without working firmware. |

Code for these belongs in its own validated path, keyed on the detected chip name.

## Style

- Python 3 standard library only.
- Comments explain why, not what.
- Plain ASCII.
- New files carry the BSD-2-Clause SPDX header.
