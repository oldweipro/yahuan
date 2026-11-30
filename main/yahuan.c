#include <assert.h>
#include <stdint.h>

#include "driver/uart.h"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// GPIO17 -> UT-01 RX; GND -> UT-01 GND. Servo plugs into UT-01.
// This TX-only demo requires a UART-to-single-wire servo adapter.
#define SERVO_UART UART_NUM_1
#define SERVO_TX_GPIO 17
#define SERVO_BAUD 115200
#define SERVO_ID 254  // Broadcast: connect only ONE unloaded servo for this demo.

static const char *TAG = "servo";

// JOHO WRITE DATA: FF FF ID LEN 03 ADDR DATA... CHECKSUM.
static void servo_write(uint8_t address, const uint8_t *data, size_t size)
{
    uint8_t packet[11];  // Largest command here: 4 data bytes + 7 overhead.
    assert(size <= sizeof(packet) - 7);
    packet[0] = 0xFF;
    packet[1] = 0xFF;
    packet[2] = SERVO_ID;
    packet[3] = (uint8_t)(size + 3);
    packet[4] = 0x03;
    packet[5] = address;

    uint8_t sum = packet[2] + packet[3] + packet[4] + packet[5];
    for (size_t i = 0; i < size; ++i) {
        packet[6 + i] = data[i];
        sum += data[i];
    }
    packet[6 + size] = (uint8_t)~sum;
    ESP_ERROR_CHECK(uart_write_bytes(SERVO_UART, packet, size + 7) == (int)(size + 7)
                        ? ESP_OK : ESP_FAIL);
    ESP_ERROR_CHECK(uart_wait_tx_done(SERVO_UART, pdMS_TO_TICKS(100)));
    vTaskDelay(pdMS_TO_TICKS(20));
}

static void servo_move(uint16_t position, uint16_t duration_ms)
{
    // Position 0..4095; JOHO uses big-endian position and time (milliseconds).
    const uint8_t data[] = {
        (uint8_t)(position >> 8), (uint8_t)position,
        (uint8_t)(duration_ms >> 8), (uint8_t)duration_ms,
    };
    servo_write(0x2A, data, sizeof(data));
    ESP_LOGI(TAG, "Sent position=%u, duration=%u ms (no feedback)",
             (unsigned)position, (unsigned)duration_ms);
}

void app_main(void)
{
    const uart_config_t config = {
        .baud_rate = SERVO_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_driver_install(SERVO_UART, 256, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(SERVO_UART, &config));
    ESP_ERROR_CHECK(uart_set_pin(SERVO_UART, SERVO_TX_GPIO, UART_PIN_NO_CHANGE,
                               UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));

    // Allow the external servo supply to stabilize before sending commands.
    vTaskDelay(pdMS_TO_TICKS(2000));
    const uint8_t enabled = 1;
    servo_write(0x1C, &enabled, 1);  // Position/servo mode.
    servo_write(0x28, &enabled, 1);  // Enable torque.
    servo_move(2048, 2000);
    vTaskDelay(pdMS_TO_TICKS(2500));

    while (1) {
        servo_move(1800, 1000);
        vTaskDelay(pdMS_TO_TICKS(2000));
        servo_move(2300, 1000);
        vTaskDelay(pdMS_TO_TICKS(2000));
    }
}
