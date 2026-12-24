#include "relay_link.h"

#include <string.h>
#include "mbedtls/constant_time.h"
#include "mbedtls/gcm.h"
#include "mbedtls/md.h"
#include "mbedtls/platform_util.h"

#define TYPE_OPEN 1
#define TYPE_ACCEPT 2
#define TYPE_DATA 3
#define TAG_SIZE 16
#define OPEN_SIZE (1 + RELAY_NONCE_SIZE + TAG_SIZE)

static bool hmac(const uint8_t *key, const char *label, const uint8_t *first, const uint8_t *second,
                 uint8_t output[32])
{
    uint8_t text[32 + 2 * RELAY_NONCE_SIZE];
    size_t size = strlen(label);
    memcpy(text, label, size);
    memcpy(text + size, first, RELAY_NONCE_SIZE);
    size += RELAY_NONCE_SIZE;
    if (second) {
        memcpy(text + size, second, RELAY_NONCE_SIZE);
        size += RELAY_NONCE_SIZE;
    }
    return mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), key, RELAY_KEY_SIZE,
                           text, size, output) == 0;
}

static bool gcm(const uint8_t *key, bool encrypt, const uint8_t *header, const uint8_t *input,
                size_t size, uint8_t *output, uint8_t *tag)
{
    /* The key is unique to one direction of one session, and the counter never repeats in it. */
    uint8_t nonce[12] = {0};
    memcpy(nonce + 4, header + 9, 8);
    mbedtls_gcm_context context;
    mbedtls_gcm_init(&context);
    bool done = mbedtls_gcm_setkey(&context, MBEDTLS_CIPHER_ID_AES, key, 256) == 0;
    if (done && encrypt) {
        done = mbedtls_gcm_crypt_and_tag(&context, MBEDTLS_GCM_ENCRYPT, size, nonce, sizeof(nonce), header,
                                         RELAY_HEADER_SIZE, input, output, TAG_SIZE, tag) == 0;
    } else if (done) {
        done = mbedtls_gcm_auth_decrypt(&context, size, nonce, sizeof(nonce), header, RELAY_HEADER_SIZE,
                                        tag, TAG_SIZE, input, output) == 0;
    }
    mbedtls_gcm_free(&context);
    return done;
}

static uint64_t get_u64(const uint8_t *bytes)
{
    uint64_t value = 0;
    for (int index = 0; index < 8; ++index) value = (value << 8) | bytes[index];
    return value;
}

void relay_link_init(relay_link_t *link, const uint8_t key[RELAY_KEY_SIZE])
{
    memset(link, 0, sizeof(*link));
    memcpy(link->key, key, RELAY_KEY_SIZE);
}

void relay_link_end(relay_link_t *link)
{
    mbedtls_platform_zeroize(&link->current, sizeof(link->current));
    link->active = false;
}

static relay_result_t answer_open(relay_link_t *link, const uint8_t *message, const uint8_t *random,
                                  uint8_t *output, size_t *output_size)
{
    uint8_t mac[32];
    const uint8_t *nonce = message + 1;
    if (!hmac(link->key, "mct431-open", nonce, NULL, mac) ||
        mbedtls_ct_memcmp(mac, nonce + RELAY_NONCE_SIZE, TAG_SIZE) != 0) {
        return RELAY_IGNORED;
    }
    /* The gateway repeats Open until it is answered. Give a repeat the same answer. */
    if (!link->has_offer || memcmp(nonce, link->gateway_nonce, RELAY_NONCE_SIZE) != 0) {
        memcpy(link->gateway_nonce, nonce, RELAY_NONCE_SIZE);
        memcpy(link->own_nonce, random, RELAY_NONCE_SIZE);
        memcpy(link->offered.id, random, sizeof(link->offered.id));
        link->has_offer = hmac(link->key, "mct431-to-b", nonce, random, link->offered.receive_key) &&
                          hmac(link->key, "mct431-from-b", nonce, random, link->offered.send_key);
        if (!link->has_offer) return RELAY_IGNORED;
    }
    if (!hmac(link->key, "mct431-accept", link->gateway_nonce, link->own_nonce, mac)) return RELAY_IGNORED;
    output[0] = TYPE_ACCEPT;
    memcpy(output + 1, link->gateway_nonce, RELAY_NONCE_SIZE);
    memcpy(output + 1 + RELAY_NONCE_SIZE, link->own_nonce, RELAY_NONCE_SIZE);
    memcpy(output + 1 + 2 * RELAY_NONCE_SIZE, mac, TAG_SIZE);
    *output_size = RELAY_ACCEPT_SIZE;
    return RELAY_REPLY;
}

relay_result_t relay_link_receive(relay_link_t *link, const uint8_t *message, size_t size,
                                  const uint8_t random[RELAY_NONCE_SIZE],
                                  uint8_t *output, size_t *output_size)
{
    *output_size = 0;
    if (size == OPEN_SIZE && message[0] == TYPE_OPEN) {
        return answer_open(link, message, random, output, output_size);
    }
    if (size < RELAY_HEADER_SIZE + TAG_SIZE || size > RELAY_MAX_MESSAGE || message[0] != TYPE_DATA) {
        return RELAY_IGNORED;
    }
    size_t length = size - RELAY_HEADER_SIZE - TAG_SIZE;
    const uint8_t *text = message + RELAY_HEADER_SIZE;
    uint8_t tag[TAG_SIZE];
    memcpy(tag, text + length, TAG_SIZE);
    uint64_t counter = get_u64(message + 9);
    if (link->active && memcmp(message + 1, link->current.id, sizeof(link->current.id)) == 0) {
        if (counter <= link->received ||
            !gcm(link->current.receive_key, false, message, text, length, output, tag)) {
            return RELAY_IGNORED;
        }
        link->received = counter;
        if (!length) {
            relay_link_end(link);
            return RELAY_CLOSED;
        }
        *output_size = length;
        return RELAY_MESSAGE;
    }
    /* Only a message made with the new keys replaces a session. A recorded Open cannot do it. */
    if (!link->has_offer || !length || !counter ||
        memcmp(message + 1, link->offered.id, sizeof(link->offered.id)) != 0 ||
        !gcm(link->offered.receive_key, false, message, text, length, output, tag)) {
        return RELAY_IGNORED;
    }
    link->current = link->offered;
    mbedtls_platform_zeroize(&link->offered, sizeof(link->offered));
    link->has_offer = false;
    link->active = true;
    link->received = counter;
    link->sent = 0;
    *output_size = length;
    return RELAY_STARTED;
}

size_t relay_link_seal(relay_link_t *link, const uint8_t *payload, size_t size, uint8_t *output)
{
    if (!link->active || !size || size > RELAY_MAX_REPLY) return 0;
    uint64_t counter = ++link->sent;
    output[0] = TYPE_DATA;
    memcpy(output + 1, link->current.id, sizeof(link->current.id));
    for (int index = 0; index < 8; ++index) output[9 + index] = (uint8_t)(counter >> (56 - 8 * index));
    if (!gcm(link->current.send_key, true, output, payload, size, output + RELAY_HEADER_SIZE,
             output + RELAY_HEADER_SIZE + size)) {
        return 0;
    }
    return RELAY_HEADER_SIZE + size + TAG_SIZE;
}
