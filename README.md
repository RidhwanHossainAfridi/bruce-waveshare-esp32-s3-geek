<div align="center">

![Bruce Banner](./media/pictures/bruce_banner.jpg)

# 🦈 Bruce Firmware for Waveshare ESP32-S3-GEEK

**Ready-to-flash Bruce v1.17 firmware port for the Waveshare ESP32-S3-GEEK V1.1 USB Dongle — with ST7789 1.14" IPS display fix, reliable 1-bit SDMMC MicroSD support, 2 MB QSPI PSRAM, and a built-in Live PC Web Remote (Web Serial + Python).**

[![Latest Release](https://img.shields.io/github/v/release/RidhwanHossainAfridi/bruce-waveshare-esp32-s3-geek?label=Download%20Binary&color=7c3aed)](https://github.com/RidhwanHossainAfridi/bruce-waveshare-esp32-s3-geek/releases/latest)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](./LICENSE)
[![Board](https://img.shields.io/badge/Board-Waveshare%20ESP32--S3--GEEK%20V1.1-0ea5e9)](./boards/waveshare-esp32-s3-geek/README.md)
[![Base Firmware](https://img.shields.io/badge/Upstream-Bruce%20v1.17-10b981)](https://github.com/BruceDevices/firmware)
[![Web Remote](https://img.shields.io/badge/PC%20Web%20Remote-Web%20Serial%20%2B%20Python-f59e0b)](./tools/bruce-web-remote/README.md)

[Quick Flash Guide](#-quick-install-flash-in-under-2-minutes) •
[Live PC Web Remote](#-live-pc--laptop-web-remote-usb) •
[Hardware Pinout](#-verified-hardware-pinout-waveshare-v11) •
[1-Button Controls](#-1-button-navigation-controls) •
[Technical Fixes](#-what-this-port-fixes-black-screen--microsd) •
[Build From Source](#-build-from-source-platformio) •
[Troubleshooting](#-troubleshooting-faq)

</div>

---

## ✨ Why Use This Port?

The **Waveshare ESP32-S3-GEEK** is a compact USB-A ESP32-S3 dongle (16 MB Flash, 2 MB Quad PSRAM, 1.14" 240×135 ST7789 IPS LCD, MicroSD slot, I²C/GPIO/UART headers), but it is **not officially supported** in upstream Bruce out of the box and hits two major ESP32-S3 hardware pitfalls when ported naively:

- **Fixed: Black Screen / `tft.init()` Freeze** — Properly maps the ST7789 display to SPI3 (`USE_HSPI_PORT=1`, `TFT_MISO=-1`) to avoid the Arduino Core 3.x `periman` `clk_gate=0` SPI deadlock.
- **Fixed: MicroSD Card Not Detected (`f_mount failed: 3` / `0x107`)** — Switches the TF slot from unreliable SPI mode to **1-bit SDMMC @ 10 MHz** with internal pull-ups (`SDMMC_SLOT_FLAG_INTERNAL_PULLUP`), holds `D3/CS (GPIO34)` firmly HIGH, runs a pre-mount `CMD0` clock recovery sequence, and doubles `SERIAL_CMDS_TASK_STACK_SIZE` to **16 KB** for stable SD writes and YMODEM uploads (verified on a 64 GB FAT32 MicroSDXC card).
- **Correct 2 MB Quad PSRAM Configuration** — Uses `qio_qspi` (`ESP32-S3R2`) instead of Octal OPI so Wi-Fi + BLE + WebUI run with full PSRAM stability.
- **Included: Live PC / Laptop Web Remote (`tools/bruce-web-remote/`)** — Control and view Bruce's 240×135 display live from any PC or laptop over USB with zero extra wiring (standalone single-file **Web Serial** HTML or local Python bridge for any browser).
- **Verified Hardware Support** — Full Bruce v1.17 feature suite (Wi-Fi, BLE, BadUSB, WebUI, Files/SD, JS Interpreter, IR/RF/RFID/GPS via H1/H2/H3 headers) tested on real **Waveshare ESP32-S3-GEEK V1.1** hardware.

---

## ⚡ Quick Install (Flash in Under 2 Minutes)

### Option 1: Flash Pre-Built Binary with `esptool` (Recommended)

1. Download **`Bruce-waveshare-esp32-s3-geek-factory.bin`** from the [**Latest Release**](https://github.com/RidhwanHossainAfridi/bruce-waveshare-esp32-s3-geek/releases/latest).
2. Install `esptool` if you don't have it yet:
   ```bash
   pip install esptool
   ```
3. **Enter ROM Download Mode** (only needed if the board has blank/broken firmware — already-running Bruce auto-resets via USB):
   - Unplug the ESP32-S3-GEEK.
   - **Hold the side `BOOT` button (`GPIO0`)**, plug the dongle into a USB port, then release `BOOT` after ~1 second.
4. Flash the full merged factory image to address **`0x0`**:

   **Windows (PowerShell / CMD)** *(replace `COM16` with your port from Device Manager)*:
   ```powershell
   esptool --chip esp32s3 --port COM16 --baud 921600 --before default-reset --after hard-reset write-flash -z --flash-mode dio --flash-freq 80m --flash-size 16MB 0x0 Bruce-waveshare-esp32-s3-geek-factory.bin
   ```

   **Linux / macOS** *(replace `/dev/ttyACM0` or `/dev/cu.usbmodem*`)*:
   ```bash
   esptool --chip esp32s3 --port /dev/ttyACM0 --baud 921600 --before default-reset --after hard-reset write-flash -z --flash-mode dio --flash-freq 80m --flash-size 16MB 0x0 Bruce-waveshare-esp32-s3-geek-factory.bin
   ```

5. **Important first boot tip for MicroSD cards**: After flashing, **unplug and replug the dongle for 2 seconds** so the MicroSD card gets a clean 3.3 V power-on reset into SDMMC mode.

> **Updating an existing Bruce ESP32-S3-GEEK install?** You only need `Bruce-waveshare-esp32-s3-geek-app.bin` flashed to offset **`0x10000`** — this preserves your LittleFS settings (`bruce.conf`).

### Option 2: Flash Directly in Your Browser (Zero CLI Tools)

1. Download **`Bruce-waveshare-esp32-s3-geek-factory.bin`** from [**Releases**](https://github.com/RidhwanHossainAfridi/bruce-waveshare-esp32-s3-geek/releases/latest).
2. Open [**Espressif ESP Launchpad / ESPTool-JS**](https://espressif.github.io/esptool-js/) in **Chrome, Edge, or Brave**.
3. Put the board in ROM Download Mode (hold `BOOT` while plugging into USB) and click **Connect** (`115200` baud).
4. Set Flash Address to **`0x0`**, choose **`Bruce-waveshare-esp32-s3-geek-factory.bin`**, and click **Program**.
5. Unplug and replug USB for 2 seconds to boot Bruce!

---

## 💻 Live PC / Laptop Web Remote (USB)

Because the ESP32-S3-GEEK only has a single button, this repository includes a full-featured **Bruce Web Remote** in [`tools/bruce-web-remote/`](./tools/bruce-web-remote/) (and packaged as `BruceRemote-WebUI.zip` in Releases) so you can control Bruce comfortably with a keyboard and mouse from any computer:

- **Live 240×135 Display Mirror** — Real-time HTML5 `<canvas>` rendering of Bruce's binary `tft_logger` draw stream.
- **D-Pad & Keyboard Navigation** — Arrow keys / `WASD`, `Enter` / `Space` (Select), `Esc` / `Backspace` (Back).
- **Clickable Live Menus** — Syncs with Bruce's `optionsJSON` so you can click menu items directly.
- **Display & System Controls** — Brightness slider, accent color presets, quick-launch apps, hardware RTS reset, and interactive Serial CLI terminal.

### Two Ways to Run the Web Remote

1. **Zero-Install Standalone (Chrome / Edge / Brave / Opera — Windows, macOS, Linux, ChromeOS)**:
   - Double-click [`tools/bruce-web-remote/bruce-remote-standalone.html`](./tools/bruce-web-remote/bruce-remote-standalone.html) (or copy `/BruceRemote/` onto your MicroSD card!).
   - Click **Connect**, pick your ESP32-S3-GEEK serial port, and control Bruce directly over **Web Serial API** — no Python, no server, no internet required.
2. **Local Python Bridge (Works in ANY browser including Firefox & Safari)**:
   - Install `pyserial` once: `pip install pyserial`
   - Run [`start_bruce_remote.bat`](./tools/bruce-web-remote/start_bruce_remote.bat) (Windows) or [`start_bruce_remote.sh`](./tools/bruce-web-remote/start_bruce_remote.sh) (macOS/Linux), then open `http://127.0.0.1:8765`.

> **Portable Trick**: Unzip `BruceRemote-WebUI.zip` into `/BruceRemote/` on your MicroSD card so the standalone Web Remote travels right inside your ESP32-S3-GEEK everywhere you plug it in!

---

## 🎮 1-Button Navigation Controls

The Waveshare ESP32-S3-GEEK has one physical button (`BOOT` on `GPIO0`). Bruce's 1-button HAL maps gestures as follows:

| Button Gesture | Action |
| --- | --- |
| **Short press** | Next / Down |
| **Double press** | Previous / Up |
| **Long press** | Select / OK |
| **Extra-long press** | Back / Escape |

*(Or connect the USB Web Remote above for full keyboard + mouse control!)*

---

## 📌 Verified Hardware Pinout (Waveshare V1.1)

Every pin below is verified against the official Waveshare ESP32-S3-GEEK V1.1 schematic and live hardware testing. Full board details are in [`boards/waveshare-esp32-s3-geek/README.md`](./boards/waveshare-esp32-s3-geek/README.md).

| Subsystem | Pin / Signal | GPIO | Configuration in Bruce |
| --- | --- | ---: | --- |
| **Display (ST7789 1.14" 240×135)** | `MOSI` / `SCLK` / `CS` | `11` / `12` / `10` | `USE_HSPI_PORT=1` (SPI3), 40 MHz, `ROTATION=1`, `CGRAM_OFFSET`, `TFT_INVERSION_ON` |
| **Display Control** | `DC` / `RST` / `BL` / `MISO` | `8` / `9` / `7` / `-1` | `TFT_BACKLIGHT_ON=HIGH` (NPN `SS8050` w/ 10 kΩ pull-up) |
| **MicroSD (`TF1`)** | `CLK` / `CMD` / `D0` | `36` / `35` / `37` | `USE_SD_MMC=1`, 1-bit SDMMC @ 10 MHz, internal pull-ups enabled |
| **MicroSD Idle Lines** | `D1` / `D2` / `D3 (CS)` | `33` / `38` / `34` | `D1`/`D2` `INPUT_PULLUP`, **`D3` driven `OUTPUT HIGH`** |
| **User Button** | `Key1` (`BOOT`) | `0` | `HAS_1_BUTTON=1`, active-LOW (10 kΩ pull-up) |
| **USB-A Male** | `D-` / `D+` | `19` / `20` | Native USB-Serial/JTAG CDC (`ARDUINO_USB_MODE=1`) |
| **`H1` I²C Header (SH1.0 4-pin)** | `SDA` / `SCL` | `16` / `17` | Pre-configured in `bruceConfigPins.i2c_bus` (`1=GND, 2=3V3, 3=SDA, 4=SCL`) |
| **`H2` GPIO Header (SH1.0 3-pin)** | Free GPIOs | `13` / `14` / `6` | Available for IR, RF, NeoPixel, etc. |
| **`H3` UART0 Header (SH1.0 3-pin)** | `RX` / `TX` | `44` / `43` | Pre-configured in `bruceConfigPins.uart_bus` (`1=RX, 2=GND, 3=TX`) |

---

## 🛠️ What This Port Fixes (Black Screen & MicroSD)

If you tried compiling Bruce for the Waveshare ESP32-S3-GEEK before and hit a blank screen or dead SD card, here are the exact root causes fixed in this repository:

1. **ST7789 Black Screen / Hang inside `tft.init()`**:
   - Using `-DUSE_FSPI_PORT` without `-DTFT_MISO=-1` causes `TFT_eSPI` (`TFT_eSPI_ESP32_S3.h`) to alias `TFT_MISO` to `TFT_MOSI` (`GPIO11`).
   - On Arduino-ESP32 3.x, `spi.begin(12, 11, 11, -1)` attaches MISO to pin 11, then `spiAttachMOSI(11)` triggers `periman` → `spiDetachBus_MISO()` → `spiStopBus()`, zeroing `clk_gate` and hanging `writecommand()` forever in `while (*_spi_cmd & SPI_UPDATE)`.
   - **Fix**: `-DUSE_HSPI_PORT=1`, `-DTFT_MISO=-1`, `-DTOUCH_CS=-1` in [`boards/waveshare-esp32-s3-geek/waveshare-esp32-s3-geek.ini`](./boards/waveshare-esp32-s3-geek/waveshare-esp32-s3-geek.ini).

2. **MicroSD Card Mount Failure (`f_mount failed: (3)` / `send_op_cond (1) returned 0x107`)**:
   - The Waveshare ESP32-S3-GEEK PCB has **zero external pull-up resistors** on the `TF1` MicroSD slot and keeps 3.3 V permanently wired to the slot.
   - **Fix**:
     - Added `slot_config.flags |= SDMMC_SLOT_FLAG_INTERNAL_PULLUP;` in [`lib/HAL/sd_card/SD_MMC.cpp`](./lib/HAL/sd_card/SD_MMC.cpp) (only 1-line change to upstream HAL).
     - Configured `-DUSE_SD_MMC=1` at **10 MHz** (`-DBOARD_MAX_SDMMC_FREQ=10000`) for clean signal rise times on internal 45 kΩ pull-ups.
     - Added `_pre_storage_gpio()` in [`boards/waveshare-esp32-s3-geek/interface.cpp`](./boards/waveshare-esp32-s3-geek/interface.cpp) to drive `D3/CS (GPIO34)` `OUTPUT HIGH` and clock idle cycles + `CMD0` before `SD.begin()`.
     - Increased `-DSERIAL_CMDS_TASK_STACK_SIZE=16384` so FatFs SD writes (`storage mkdir`, `storage ymodem`) never overflow the serial task stack.

---

## 🏗️ Build From Source (PlatformIO)

Requires [PlatformIO Core](https://platformio.org/install/cli) (Python 3.10+):

```bash
git clone https://github.com/RidhwanHossainAfridi/bruce-waveshare-esp32-s3-geek.git
cd bruce-waveshare-esp32-s3-geek
pio run -e waveshare-esp32-s3-geek
```

Build outputs:
- **Merged factory image (`0x0`)**: `Bruce-waveshare-esp32-s3-geek.bin` and `.pio/build/waveshare-esp32-s3-geek/firmware.factory.bin`
- **App-only image (`0x10000`)**: `.pio/build/waveshare-esp32-s3-geek/firmware.bin`

Flash directly with PlatformIO:
```bash
pio run -e waveshare-esp32-s3-geek -t upload
```

---

## ❓ Troubleshooting FAQ

<details>
<summary><strong>MicroSD card isn't detected right after flashing (<code>0x107</code> in serial log)</strong></summary>

1. Make sure the MicroSD card is inserted with **gold contact pins facing DOWN** toward the PCB until it clicks, and formatted as **FAT32** (not exFAT — for 64 GB/128 GB cards on Windows, use [GUIFormat](http://ridgecrop.co.uk/index.htm?guiformat.htm) or `mkfs.vfat -F 32` on Linux).
2. **Unplug USB for 2–3 seconds and plug back in.** If previous firmware probed the card in SPI mode, the SD card latches into SPI mode until 3.3 V power is removed (an `esptool` RTS reset does not cut 3.3 V to the slot).

</details>

<details>
<summary><strong>COM port doesn't show up or <code>esptool</code> can't connect</strong></summary>

Hold the side **`BOOT` button (`GPIO0`)** while plugging the Waveshare ESP32-S3-GEEK into USB, then release after 1 second. This forces the ESP32-S3 into ROM Download Mode (`USB VID:PID 303A:1001`). On Linux, make sure your user is in the `dialout` group (`sudo usermod -aG dialout $USER`).

</details>

<details>
<summary><strong>Web Serial ("Connect" button) doesn't appear in my browser</strong></summary>

Web Serial (`navigator.serial`) is supported in desktop **Chrome, Edge, Brave, and Opera**. If you use **Firefox** or **Safari**, run the included Python bridge (`start_bruce_remote.bat` / `start_bruce_remote.sh`) and open `http://127.0.0.1:8765`. Also make sure no other serial monitor (Arduino IDE, PuTTY, PlatformIO Monitor) is holding the COM port open.

</details>

<details>
<summary><strong>Does Bruce's built-in Wi-Fi WebUI also work?</strong></summary>

Yes! Navigate to **Files → WebUI** (or **WiFi → WebUI**) on the device to manage SD card files over Wi-Fi from a phone or laptop as well.

</details>

---

## 🦈 Upstream Bruce Project & Credits

This repository is an independent community fork of [**BruceDevices/firmware**](https://github.com/BruceDevices/firmware) (v1.17) adding full board support for the **Waveshare ESP32-S3-GEEK** and a portable USB Web Remote.

- **Upstream Bruce Repository**: https://github.com/BruceDevices/firmware
- **Official Bruce Wiki & Feature Docs**: https://wiki.bruce.computer/
- **Official Bruce Discord**: https://discord.gg/WJ9XF9czVT
- **Official Bruce Hardware & Boards**: https://bruce.computer/boards

All credit for the Bruce firmware core, Wi-Fi/BLE/BadUSB/RF/RFID/IR modules, and UI goes to the Bruce authors and contributors (see [`THIRD_PARTY.md`](./THIRD_PARTY.md) for complete third-party attributions).

---

## ⚖️ License & Legal Disclaimer

This project is licensed under the **GNU Affero General Public License v3.0 (GNU AGPL-3.0)** — see [`LICENSE`](./LICENSE) for the full license text. All modifications and additions in this fork are released under the same AGPL-3.0 terms.

> **Disclaimer**: Bruce is an offensive-security and red-team firmware intended **strictly for legal, educational, and authorized security testing** on devices and networks you own or have explicit written permission to test. The authors and maintainers assume no liability for any misuse. Use responsibly and in compliance with local laws.
