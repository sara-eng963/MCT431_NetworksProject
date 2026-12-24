#include "mqtt_benchmark.h"
#include "network_benchmark.h"

#include <string.h>
#include "mqtt_client.h"
#include "esp_transport.h"
#include "esp_transport_tcp.h"
#include "lwip/sockets.h"
#include "lwip/tcp.h"

#define CONFIG_KEY "mqtt_bench"
#define REQUEST_Q0 "mct431/bench/q0/request"
#define REQUEST_Q1 "mct431/bench/q1/request"
#define REPLY_Q0   "mct431/bench/q0/reply"
#define REPLY_Q1   "mct431/bench/q1/reply"

void mqtt_benchmark_load(nvs_handle_t storage, mqtt_benchmark_config_t *config)
{
    size_t size = sizeof(*config);
    if (nvs_get_blob(storage, CONFIG_KEY, config, &size) != ESP_OK || size != sizeof(*config)) {
        memset(config, 0, sizeof(*config));
    }
}

static bool copy_field(const cJSON *object, const char *key, char *target, size_t capacity)
{
    const cJSON *field = cJSON_GetObjectItemCaseSensitive(object, key);
    if (!cJSON_IsString(field)) return false;
    size_t length = strlen(field->valuestring);
    if (!length || length >= capacity) return false;
    memcpy(target, field->valuestring, length + 1);
    return true;
}

bool mqtt_benchmark_save(nvs_handle_t storage, const cJSON *object,
                         mqtt_benchmark_config_t *config)
{
    mqtt_benchmark_config_t next = {0};
    if (!cJSON_IsObject(object) ||
        !copy_field(object, "uri", next.uri, sizeof(next.uri)) ||
        !copy_field(object, "username", next.username, sizeof(next.username)) ||
        !copy_field(object, "password", next.password, sizeof(next.password)) ||
        strncmp(next.uri, "mqtt://", sizeof("mqtt://") - 1) != 0) {
        return false;
    }
    if (nvs_set_blob(storage, CONFIG_KEY, &next, sizeof(next)) != ESP_OK ||
        nvs_commit(storage) != ESP_OK) {
        return false;
    }
    *config = next;
    return true;
}

static bool topic_matches(const esp_mqtt_event_t *event, const char *topic)
{
    size_t length = strlen(topic);
    return event->topic_len == length && memcmp(event->topic, topic, length) == 0;
}

static void mqtt_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    esp_transport_handle_t transport = arg;
    (void)base;
    esp_mqtt_event_t *event = data;
    if (id == MQTT_EVENT_CONNECTED) {
        /* As on the TCP and Modbus listeners. Otherwise Nagle holds the QoS 1 reply
           until the gateway acknowledges the small PUBACK sent just before it. */
        int enabled = 1;
        setsockopt(esp_transport_get_socket(transport), IPPROTO_TCP, TCP_NODELAY,
                   &enabled, sizeof(enabled));
        esp_mqtt_client_subscribe_single(event->client, REQUEST_Q0, 0);
        esp_mqtt_client_subscribe_single(event->client, REQUEST_Q1, 1);
        return;
    }
    // The receive buffer fits a complete ATR and topic.
    if (id != MQTT_EVENT_DATA || event->retain || event->current_data_offset ||
        event->data_len != event->total_data_len) {
        return;
    }
    const char *reply;
    if (event->qos == 0 && topic_matches(event, REQUEST_Q0)) reply = REPLY_Q0;
    else if (event->qos == 1 && topic_matches(event, REQUEST_Q1)) reply = REPLY_Q1;
    else return;

    if (benchmark_record_valid((const uint8_t *)event->data, (size_t)event->data_len)) {
        esp_mqtt_client_enqueue(event->client, reply, event->data, event->data_len,
                                event->qos, 0, true);
    }
}

bool mqtt_benchmark_start(const mqtt_benchmark_config_t *config)
{
    if (!config->uri[0]) return true;
    /* The client owns this transport and destroys it with itself. */
    esp_transport_handle_t transport = esp_transport_tcp_init();
    if (!transport) return false;
    esp_mqtt_client_config_t settings = {
        .network.transport = transport,
        .network.reconnect_timeout_ms = 3000, /* The first try comes before Wi-Fi is up. */
        .broker.address.uri = config->uri,
        .credentials.username = config->username,
        .credentials.authentication.password = config->password,
        .session.protocol_ver = MQTT_PROTOCOL_V_3_1_1,
        .buffer.size = 1024,
    };
    esp_mqtt_client_handle_t client = esp_mqtt_client_init(&settings);
    if (!client) return false;
    if (esp_mqtt_client_register_event(client, ESP_EVENT_ANY_ID, mqtt_event, transport) == ESP_OK &&
        esp_mqtt_client_start(client) == ESP_OK) {
        return true;
    }
    esp_mqtt_client_destroy(client);
    return false;
}
