# sbc-uefi

UEFI firmware (EDK2 / TianoCore) for single board computers, so they boot
like a PC: a firmware setup screen, a boot menu, and standard OS installers
from a USB stick.

This repository is the index. The firmware itself lives in one repository
per SoC family, listed below with each board's status and downloads.

## Boards

### Rockchip

| Board | SoC | Firmware | Status | OS | Download |
|---|---|---|---|---|---|
| JLCLab (LCKFB) TaishanPi 3M | RK3576 | [edk2-rk3576](https://github.com/gahingwoo/edk2-rk3576) | Released | Linux, Windows 11 | [latest release](https://github.com/gahingwoo/edk2-rk3576/releases/latest) |
| ArmSoM CM5-IO | RK3576 | [edk2-rk3576](https://github.com/gahingwoo/edk2-rk3576) | Released | Linux, Windows 11 | [latest release](https://github.com/gahingwoo/edk2-rk3576/releases/latest) |
| Radxa ROCK 4D | RK3576 | [edk2-rk3576](https://github.com/gahingwoo/edk2-rk3576) | Released | Linux, Windows 11 | [latest release](https://github.com/gahingwoo/edk2-rk3576/releases/latest) |
| JLCLab (LCKFB) TaishanPi 4M | RK3588 | to be submitted to [edk2-rk3588](https://github.com/edk2-porting/edk2-rk3588) | In progress | Linux | not yet |
| JLCLab (LCKFB) TaishanPi 1M | RK3566 | not published yet | In progress | Linux | not yet |

Each download link opens the latest release of that board's firmware
repository; the image names for each board are listed there.

## Installing

- In a browser: [flash.gahingwoo.com](https://flash.gahingwoo.com) writes the
  firmware over USB (MaskROM).
- On the desktop: [Maskrom Studio](https://github.com/gahingwoo/maskrom-studio)
  writes the firmware, and can install Windows or go back to Armbian or the
  factory image.

## Shared modules

[edk2-extras](https://github.com/gahingwoo/edk2-extras) holds the parts that
do not depend on the board: the on-screen keyboard, the Simplified Chinese
font and touch input. The firmware repositories will include it as a
submodule.

## Adding a board

Open an issue with the board name, SoC and a link to its schematics or device
tree. Boards with a public device tree in mainline Linux are the easiest to
support.
