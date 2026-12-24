#ifndef SLEEP_RULES_H
#define SLEEP_RULES_H
/* When B sleeps and for how long. No ESP-IDF dependency: tested on the PC. See docs/sleep-mode.md. */
#include <stdbool.h>
#include <stdint.h>

#define SLEEP_DEFAULT_IDLE_S 300
#define SLEEP_MIN_IDLE_S 20

/* Gateway link messages, next to those of inspection.h and firmware_update.h. */
enum { SLEEP_SETTINGS = 28, SLEEP_SETTINGS_REPLY, SLEEP_NOTICE };
#define SLEEP_SETTINGS_SIZE 9
#define SLEEP_NOTICE_SIZE 8

typedef enum { SLEEP_NONE, SLEEP_IDLE, SLEEP_SENSOR, SLEEP_NETWORK } sleep_reason_t;

/* Kept while B sleeps. A reset or power cut restores the defaults. */
typedef struct {
    uint16_t idle_s;       /* 0: never sleep because of inactivity */
    bool sensor_failed;
    uint8_t failed_joins;  /* wake-ups in a row without Wi-Fi */
    uint8_t last_reason;
} sleep_memory_t;

typedef struct {
    bool wifi, gateway;
    bool settled;          /* the gateway has sent its settings in this session */
    bool busy;             /* the gateway has a batch open */
    bool relay;            /* the internet link needs more time to connect */
    bool resumed;          /* B woke up and has not been used since */
    bool on_trial;         /* new firmware: sleeping now would undo the update */
    uint32_t wifi_ms;      /* since Wi-Fi connected or was lost */
    uint32_t quiet_ms;     /* since the last command, job or test record */
} sleep_state_t;

/* Returns why B should sleep now, and for how many seconds. */
sleep_reason_t sleep_check(sleep_memory_t *memory, const sleep_state_t *state, uint16_t *seconds);
/* Applies a settings message. Returns false if it is not valid. */
bool sleep_apply(sleep_memory_t *memory, const uint8_t *message, uint32_t size, bool *busy);

#endif
