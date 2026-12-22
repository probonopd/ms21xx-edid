# ms21xx-edid

This tool lets cheap MS2109 HDMI capture dongles ask the source for 1080p instead of 720p. It can switch back at any time, and it is built so that a mistake cannot leave the dongle unusable.

## Disclaimer

**Use at your own risk.** This tool writes to the EEPROM of your hardware. It was tested on one MS2109 stick and is built to refuse anything unexpected, but no software can rule out every failure: a different stick, a USB disconnect during a write, a bug, or a mistake in use.

The authors and contributors are **not responsible for bricked, damaged or misbehaving hardware**, lost data, or any other damage. The software is provided "as is", without warranty of any kind; see [LICENSE](LICENSE). By writing to a device with it, you accept this risk.

## Why

The common USB 2.0 HDMI capture sticks are built around the MacroSilicon MS2109 chip (USB ID `534d:2109`). They are handy for recording what a computer puts on its HDMI port, including the whole boot from firmware to desktop.

Many of these sticks ship with an EDID that names **1280x720** as the preferred and native mode. Firmware, kernels and display servers follow that preference, so the computer under test drives 720p into the stick. It does so even though the stick lists 1080p and records 1920x1080 just fine.

That matters when the capture is supposed to show what a real monitor would show. Mode changes, flicker and black frames during boot depend on the resolution the source chooses. A recording at 720p can therefore look seamless while the same boot on a 1080p monitor does not, and the other way round.

It matters most for capturing the early boot of other devices: PC firmware (UEFI/BIOS setup and vendor logos), bootloaders, single-board computers, game consoles, set-top boxes and the like. These stages read the EDID once and simply use the preferred mode. They offer no way to choose a resolution, and you cannot run a tool on the device to change it. Unlike an operating system, they cannot be configured to send 1080p anyway. So the stick's EDID alone decides whether you record the device's firmware and boot screens the way a 1080p monitor sees them, including any mode switch between firmware, bootloader and kernel.

This tool changes only which mode the stick asks for. Everything else in the stick stays as it was.

## What it changes

The stick keeps its settings, some code and its EDID in a small external EEPROM, which the chip reads at power-up. The tool edits only these EDID bytes:

- the first detailed timing descriptor, which a source treats as the preferred mode;
- the "native" flag on VIC 4 (720p60) and VIC 16 (1080p60);
- the two EDID checksums and the EEPROM's own checksum trailer.

`set 1080p` and `set 720p` are exact inverses. Running `set 720p` on a stick changed with `set 1080p` gives back the original image byte for byte, as long as the stick shipped with the standard CEA 720p60 timing as its preferred mode.

## Safety design

