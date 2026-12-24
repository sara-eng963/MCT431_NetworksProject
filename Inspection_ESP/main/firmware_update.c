#include "firmware_update.h"
#include <string.h>

static uint32_t get32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static void put32(uint8_t *p, uint32_t value)
{
    for (int index = 0; index < 4; ++index) p[index] = (uint8_t)(value >> (24 - 8 * index));
}

static void send_info(firmware_update_t *update)
{
    uint8_t message[7 + FIRMWARE_VERSION_SIZE] = {FIRMWARE_INFO};
    firmware_info_t info = {0};
    firmware_flash_info(&info);
    put32(message + 1, update->boot_id);
    message[5] = info.slot;
    message[6] = info.returned;
    memcpy(message + 7, info.version, sizeof(info.version));
    update->send(message, sizeof(message), update->context);
}

static firmware_result_t begin(firmware_update_t *update, uint32_t size)
{
    /* The gateway repeats Begin when the answer was lost. */
    if (update->active && !update->received && size == update->size) return FIRMWARE_OK;
    firmware_update_end(update);
    firmware_result_t result = size ? firmware_flash_begin(size) : FIRMWARE_WRONG;
    update->active = result == FIRMWARE_OK;
    update->size = size;
    update->received = 0;
    return result;
}

static firmware_result_t data(firmware_update_t *update, uint32_t offset, const uint8_t *bytes, size_t count)
{
    if (!update->active) return FIRMWARE_ORDER;
    /* Repeated data, or data after a gap: the reply says where to continue. */
    if (offset != update->received) return FIRMWARE_OK;
    firmware_result_t result = count > update->size - offset ? FIRMWARE_WRONG
                                                              : firmware_flash_write(offset, bytes, count);
    if (result == FIRMWARE_OK) update->received += (uint32_t)count;
    else firmware_update_end(update);
    return result;
}

static firmware_result_t finish(firmware_update_t *update)
{
    if (update->finished) return FIRMWARE_OK;
    if (!update->active || update->received != update->size) return FIRMWARE_ORDER;
    firmware_result_t result = firmware_flash_finish();
    update->active = false;
    update->finished = result == FIRMWARE_OK;
    return result;
}

void firmware_update_init(firmware_update_t *update, uint32_t boot_id, firmware_send_fn send, void *context)
{
    memset(update, 0, sizeof(*update));
    update->boot_id = boot_id;
    update->send = send;
    update->context = context;
}

void firmware_update_end(firmware_update_t *update)
{
    if (update->active) firmware_flash_abort();
    update->active = false;
}

bool firmware_update_receive(firmware_update_t *update, const uint8_t *message, size_t size, bool allowed)
{
    if (!size || message[0] < FIRMWARE_QUERY || message[0] > FIRMWARE_REPLY) return false;
    if (size < 5 || get32(message + 1) != update->boot_id) return true;
    firmware_result_t result;
    if (message[0] == FIRMWARE_QUERY && size == 5) {
        send_info(update);
        return true;
    }
    if (message[0] == FIRMWARE_BEGIN && size == 9) {
        result = allowed && !update->finished ? begin(update, get32(message + 5)) : FIRMWARE_REFUSED;
    } else if (message[0] == FIRMWARE_DATA && size > 9 && size <= 9 + FIRMWARE_MAX_DATA) {
        result = allowed ? data(update, get32(message + 5), message + 9, size - 9) : FIRMWARE_REFUSED;
    } else if (message[0] == FIRMWARE_FINISH && size == 5) {
        result = finish(update);
    } else {
        return true;
    }
    uint8_t reply[11] = {FIRMWARE_REPLY};
    put32(reply + 1, update->boot_id);
    reply[5] = message[0];
    reply[6] = (uint8_t)result;
    put32(reply + 7, update->received);
    update->send(reply, sizeof(reply), update->context);
    return true;
}
