# Waveshare ESP32-S3-GEEK V1.1 — Bruce Board Support

![Waveshare ESP32-S3-GEEK V1.1 Pinout Diagram](../../media/waveshare-s3-geek/pinout-diagram.png)

Board definition, hardware pinout, and technical bring-up notes for running **Bruce Firmware** on the **Waveshare ESP32-S3-GEEK V1.1** USB dongle.

## Hardware Specifications

| Component | Specification |
| --- | --- |
| **SoC** | Espressif **ESP32-S3R2** (Dual-core Xtensa LX7 @ 240 MHz, Wi-Fi 4 + BLE 5.0) |
| **PSRAM** | 2 MB Embedded **Quad (QSPI)** PSRAM (`board_build.arduino.memory_type = qio_qspi` — *not* Octal/OPI) |
| **Flash** | 16 MB QIO SPI Flash (Winbond `W25Q128`, 80 MHz) |
| **Display** | 1.14" **ST7789** IPS LCD, 240×135 landscape (`ROTATION=1`, `CGRAM_OFFSET`, `TFT_INVERSION_ON`), no touch |
| **MicroSD Slot** | `TF1` push-push MicroSD slot, wired for 1-bit/4-bit SDMMC (**no external pull-up resistors on PCB**) |
| **Button** | Single physical `BOOT` button (`Key1`) on `GPIO0` (active-LOW, 10 kΩ pull-up). No hardware `RESET` button. |
| **USB Interface** | Direct USB-A male native USB (`GPIO19` D-, `GPIO20` D+, `ARDUINO_USB_MODE=1`, `ARDUINO_USB_CDC_ON_BOOT=1`) |
| **Expansion Headers** | `H1` 4-pin SH1.0 I²C, `H2` 3-pin SH1.0 GPIO, `H3` 3-pin SH1.0 UART0 |

## Verified Pinout (From Waveshare V1.1 Schematic)

### ST7789 1.14" IPS Display (SPI3 / HSPI)
| Signal | GPIO | Notes |
| --- | ---: | --- |
| `MOSI` (SDA) | `11` | `TFT_MOSI=11` |
| `SCLK` (SCL) | `12` | `TFT_SCLK=12` |
| `CS` | `10` | `TFT_CS=10` |
| `DC` | `8` | `TFT_DC=8` |
| `RST` | `9` | `TFT_RST=9` |
| `BL` (Backlight) | `7` | NPN `SS8050` with 10 kΩ pull-up to 3V3 (`TFT_BACKLIGHT_ON=HIGH`) |
| `MISO` | `-1` | Unconnected — **must be `-1`** with `USE_HSPI_PORT=1` |

### MicroSD Card Slot (`TF1` — 1-Bit SDMMC @ 10 MHz)
| Signal | GPIO | Notes |
| --- | ---: | --- |
| `CLK` | `36` | Internal pull-up enabled |
| `CMD` | `35` | Internal pull-up enabled |
| `D0` | `37` | Internal pull-up enabled |
| `D1` | `33` | Pulled HIGH (`INPUT_PULLUP`) |
| `D2` | `38` | Pulled HIGH (`INPUT_PULLUP`) |
| `D3 / CS` | `34` | **Driven `OUTPUT HIGH`** in 1-bit SDMMC so the card never latches into SPI mode |

### Button & SH1.0 Expansion Headers
| Interface | Pin 1 | Pin 2 | Pin 3 | Pin 4 |
| --- | --- | --- | --- | --- |
| `Key1` (BOOT) | `GPIO0` | — | — | — |
| `H1` (I²C) | `GND` | `3V3` | `GPIO16` (SDA) | `GPIO17` (SCL) |
| `H2` (GPIO) | `GPIO13` | `GPIO14` | `GPIO6` | — |
| `H3` (UART0) | `GPIO44` (RX) | `GND` | `GPIO43` (TX) | — |

## Key Engineering Fixes in This Port

1. **ST7789 Black Screen / `tft.init()` Deadlock Fix (`USE_HSPI_PORT=1` + `TFT_MISO=-1`)**:
   On ESP32-S3 with Arduino Core 3.x, omitting `USE_HSPI_PORT` causes `TFT_eSPI` (`TFT_eSPI_ESP32_S3.h`) to alias `TFT_MISO = TFT_MOSI (11)`. During `spi.begin(12, 11, 11, -1)`, `periman` detaches MISO when MOSI claims GPIO 11, calling `spiStopBus()` and clearing `clk_gate`, causing the first `writecommand()` to spin forever in `while (*_spi_cmd & SPI_UPDATE)`. Assigning `USE_HSPI_PORT=1` (`SPI3`) with `TFT_MISO=-1` resolves the deadlock completely.
2. **MicroSD Mount & Write Reliability Fix (1-Bit `SD_MMC` @ 10 MHz)**:
   The Waveshare ESP32-S3-GEEK V1.1 PCB omits external 10 kΩ pull-ups on `TF1`. This board target enables `SDMMC_SLOT_FLAG_INTERNAL_PULLUP` in `lib/HAL/sd_card/SD_MMC.cpp`, runs 1-bit SDMMC at 10 MHz (`BOARD_MAX_SDMMC_FREQ=10000`), holds `GPIO34 (D3/CS)` firmly HIGH, clocks a pre-mount recovery + `CMD0` sequence in `_pre_storage_gpio()`, and doubles `SERIAL_CMDS_TASK_STACK_SIZE` to `16384` bytes for reliable FatFs SD writes and YMODEM transfers.

## Build & Flash

```bash
pio run -e waveshare-esp32-s3-geek
```

Flash the merged factory binary (address `0x0`) using `esptool`:

```bash
esptool --chip esp32s3 --port <PORT> --baud 921600 write-flash -z 0x0 Bruce-waveshare-esp32-s3-geek.bin
```
