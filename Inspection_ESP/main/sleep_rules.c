#include "sleep_rules.h"

#define JOIN_MS 20000          /* time to find the Wi-Fi network */
#define WINDOW_MS 5000         /* time for the gateway to connect after a wake-up */
#define RELAY_WINDOW_MS 10000
#define IDLE_SLEEP_S 30
#define SENSOR_SLEEP_S 15
#define NETWORK_SLEEP_S 10     /* then 20 s, then 30 s each time */

sleep_reason_t sleep_check(sleep_memory_t *memory, const sleep_state_t *state, uint16_t *seconds)
{
    if (state->on_trial) return SLEEP_NONE;
    if (!state->wifi) {
        if (state->wifi_ms < JOIN_MS) return SLEEP_NONE;
        if (memory->failed_joins < 3) memory->failed_joins++;
        *seconds = (uint16_t)(NETWORK_SLEEP_S * memory->failed_joins);
        return SLEEP_NETWORK;
    }
    memory->failed_joins = 0;
    /* After a wake-up the gateway gets a short time to connect. It may also clear the failure. */
    bool waited = state->wifi_ms >= (state->relay ? RELAY_WINDOW_MS : WINDOW_MS);
    if (memory->sensor_failed) {
        if (state->gateway ? !state->settled && state->quiet_ms < WINDOW_MS : !waited) return SLEEP_NONE;
        *seconds = SENSOR_SLEEP_S;
        return SLEEP_SENSOR;
    }
    if (!memory->idle_s || (state->gateway && state->busy)) return SLEEP_NONE;
    bool quiet = state->quiet_ms >= memory->idle_s * 1000U;
    if (!quiet && !(state->resumed && !state->gateway && waited)) return SLEEP_NONE;
    *seconds = IDLE_SLEEP_S;
    return SLEEP_IDLE;
}

bool sleep_apply(sleep_memory_t *memory, const uint8_t *message, uint32_t size, bool *busy)
{
    /* type, boot (4), idle seconds (2), sensor failed, busy */
    if (size != SLEEP_SETTINGS_SIZE || message[0] != SLEEP_SETTINGS) return false;
    uint16_t idle_s = (uint16_t)((message[5] << 8) | message[6]);
    if ((idle_s && idle_s < SLEEP_MIN_IDLE_S) || message[7] > 1 || message[8] > 1) return false;
    memory->idle_s = idle_s;
    memory->sensor_failed = message[7];
    *busy = message[8];
    return true;
}
