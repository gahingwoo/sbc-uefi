# sbc-uefi

UEFI firmware (EDK2 / TianoCore) for single board computers, so they boot
like a PC: a firmware setup screen, a boot menu, and standard OS installers
from a USB stick.

This repository is the index. The firmware itself lives in one repository
per SoC family.

**Boards, latest versions and downloads: https://uefi.gahingwoo.com/**

The site is rendered by CI from GitHub releases every three hours and on every
push. Version, date, downloads, checksums and "Released" or "Pre-release"
come from the release; a new one needs no change here.

## Adding or changing a board

Edit [boards.json](boards.json): one entry per board with its vendor group,
SoC, firmware repository, status (`released` or `pre-release`, shown only while
there is no release), OSes, docs
link and one regex per storage that matches its image in the release assets. `windows`
is the address of its Windows page.
Preview locally with `python3 scripts/build_site.py`, then
`python3 -m http.server -d site` and open <http://localhost:8000/>.

## Two languages

Every page is made in English and in Simplified Chinese (`/zh/`). The texts are
pairs `["English", "Chinese"]`: [texts.toml](texts.toml) for the front page, the
dialog and the 404 page, and `[t]` in [windows.toml](windows.toml) for the rest.
A new board needs no text in a second place. `python3 -m unittest discover -s tests`
fails when a text is missing in one language or a page has no twin.

## The Windows pages

[/windows/](https://uefi.gahingwoo.com/windows/) and
[/zh/windows/](https://uefi.gahingwoo.com/zh/windows/) have one page for each
board, made from [windows.toml](windows.toml) (Python 3.11 or later).

- **New release:** nothing to do. The page takes the newest release that has the
  board's image; the NPU, the file size and the checksum come from it. A
  `fallback` release is used when none has the image.
- **New board:** one `[[boards]]` entry in windows.toml. The file explains the
  fields.
- **A board works:** change its `support` from `try` to `confirmed` (or
  `supported`). For the boards we have, the table is woa-rockchip's
  `docs/dev/status.toml`, read at every build.
- **A text changed:** set `updated` to the day.

`python3 tests/test_site.py --live` says where windows.toml and the releases or
the woa-rockchip README differ. It runs every day.

The page uses PatternFly 6. Only the components it uses are vendored, in
`assets/patternfly/patternfly-site.css`, built by `sh assets/patternfly/build.sh`
(pinned version inside; the output is committed and never edited by hand).
Page rules on top of it are in `scripts/site.css`.

To ask for a new board, open an issue with the board name, SoC and a link to
its schematics or device tree. Boards with a device tree in mainline Linux are
the easiest to support.

## Installing

- In a browser: [flash.gahingwoo.com](https://flash.gahingwoo.com) writes the
  firmware over USB (MaskROM).
- On the desktop: [Maskrom Studio](https://github.com/gahingwoo/maskrom-studio)
  writes the firmware, and can install Windows or go back to Armbian or the
  factory image.

## Shared modules

[edk2-extras](https://github.com/gahingwoo/edk2-extras) holds the parts that
do not depend on the board: the on-screen keyboard, the Simplified Chinese
font and touch input.
