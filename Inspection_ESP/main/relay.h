#ifndef RELAY_H
#define RELAY_H
/* Inspection messages over an internet broker, for a gateway on another network. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "cJSON.h"
#include "nvs.h"
#include "relay_link.h"

typedef struct {
    char uri[96], username[33], password[65], link[33];
    uint8_t key[RELAY_KEY_SIZE];
} relay_config_t;

void relay_load(nvs_handle_t storage, relay_config_t *config);
bool relay_save(nvs_handle_t storage, const cJSON *object, relay_config_t *config);
bool relay_start(const relay_config_t *config);
/* Handles at most one waiting message; waits up to 10 ms for it. Call from one task only. */
relay_result_t relay_poll(uint8_t payload[RELAY_MAX_MESSAGE], size_t *size);
bool relay_send(const uint8_t *payload, size_t size);
bool relay_connected(void);
void relay_end(void);

#endif
