---
name: ms21xx-edid
description: Use when asked to change, inspect, back up or restore the preferred HDMI input resolution (EDID) of an MS2109 USB HDMI capture dongle (USB ID 534d:2109) with this repository's ms21xx-edid tool, or to safely add support for another capture stick, EEPROM layout or MacroSilicon chip and submit it as a pull request. Covers the read-only first rule, the tool's backup and verification sequence, what to do when it prints REFUSED, bringing up unknown hardware offline before any write, recovery, and what a pull request must contain (no dumps, no serial numbers).
---

# ms21xx-edid

The tool edits a few EDID bytes in the EEPROM of a USB HDMI capture stick. A mistake can make the stick unusable, and the hardware belongs to the user, so the whole skill follows one rule: **read first, prove offline, write last, always with a verified way back.**

## Hard rules

- **Never write without the user's explicit go-ahead for that write.** Read-only commands need no approval: `info`, `backup`, `--dry-run`, `offline`, ms-cli `read`, `list-regions`. Each write does: `set` or `restore` without `--dry-run`, and any ms-cli `write`, `write-file` or `raw-cmd`.
- **Never pass `--yes` on the user's behalf** unless the user asked for that exact write in this conversation.
- **Always use ms-cli with `--no-patch`.** Without it, ms-tools uploads code into the chip.
- **Never use ms-cli's write commands directly** for anything the tool can do. The tool adds backups, validation, the stray-byte guard and readback checks.
- **Never loosen a check** to make a stick pass. A `REFUSED` message is the tool working as designed.
- **Never commit or attach EEPROM dumps or full EDIDs.** Dumps contain the vendor's code (license unknown), and the EDID contains a serial number. Also never post the user's hostnames, usernames, paths or serials anywhere public.
- **Never touch MS2130 flash.** It holds the chip's whole firmware: see `CONTRIBUTING.md`. The tool's MS2130 support is `offline` image editing only, and it is **untested on hardware**: say so every time you suggest it, and leave reading and flashing the stick to the user.

## Setup

ms-tools is a separate project. Build its CLI without hidapi:

```bash
git clone https://github.com/BertoldVdb/ms-tools
```

```bash
cd ms-tools/cli && go build -tags puregohid -o ../../ms-cli . && cd ../..
```

The dongle's `/dev/hidrawN` node is root-only, so the tool runs under `sudo`. If sudo needs a password the agent cannot give, ask the user to run the command themselves and paste the output.

## Using the tool

```bash
sudo ./ms21xx-edid --ms-cli ./ms-cli info
```

```bash
sudo ./ms21xx-edid --ms-cli ./ms-cli --dry-run set 1080p
```

```bash
sudo ./ms21xx-edid --ms-cli ./ms-cli set 1080p
```

The last command writes, so it needs the user's approval first.

What the tool always does on its own:

- **Every run that touches the stick:**
  - reads the EEPROM twice and refuses if the reads differ;
  - requires ms-cli to report "Detected MS2109";
  - saves the image to `--backup-dir` (default `./ms2109-backups`), once per distinct content, with a `.sha256` file, read back to check it. This happens before validation, so even an image it refuses is kept.
- **Before a write:**
  - validates the layout and checksums;
  - builds the new image and validates it again;
  - refuses if any byte outside the EDID timing, flags and checksums would change;
  - shows the diff and asks for confirmation;
  - re-reads the stick and refuses if it changed meanwhile;
  - writes the unchanged current image back as a test.
- **The write itself:** the new image goes in, then `--verify`, then two independent readbacks. The new state is backed up too.

After a successful write, tell the user:

1. Unplug and replug the dongle's USB, because the chip reads its EEPROM only at power-up.
2. Replug the HDMI cable, or restart the source, so the source reads the new EDID.

To confirm the result, check the mode the source chose, for example in `xrandr` or the source's kernel log.

**Undo:**

- `set 720p`, the exact inverse for sticks whose factory timing is the CEA 720p60 timing; or
- `restore <backup>`.

Both are writes and need approval.

## When it prints REFUSED

1. Quote the message to the user. Nothing was written, unless the tool says a write was attempted.
2. If a write was attempted: before anything else, have the user approve running `restore` with the backup the tool named. Tell them not to unplug the stick first.
3. Otherwise the stick differs from what the tool knows. Go on with bringing up new hardware.

## Bringing up new hardware (other sticks, layouts, chips)

Follow `CONTRIBUTING.md` step by step. In short:

1. **Read-only identification:**
   - `lsusb`;
   - `ms-cli --no-patch --log-level=1 list-regions` for the chip name;
   - two raw `read EEPROM` dumps, compared with `cmp`.
   
   Keep the dumps local and back them up in two places.
2. **Offline analysis on the dump only:**
   - Header magic and length, and whether the trailer matches the two 16-bit sums.
   - Every EDID header found by search, with each block's checksum checked.
   - The true EEPROM size: identical halves mean a smaller part that wraps around.
   - The stick's own preferred timing.
   
   Write down every offset with the evidence for it. Never guess an offset or a checksum.
3. **Code change, test first:**
   - In `test_ms21xx_edid.py`, build a synthetic image for the new case. Never use a real dump.
   - Add one test that the new case is accepted, one that the round trip is byte-exact, and one or more that damaged variants are refused.
   - Add the new case as its own validated path, keyed on the chip name or a proven format marker.
   - Keep every existing refusal and the stray-byte guard.
   - Run:
     ```bash
     python3 -m unittest -q test_ms21xx_edid
     ```
4. **Offline proof on the user's dump:**
   - `./ms21xx-edid offline a.bin new.bin <mode>`, then the inverse, then `cmp` against the original.
   - Decode `new.bin` with an independent decoder such as `edid-decode`.
   - Explain every changed byte to the user.
5. **Live, only with approval:**
   1. `--dry-run` first.
   2. Then the real `set`, without `--yes`, so the user sees the diff.
   3. Replug, and confirm the stick enumerates and captures.
   4. Confirm the mode the source chose.
   5. Test the way back the same way, again with approval.

## Recovery

EDID-only edits cannot stop the chip from booting. If a stick no longer enumerates after experiments beyond that, the user can recover it:

1. Keep the EEPROM from being read at power-up, for example by bridging SDA to GND while plugging the stick in. The ROM then starts alone.
2. Remove the bridge and write the verified backup:

   ```bash
   sudo ./ms-cli --no-patch --raw-path=/dev/hidrawN write-file --verify EEPROM 0 backup.bin
   ```

The hardware steps are the user's to do. Describe them; do not improvise them.

## Pull requests

- **Branch** from the default branch and keep the change focused: one chip, layout or mode per pull request.
- **Before pushing:**
  - the unit tests pass;
  - `python3 -m py_compile ms21xx-edid` succeeds;
  - the diff contains no dumps, `*.bin` files, serials, hostnames, usernames or personal paths. Check with `git diff --cached --stat` and grep the diff.
- **The description states:**
  - the chip and USB ID;
  - the evidence for each new offset or format;
  - the offline round trip;
  - the live round trip, if one was approved and done;
  - what is still unproven.
- **Get the user's explicit approval** before pushing or opening the pull request.
