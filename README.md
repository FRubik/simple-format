# simple-format

*[Leia em português](README.pt-BR.md)*

A dead-simple formatter for USB drives and memory cards on Linux, modeled on
the Windows **Format** dialog: pick the drive, keep the defaults, click
**Start**. No partition editor, no jargon.

![Main window](assets/prints/janela.png)

The interface is in Brazilian Portuguese.

## What it does

- Lists only **removable drives** (USB sticks, SD cards) and refreshes the list
  when one is plugged in or removed. A disk with anything mounted outside
  `/run/media`, `/media` or `/mnt` is never offered, so the system disk is out.
- Windows-like defaults: **FAT32** up to 32 GB, **exFAT** above that, with the
  allocation unit size Windows would pick. NTFS and ext4 are also available.
- The volume label is adjusted to what the chosen file system accepts (FAT32:
  11 characters, uppercase).
- Formatting **rebuilds the whole drive**: a new MBR partition table with one
  partition spanning the full device. This also fixes sticks that look "small"
  after an ISO was written to them.
- Untick **Quick format** to zero the whole drive first (progress bar shows the
  percentage).
- The new volume is mounted at the end, ready to use.

Everything goes through **UDisks2** over D-Bus: no `sudo`. If your system asks
for a password, polkit shows its own dialog.

## Requirements

- Linux with **UDisks2** running (default on KDE, GNOME and most desktops)
- Python 3.12+, **PyQt6** and **jeepney** (pure-Python D-Bus)
- mkfs tools for the file systems you want: `dosfstools` (FAT32), `exfatprogs`
  (exFAT), `ntfs-3g` (NTFS), `e2fsprogs` (ext4)

On Arch: `sudo pacman -S python-pyqt6 python-jeepney udisks2 dosfstools exfatprogs ntfs-3g`

## Install and run

```bash
uv tool install git+https://github.com/FRubik/simple-format
simple-format              # or: simple-format /dev/sdb  (preselects the drive)
```

Or run straight from a clone, with PyQt6 and jeepney from your distro:

```bash
git clone https://github.com/FRubik/simple-format && cd simple-format
python3 -m simple_format
```

To get a menu entry, copy [`packaging/simple-format.desktop`](packaging/simple-format.desktop)
to `~/.local/share/applications/` (it runs the `simple-format` command).

## Tests

```bash
python3 -m unittest -v
```

The suite runs without touching any disk: a fake UDisks in memory
([`tests/falso_udisks.py`](tests/falso_udisks.py)) covers the whole format flow
and the window. It also runs Ruff (lint + format check).

To test on a **real** drive (it **erases everything** on it):

```bash
SIMPLE_FORMAT_TEST_DEVICE=/dev/sdX python3 -m unittest tests.test_dispositivo_real -v
```

The screenshots are generated from the real window with a simulated drive:
`python3 scripts/gerar_prints.py`.

## License

[MIT](LICENSE)
