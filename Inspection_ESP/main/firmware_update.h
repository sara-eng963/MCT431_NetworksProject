#ifndef FIRMWARE_UPDATE_H
#define FIRMWARE_UPDATE_H
/* New firmware over the gateway link. The rules are here, without ESP-IDF, so they are tested on
   the PC. firmware_flash.c writes the flash. See docs/wireless-updates.md. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FIRMWARE_MAX_DATA 1024
#define FIRMWARE_VERSION_SIZE 32

enum { FIRMWARE_QUERY = 22, FIRMWARE_INFO, FIRMWARE_BEGIN, FIRMWARE_DATA, FIRMWARE_FINISH, FIRMWARE_REPLY };
typedef enum {
    FIRMWARE_OK,
    FIRMWARE_REFUSED,  /* an inspection is running, or the link is not encrypted */
    FIRMWARE_ORDER,    /* no update is open, or data is missing */
    FIRMWARE_WRONG,    /* too large, or not made for this station */
    FIRMWARE_FLASH,    /* the flash could not be written */
    FIRMWARE_DAMAGED,  /* the complete image failed its check */
} firmware_result_t;

typedef struct {
    uint8_t slot;
    bool returned; /* The other slot holds firmware that was started and then given up. */
    char version[FIRMWARE_VERSION_SIZE];
} firmware_info_t;

typedef void (*firmware_send_fn)(const uint8_t *, size_t, void *);
typedef struct {
    uint32_t boot_id, size, received;
    bool active, finished; /* finished: restart to run the new firmware */
    firmware_send_fn send;
    void *context;
} firmware_update_t;

void firmware_update_init(firmware_update_t *update, uint32_t boot_id, firmware_send_fn send, void *context);
/* Returns false if the message is not about firmware. allowed is false while B must not be updated. */
bool firmware_update_receive(firmware_update_t *update, const uint8_t *message, size_t size, bool allowed);
/* Call when the link ends. An unfinished image is dropped and the current firmware stays. */
void firmware_update_end(firmware_update_t *update);

/* Implemented by firmware_flash.c on the board. */
void firmware_flash_info(firmware_info_t *info);
firmware_result_t firmware_flash_begin(uint32_t size);
firmware_result_t firmware_flash_write(uint32_t offset, const uint8_t *data, size_t size);
firmware_result_t firmware_flash_finish(void);
void firmware_flash_abort(void);
/* True after the first start of new firmware, until it is confirmed. */
bool firmware_flash_on_trial(void);
bool firmware_flash_confirm(void);
/* Restarts into the previous firmware. */
void firmware_flash_go_back(void);

#endif
