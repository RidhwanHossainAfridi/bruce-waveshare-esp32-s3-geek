// Waveshare ESP32-S3-GEEK V1.1 board interface.
//
// Hardware: ESP32-S3R2 (2MB quad PSRAM), 16MB Winbond W25Q128 flash,
// 1.14" ST7789 240x135 IPS (no touch), single BOOT button on GPIO0,
// microSD (TF1) in 1-bit SDMMC mode (CLK=36, CMD=35, D0=37, D3=34 held HIGH),
// H1 4-pin SH1.0 I2C (SDA=16, SCL=17), H3 3-pin SH1.0 UART0 (RX=44, TX=43),
// direct USB-A male native USB. No PMIC, no battery: powerOff() is a no-op.

#include "core/powerSave.h"
#include "core/sd_functions.h"
#include "hal/bright/bright.h"
#include "hal/device.h"
#include "hal/inputs/buttons.h"
#include <globals.h>
#include <interface.h>

// The only button: the BOOT key wired to GPIO0 (active LOW, 10k external pull-up).
// 1-button HAL mapping: short = Next, double = Prev, long = Sel, extra long = Esc.
#define BTN_PIN 0

#ifdef USE_SD_MMC
#define PIN_SD_CLK 36
#define PIN_SD_CMD 35
#define PIN_SD_D0  37
#define PIN_SD_D1  33
#define PIN_SD_D2  38
#define PIN_SD_D3  34

// Recover an already-powered SD card after a soft/RTS reset (TF1 has no power switch
// and no external pull-ups on the Waveshare ESP32-S3-GEEK PCB). Holding D3/CS HIGH
// while clocking idle cycles + SDMMC CMD0 returns a desynced card to SDMMC idle state.
static void recoverSdmmcCard() {
    pinMode(PIN_SD_D1, INPUT_PULLUP);
    pinMode(PIN_SD_D2, INPUT_PULLUP);
    pinMode(PIN_SD_D0, INPUT_PULLUP);

    // In 1-bit SDMMC mode, the card never drives D3/CS; hold it firmly HIGH so CMD0
    // keeps the card in SDMMC mode rather than latching into SPI mode.
    pinMode(PIN_SD_D3, OUTPUT);
    digitalWrite(PIN_SD_D3, HIGH);

    pinMode(PIN_SD_CMD, OUTPUT);
    digitalWrite(PIN_SD_CMD, HIGH);
    pinMode(PIN_SD_CLK, OUTPUT);
    digitalWrite(PIN_SD_CLK, LOW);
    delay(2);

    // 160 idle clocks (~200 kHz) to flush any in-progress transfer from before reset
    for (int i = 0; i < 160; i++) {
        digitalWrite(PIN_SD_CLK, HIGH);
        delayMicroseconds(3);
        digitalWrite(PIN_SD_CLK, LOW);
        delayMicroseconds(3);
    }

    // Send SDMMC CMD0 (GO_IDLE_STATE): 0x40 0x00 0x00 0x00 0x00 0x95
    static const uint8_t cmd0[6] = {0x40, 0x00, 0x00, 0x00, 0x00, 0x95};
    for (int rep = 0; rep < 2; rep++) {
        for (int b = 0; b < 6; b++) {
            uint8_t val = cmd0[b];
            for (int bit = 7; bit >= 0; bit--) {
                digitalWrite(PIN_SD_CMD, (val >> bit) & 1);
                delayMicroseconds(2);
                digitalWrite(PIN_SD_CLK, HIGH);
                delayMicroseconds(3);
                digitalWrite(PIN_SD_CLK, LOW);
                delayMicroseconds(2);
            }
        }
        digitalWrite(PIN_SD_CMD, HIGH);
        for (int i = 0; i < 40; i++) {
            digitalWrite(PIN_SD_CLK, HIGH);
            delayMicroseconds(3);
            digitalWrite(PIN_SD_CLK, LOW);
            delayMicroseconds(3);
        }
    }

    // Release CLK/CMD to INPUT_PULLUP before handing them to the SDMMC peripheral;
    // keep D3/CS driven HIGH for 1-bit SDMMC.
    pinMode(PIN_SD_CLK, INPUT_PULLUP);
    pinMode(PIN_SD_CMD, INPUT_PULLUP);
    delay(15);
}
#endif

static DeviceButtons buttonsCfg() {
    DeviceButtons cfg;
    cfg.btn1 = BTN_PIN;
    return cfg;
}

/***************************************************************************************
** Function name: _setup_gpio()
** Location: main.cpp
** Description:   initial setup for the device
***************************************************************************************/
void _setup_gpio() {
    // Single BOOT button; display pins come from the .ini -D flags.
    hal_buttons_init(buttonsCfg(), 1);

    // Expose Waveshare ESP32-S3-GEEK V1.1 SH1.0 expansion headers
    bruceConfigPins.i2c_bus = {(gpio_num_t)16, (gpio_num_t)17};  // H1: SDA=16, SCL=17
    bruceConfigPins.uart_bus = {(gpio_num_t)44, (gpio_num_t)43}; // H3: RX=44, TX=43

#ifdef USE_SD_MMC
    pinMode(PIN_SD_D3, OUTPUT);
    digitalWrite(PIN_SD_D3, HIGH);
    SD.setPins(PIN_SD_CLK, PIN_SD_CMD, PIN_SD_D0);
#endif
}

/***************************************************************************************
** Function name: _pre_storage_gpio()
** Location: main.cpp
** Description:   Runs right before begin_storage() -> setupSdCard()
***************************************************************************************/
void _pre_storage_gpio() {
#ifdef USE_SD_MMC
    recoverSdmmcCard();
#endif
}

/*********************************************************************
** Function: setBrightness
** location: settings.cpp
** set brightness value
**********************************************************************/
void _setBrightness(uint8_t brightval) { hal_bright_set(TFT_BL, brightval); }

/*********************************************************************
** Function: InputHandler
** Handles the variables PrevPress, NextPress, SelPress, AnyKeyPress and EscPress
**********************************************************************/
void InputHandler(void) { hal_buttons_poll_1(buttonsCfg()); }

/*********************************************************************
** Function: powerOff
** location: mykeyboard.cpp
** USB-powered board with no power rail to switch: nothing to do.
**********************************************************************/
void powerOff() {}
