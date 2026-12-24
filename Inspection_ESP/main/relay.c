#include "relay.h"

#include <stdio.h>
#include <string.h>
#include "esp_crt_bundle.h"
#include "esp_random.h"
#include "esp_transport.h"
#include "esp_transport_ssl.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "lwip/sockets.h"
#include "lwip/tcp.h"
#include "mqtt_client.h"

#define CONFIG_KEY "relay"

typedef struct {
    uint16_t size;
    uint8_t bytes[RELAY_MAX_MESSAGE];
} item_t;

static relay_link_t security;
static QueueHandle_t incoming;
static esp_mqtt_client_handle_t client;
static volatile bool connected;
static char topic_in[64], topic_out[64];

static bool copy_field(const cJSON *object, const char *key, char *target, size_t capacity)
{
    const cJSON *field = cJSON_GetObjectItemCaseSensitive(object, key);
    if (!cJSON_IsString(field)) return false;
    size_t length = strlen(field->valuestring);
    if (!length || length >= capacity) return false;
    memcpy(target, field->valuestring, length + 1);
    return true;
}

void relay_load(nvs_handle_t storage, relay_config_t *config)
{
    size_t size = sizeof(*config);
    if (nvs_get_blob(storage, CONFIG_KEY, config, &size) != ESP_OK || size != sizeof(*config)) {
        memset(config, 0, sizeof(*config));
    }
}

bool relay_save(nvs_handle_t storage, const cJSON *object, relay_config_t *config)
{
    static relay_config_t next;
    char key[2 * RELAY_KEY_SIZE + 1];
    memset(&next, 0, sizeof(next));
    /* Only a TLS address is accepted, so the login is never sent in plain text. */
    bool valid = cJSON_IsObject(object) &&
        copy_field(object, "uri", next.uri, sizeof(next.uri)) &&
        strncmp(next.uri, "mqtts://", sizeof("mqtts://") - 1) == 0 &&
        copy_field(object, "username", next.username, sizeof(next.username)) &&
        copy_field(object, "password", next.password, sizeof(next.password)) &&
        copy_field(object, "link", next.link, sizeof(next.link)) &&
        copy_field(object, "key", key, sizeof(key)) && strlen(key) == 2 * RELAY_KEY_SIZE;
    for (int index = 0; valid && index < RELAY_KEY_SIZE; ++index) {
        unsigned value;
        valid = sscanf(key + 2 * index, "%2x", &value) == 1;
        next.key[index] = (uint8_t)value;
    }
    memset(key, 0, sizeof(key));
    if (!valid || nvs_set_blob(storage, CONFIG_KEY, &next, sizeof(next)) != ESP_OK ||
        nvs_commit(storage) != ESP_OK) {
        return false;
    }
    *config = next;
    return true;
}

static void mqtt_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    esp_mqtt_event_t *event = data;
    (void)base;
    if (id == MQTT_EVENT_CONNECTED) {
        int enabled = 1;
        setsockopt(esp_transport_get_socket(arg), IPPROTO_TCP, TCP_NODELAY, &enabled, sizeof(enabled));
        esp_mqtt_client_subscribe_single(event->client, topic_in, 1);
        connected = true;
    } else if (id == MQTT_EVENT_DISCONNECTED) {
        connected = false;
    } else if (id == MQTT_EVENT_DATA && !event->retain && event->current_data_offset == 0 &&
               event->data_len == event->total_data_len && event->data_len > 0 &&
               event->data_len <= RELAY_MAX_MESSAGE) {
        static item_t item;
        item.size = (uint16_t)event->data_len;
        memcpy(item.bytes, event->data, item.size);
        /* When full, the message is dropped and the gateway sends its request again. */
        xQueueSend(incoming, &item, 0);
    }
}

bool relay_start(const relay_config_t *config)
{
    if (!config->uri[0]) return true;
    relay_link_init(&security, config->key);
    snprintf(topic_in, sizeof(topic_in), "mct431/link/%s/to-b", config->link);
    snprintf(topic_out, sizeof(topic_out), "mct431/link/%s/from-b", config->link);
    incoming = xQueueCreate(8, sizeof(item_t));
    /* The client owns this transport and destroys it with itself. */
    esp_transport_handle_t transport = esp_transport_ssl_init();
    if (!incoming || !transport) return false;
    esp_transport_ssl_crt_bundle_attach(transport, esp_crt_bundle_attach);
    esp_mqtt_client_config_t settings = {
        .network.transport = transport,
        .network.timeout_ms = 5000,
        .network.reconnect_timeout_ms = 3000,
        .broker.address.uri = config->uri,
        .credentials.username = config->username,
        .credentials.authentication.password = config->password,
        .session.protocol_ver = MQTT_PROTOCOL_V_3_1_1,
        .session.keepalive = 15,
        .buffer.size = 1536, /* A firmware block must arrive in one piece. */
        .buffer.out_size = 512,
    };
    client = esp_mqtt_client_init(&settings);
    return client &&
        esp_mqtt_client_register_event(client, ESP_EVENT_ANY_ID, mqtt_event, transport) == ESP_OK &&
        esp_mqtt_client_start(client) == ESP_OK;
}

relay_result_t relay_poll(uint8_t payload[RELAY_MAX_MESSAGE], size_t *size)
{
    static item_t item;
    uint8_t random[RELAY_NONCE_SIZE];
    *size = 0;
    if (!incoming) {
        vTaskDelay(pdMS_TO_TICKS(10));
        return RELAY_IGNORED;
    }
    if (xQueueReceive(incoming, &item, pdMS_TO_TICKS(10)) != pdTRUE) return RELAY_IGNORED;
    esp_fill_random(random, sizeof(random));
    relay_result_t result = relay_link_receive(&security, item.bytes, item.size, random, payload, size);
    if (result == RELAY_REPLY) {
        esp_mqtt_client_publish(client, topic_out, (const char *)payload, (int)*size, 1, 0);
        *size = 0;
    }
    return result;
}

bool relay_send(const uint8_t *payload, size_t size)
{
    uint8_t message[RELAY_MAX_SEALED];
    size_t length = relay_link_seal(&security, payload, size, message);
    return length && connected &&
        esp_mqtt_client_publish(client, topic_out, (const char *)message, (int)length, 1, 0) >= 0;
}

bool relay_connected(void)
{
    return connected;
}

void relay_end(void)
{
    relay_link_end(&security);
}
