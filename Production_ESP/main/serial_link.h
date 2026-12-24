
#ifndef SERIAL_LINK_H
#define SERIAL_LINK_H

#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "atr.h"

// Maximum payload supported by this implementation.
#define SERIAL_LINK_MAX_PAYLOAD 128U

esp_err_t serial_link_init(void);
// Waits up to `wait` ticks for the first byte, then only consumes buffered bytes.
bool serial_link_receive_atr(uint8_t *buffer, size_t capacity, atr_record_t *record,
                             TickType_t wait);

esp_err_t serial_link_send_atr(
    uint16_t test_id,
    uint32_t seq,
    const uint8_t *payload,
    uint16_t payload_len
);

#endif