- **Nothing is ever loaded into the chip.** All access goes through [ms-tools](https://github.com/BertoldVdb/ms-tools) with `--no-patch`. That uses only the chip's mask-ROM functions to read and write the EEPROM.
- **Automatic backups.** Every run that touches the stick reads the EEPROM twice; the two reads must be identical. The image is then saved with a SHA-256 file, and the backup is read back to check it.
  - This happens before any validation, so even an image the tool refuses is kept.
  - Each distinct content is saved once.
  - After a write, the new state is saved as well.
- **Only MS2109 chips.** The tool refuses any chip ms-cli does not report as an MS2109, and any EEPROM that reads back wrapped around (smaller than 2 KB).
- **The input is validated before it is edited.** The tool checks:
  - image size and EEPROM magic;
  - the checksum trailer, which proves the dump is intact;
  - the EDID header and both EDID checksums;
  - the CEA extension, and that VIC 4 and VIC 16 are both listed.
  
  If anything is unexpected, it prints `REFUSED` and writes nothing.
- **The edit is checked before anything is written:**
  - The result is validated again.
  - The tool refuses if any byte outside the EDID timing, the two flags and the checksums would change.
  - It prints every changed byte.
- **The stick is re-read right before writing.** The tool refuses if the stick changed after it was backed up, for example because it was swapped while the confirmation prompt waited.
- **The write path is proven first.** Before the new image goes in, the tool writes the unchanged current image back and verifies it.
- **Each write is verified twice:** by ms-tools' own verify step, and by two more independent reads.
- **It asks before writing** unless `--yes` is given. `--dry-run` does everything except the writes.
- **If anything fails after a write was attempted,** the tool says so and names the backup to restore.

## Requirements

- Linux with root access: the dongle's `/dev/hidrawN` node is root-only.
- Python 3.
- Go, to build ms-tools' CLI. The pure-Go build needs no hidapi library:

  ```bash
  git clone https://github.com/BertoldVdb/ms-tools
  ```

  ```bash
  cd ms-tools/cli && go build -tags puregohid -o ../../ms-cli . && cd ../..
  ```

## Usage

Plug in the dongle, then:

```bash
sudo ./ms21xx-edid --ms-cli ./ms-cli info
```

```bash
sudo ./ms21xx-edid --ms-cli ./ms-cli backup
```

```bash
sudo ./ms21xx-edid --ms-cli ./ms-cli --dry-run set 1080p
```

```bash
sudo ./ms21xx-edid --ms-cli ./ms-cli set 1080p
```

After a successful `set` or `restore`, the change is not live until you do two more things:

1. Unplug and replug the dongle's USB, because the chip reads its EEPROM only at power-up.
2. Replug the HDMI cable, or restart the source, so that the source reads the new EDID.

To go back:

```bash
sudo ./ms21xx-edid --ms-cli ./ms-cli set 720p
```

Or restore any backup the tool saved:

```bash
sudo ./ms21xx-edid --ms-cli ./ms-cli restore ms2109-backups/ms2109-eeprom-YYYYMMDD-HHMMSS.bin
```

To edit an image file without touching any dongle:

```bash
./ms21xx-edid offline in.bin out.bin 1080p
```

Options:

| Option | Meaning |
|---|---|
| `--ms-cli PATH` | ms-tools CLI (default: `ms-cli` in `PATH`, else `./ms-cli`) |
| `--hidraw /dev/hidrawN` | use this node instead of finding the single `534d:2109` device |
| `--backup-dir DIR` | where every image the tool sees is saved, once per content (default `ms2109-backups`) |
| `--dry-run` | read, back up, validate and show the diff, but do not write |
| `--yes` | do not ask before writing |

Keep the backups in a second place as well. You can still return to 720p without them, because `set 720p` rebuilds the original timing from the image currently on the stick.

## EEPROM layout (MS2109)

| Offset | Content |
|---|---|
| `0x00` | magic `a5 5a` |
| `0x02` | big-endian 16-bit length `len` of the code area |
| `0x30 .. 0x30+len` | code and data, including the EDID |
| `0x182` | EDID: 128-byte base block plus 128-byte CEA extension |
| `0x30+len` | big-endian 16-bit sum of bytes `0x02..0x2f`, then big-endian 16-bit sum of the code area |

The rest of the 2 KB EEPROM is `0xff`. The ROM checks the trailer. An image with a wrong trailer is ignored, and the chip falls back to its built-in defaults.

## If the dongle no longer appears on USB

Editing only the EDID cannot cause this; only broken code in the EEPROM could stop the ROM from booting. Should it happen anyway:

1. Open the stick and keep the EEPROM from being read at power-up, for example by bridging its SDA line to GND while plugging it in.
2. The chip then starts from its ROM alone and appears on USB with default settings.
3. Remove the bridge and `restore` a backup.

## Notes

- **Colors:** some of these sticks appear to treat full-range RGB as limited range, so a full-range gray records noticeably lighter.
- **Recording with ffmpeg:** do not combine `-t` with `-use_wallclock_as_timestamps 1 -copyts`. With wallclock timestamps, `-t` cuts everything and ffmpeg writes an empty file. Stop it with `timeout -s INT N ffmpeg ...` instead.
- **Signal loss:** the stream ends whenever the source drops its signal, so restart ffmpeg in a loop to record across reboots.
- **Other chips:** only the MS2109 is handled. The MS2106 and MS2130 use other EEPROM or flash layouts, and the tool refuses them.

## Tests

The offline tests build synthetic images and never touch a dongle:

```bash
python3 -m unittest -q test_ms21xx_edid
```

## Contributing

To add support for other sticks, layouts or chips, see [CONTRIBUTING.md](CONTRIBUTING.md). An agent skill with the same rules is in `.claude/skills/ms21xx-edid/`.

## Sources

- ms-tools, MacroSilicon research and EEPROM access: https://github.com/BertoldVdb/ms-tools
- MS2109 datasheet, whose default EDID prefers 1080p60: https://atta.szlcsc.com/upload/public/pdf/source/20241106/63E0CC799512327484A4AEBE801A6447.pdf
- MS21xx firmware notes: https://github.com/sandbox-pokhara/ms21xx-firmware-research

## License

BSD-2-Clause, see [LICENSE](LICENSE).
