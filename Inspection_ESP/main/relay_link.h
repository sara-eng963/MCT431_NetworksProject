#ifndef RELAY_LINK_H
#define RELAY_LINK_H
/* End-to-end protection for inspection messages, over direct TCP or an internet broker.
   No ESP-IDF dependency: the same file is tested on the PC. See docs/encryption.md. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define RELAY_KEY_SIZE 32
#define RELAY_NONCE_SIZE 16
#define RELAY_MAX_PAYLOAD 1040 /* to B: a firmware block with its header */
#define RELAY_MAX_REPLY 128    /* from B */
#define RELAY_ACCEPT_SIZE (1 + 2 * RELAY_NONCE_SIZE + 16)
#define RELAY_HEADER_SIZE 17
#define RELAY_MAX_MESSAGE (RELAY_HEADER_SIZE + RELAY_MAX_PAYLOAD + 16)
#define RELAY_MAX_SEALED (RELAY_HEADER_SIZE + RELAY_MAX_REPLY + 16)

typedef struct {
    uint8_t receive_key[RELAY_KEY_SIZE], send_key[RELAY_KEY_SIZE], id[8];
} relay_keys_t;

typedef struct {
    uint8_t key[RELAY_KEY_SIZE];
    uint8_t gateway_nonce[RELAY_NONCE_SIZE], own_nonce[RELAY_NONCE_SIZE];
    relay_keys_t offered, current;
    bool has_offer, active;
    uint64_t received, sent;
} relay_link_t;

typedef enum {
    RELAY_IGNORED,  /* wrong key, old, repeated or damaged */
    RELAY_REPLY,    /* output holds a handshake answer to publish */
    RELAY_STARTED,  /* a new session begins; output holds its first message */
    RELAY_MESSAGE,  /* output holds a message of the current session */
    RELAY_CLOSED,   /* the gateway ended the session */
} relay_result_t;

void relay_link_init(relay_link_t *link, const uint8_t key[RELAY_KEY_SIZE]);
/* random supplies fresh bytes for a possible handshake answer. output needs RELAY_MAX_MESSAGE bytes. */
relay_result_t relay_link_receive(relay_link_t *link, const uint8_t *message, size_t size,
                                  const uint8_t random[RELAY_NONCE_SIZE],
                                  uint8_t *output, size_t *output_size);
/* Returns the message size, or 0 without an active session. output needs RELAY_MAX_SEALED bytes. */
size_t relay_link_seal(relay_link_t *link, const uint8_t *payload, size_t size, uint8_t *output);
void relay_link_end(relay_link_t *link);

#endif
